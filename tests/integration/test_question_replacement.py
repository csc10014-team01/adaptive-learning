"""Adaptive single-slot replacements keep other slots and saved revisions intact."""

import json
from threading import BoundedSemaphore

import pytest

from src.exam_generator.ai.contracts import GenerationCandidate
from src.exam_generator.api.data_adapter import ApiFailure
from src.exam_generator.orchestration.exam_service import ExamService
from tests.generator.unit.test_hybrid_sources import template
from tests.generator.unit.test_planner import make_data, profile, request
from tests.integration import test_adaptive_regeneration
from tests.integration.test_adaptive_regeneration import REQUEST, generate

client = test_adaptive_regeneration.client


@pytest.mark.parametrize("source_id,expected_id", [
    ("QA0040", "QA0041"), ("EA0012", "EA0013"), ("QA0054", "QA0059"),
])
def test_replaces_bank_or_template_with_another_source_only_in_selected_slot(client, source_id, expected_id):
    before = generate(client, REQUEST)
    target = next(q for q in before["questions"] if q["source_ref"]["id"] == source_id)
    base = f"/api/v1/exams/{before['exam_id']}"
    response = client.post(base + f"/questions/{target['question_id']}/regenerate",
                           json={"expected_revision": before["revision"]})
    assert response.status_code == 200, response.text
    after = response.json()
    changed = after["questions"][target["order_index"] - 1]
    assert changed["source_ref"]["id"] == expected_id
    assert changed["source_ref"]["id"] != source_id
    assert changed["question_id"] != target["question_id"]
    assert changed["grading_context"] is None
    for field in ("target_skill_id", "cognitive_level", "order_index", "max_score"):
        assert changed[field] == target[field]
    for old, new in zip(before["questions"], after["questions"]):
        if old["question_id"] != target["question_id"]:
            assert old == new
    assert after["total_questions"] == before["total_questions"]
    assert after["revision"] == before["revision"] + 1
    assert after["planner_summary"]["quota_summary"] == before["planner_summary"]["quota_summary"]
    if source_id == "QA0040":
        diagnostic = next(s for s in after["planner_summary"]["selection_diagnostics"]["substitutions"]
                          if s["slot"] == target["order_index"])
        assert diagnostic["source_id"] == expected_id
    assert client.app.state.exams.get_revision(before["exam_id"], 1).model_dump(mode="json") == before
    assert client.post(base + f"/questions/{changed['question_id']}/regenerate",
                       json={"expected_revision": 1}).status_code == 409
    print("REPLACEMENT_OUTPUT " + json.dumps({"before": source_id, "after": expected_id,
        "other_slots_unchanged": True, "revision": [before["revision"], after["revision"]]}))


@pytest.mark.parametrize("approved", [False, True])
def test_no_eligible_alternative_leaves_exam_and_revision_unchanged(client, approved):
    before = generate(client, REQUEST)
    base = f"/api/v1/exams/{before['exam_id']}"
    if approved:
        response = client.post(base + "/approve", json={"expected_revision": 1,
            "accepted_question_ids": [q["question_id"] for q in before["questions"]]})
        assert response.status_code == 200, response.text
        before = response.json()
    target = next(q for q in before["questions"] if q["source_ref"]["id"] == "QA0118")
    response = client.post(base + f"/questions/{target['question_id']}/regenerate", json={"expected_revision": before["revision"]})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NO_ELIGIBLE_REPLACEMENT"
    assert client.get(base).json() == before
    with client.app.state.exams._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM exam_revisions WHERE exam_id=?", (before["exam_id"],)).fetchone()[0] == before["revision"]
    print('REPLACEMENT_OUTPUT {"before":"QA0118","after":"QA0118","error":"NO_ELIGIBLE_REPLACEMENT","exam_unchanged":true}')


@pytest.mark.parametrize("successful_fallback", [True, False])
def test_validation_failure_tries_next_source_without_rewording_original(successful_fallback):
    data = make_data(bank=[])
    data._templates = [template("A_ORIGINAL", level=2), template("B_INVALID", level=2)]
    if successful_fallback:
        data._templates.append(template("C_VALID", level=2))
    calls = []

    class Client:
        model = "test-model"
        exam_timeout = 10
        attempts = 1
        capacity = BoundedSemaphore(1)

        def generate_one(self, expression, **kwargs):
            tid = expression.template_context.definition.template_id
            calls.append(tid)
            text = expression.source_text + (" Có thêm 999 đối tượng." if tid == "B_INVALID" else "")
            return GenerationCandidate(model=self.model, raw_response=json.dumps({"question": text}))

    service = ExamService(data, Client(), instance_seed=0)
    before = service.generate(request(1), profile())
    snapshot = before.model_dump(mode="json")
    if successful_fallback:
        after = service.regenerate_question(before, before.questions[0].question_id)
        assert after.questions[0].source_ref.id == "C_VALID"
        assert calls == ["A_ORIGINAL", "B_INVALID", "C_VALID"]
    else:
        with pytest.raises(ApiFailure) as failure:
            service.regenerate_question(before, before.questions[0].question_id)
        assert failure.value.code == "NO_ELIGIBLE_REPLACEMENT"
        assert calls == ["A_ORIGINAL", "B_INVALID"]
    assert before.model_dump(mode="json") == snapshot
