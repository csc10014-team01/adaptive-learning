"""Primary attribution at the application boundary, after frozen validation."""

import copy
import hashlib
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.grading.adapter import normalize_request, prepare_grading_review
from src.grading.descriptions import clearly_english
from src.grading.schemas import (
    ExperimentalRequest,
    GradingContext,
    QuestionContext,
    QuestionGradingReview,
)
from src.grading.store import encode, fingerprint
from tests.grading.test_engine import REPLAYS, envelope
from tests.grading.test_integration import (
    HEADERS,
    Snapshots,
    approved_request,
    approved_snapshot,
    post,
    setup_app,
    wait_job,
)

# Explicit metadata authored for these tests, not a claim about the historical
# replay cases' missing primaries. In particular A009 faults and A008 arithmetic
# must retain their diagnoses even when the question target is another skill.
TARGETS = {
    "P01": "A001", "P02": "A002", "P03": "A003", "P04": "A004",
    "P05": "A006", "P06": "A002", "P07": "A002", "P08": "A005",
    "P09": "A004", "P10": "A004", "N01": "A001", "N02": "A002",
    "N03": "A003", "N04": "A004", "N05": "A006", "N06": "A005",
    "N07": "A002", "N08": "A004", "N09": "A007", "N10": "A004",
}


def request_for(saved):
    case = saved["case"]
    primary = TARGETS[saved["name"]]
    question = {
        k: copy.deepcopy(case[k]) for k in
        ("question_id", "question_text", "reference_answer", "rubric", "skill_ids")
    }
    question.update(
        reference_solution="Synthetic reference for grading adapter tests.",
        target_skill_id=primary,
        skill_ids=[s for s in question["skill_ids"] if s != primary] + [primary],
    )
    return {
        "mode": "experimental", "idempotency_key": "c03a-" + saved["name"],
        "test_id": "SYN_C03A", "student_id": "SYN_STUDENT",
        "questions": [question],
        "answers": [{"question_id": question["question_id"], "student_answer": case["student_answer"]}],
    }


@pytest.mark.parametrize("saved", REPLAYS, ids=lambda r: r["name"])
@pytest.mark.parametrize("mode", ["experimental", "approved_snapshot"])
def test_replays_preserve_verdicts_and_only_attribute_confirmed_incomplete(tmp_path, saved, mode):
    payload = request_for(saved)
    snapshot = approved_snapshot(payload)
    # Reviewed contexts saved before C03a have no target; the frozen question
    # still carries the authoritative target, including for Template instances.
    snapshot["questions"][0]["source_ref"] = {"kind": "template", "id": "SYN_TEMPLATE"}
    snapshot["questions"][0]["grading_context"] = {
        k: v for k, v in payload["questions"][0].items() if k != "target_skill_id"
    }
    calls = []
    rewrite_calls = []

    def transport(path, data, timeout):
        if "Viết lại riêng các mô tả" in data["prompt"]:
            rewrite_calls.append(data)
            request_data = json.loads(data["prompt"].split("\n", 1)[1])
            return envelope({
                "steps": [
                    {"step": item["step"], "description": f"Bước {item['step']} trong lời giải."}
                    for item in request_data["steps"]
                ]
            }, model=data["model"])
        assert "target_skill_id" not in json.loads(data["prompt"].split("\nDATA:\n")[-1])
        response = json.loads(saved["responses"][len(calls)])
        calls.append(data)
        return envelope(response, model=data["model"])

    request = payload if mode == "experimental" else approved_request(payload)
    app = setup_app(tmp_path, transport, grading_snapshots=Snapshots(snapshot))
    with TestClient(app) as client:
        done = wait_job(client, post(client, request))
        assert client.post("/api/v1/grading/jobs", headers=HEADERS, json=request).json() == done
        with app.state.grading.store.connection() as db:
            context = json.loads(db.execute("SELECT context_json FROM grading_jobs").fetchone()[0])
        assert context["questions"][0]["target_skill_id"] == TARGETS[saved["name"]]
        if mode == "approved_snapshot":
            assert context["approved_snapshot"] == snapshot
    expected = copy.deepcopy(saved["expected_submission"])
    for answer in expected["answer"]:
        if clearly_english(answer["description"]):
            answer["description"] = f"Bước {answer['step']} trong lời giải."
    actual = done["result"]["submissions"][0]["grading_result"]
    for error in expected["grading_result"]["errors"]:
        if error["error_type"] == "INCOMPLETE_SOLUTION":
            error["step"] = 0
            error["skill_ids"] = [TARGETS[saved["name"]]]
            question = payload["questions"][0]
            assert payload["answers"][0]["student_answer"].strip()
            assert len(question["skill_ids"]) > 1
            assert question["target_skill_id"] != question["skill_ids"][0]
            assert actual["overall_result"] == "INCORRECT"
            assert len(actual["errors"]) == 1
            assert actual["errors"][0]["error_type"] == "INCOMPLETE_SOLUTION"
            assert actual["errors"][0]["step"] == 0
            assert actual["errors"][0]["skill_ids"] == [question["target_skill_id"]]
            assert actual["step_results"] == saved["expected_submission"]["grading_result"]["step_results"]
            print("C03A_OUTPUT " + json.dumps({
                "case": "confirmed_incomplete", "replay": saved["name"], "mode": mode,
                "question_skill_ids": question["skill_ids"],
                "primary_skill_id": question["target_skill_id"],
                "overall_result": actual["overall_result"],
                "errors": [{k: actual["errors"][0][k] for k in ("step", "error_type", "skill_ids")}],
                "assessed_steps": [s["step"] for s in actual["step_results"]],
                "qwen_calls": len(calls),
            }))
    if actual["overall_result"] == "UNCERTAIN":
        assert actual["errors"] == []
    assert done["result"]["submissions"] == [expected]
    assert len(calls) == len(saved["responses"])
    assert len(rewrite_calls) == int(any(
        clearly_english(answer["description"])
        for answer in saved["expected_submission"]["answer"]
    ))


@pytest.mark.parametrize("mode", ["experimental", "approved_snapshot"])
@pytest.mark.parametrize("target", ["missing", None, "A009", "A010"])
def test_unresolved_or_invalid_primary_rejected_before_blank_grading(tmp_path, mode, target):
    payload = request_for(next(r for r in REPLAYS if r["name"] == "N10"))
    payload["questions"][0]["target_skill_id"] = None if target == "missing" else target
    payload["answers"][0]["student_answer"] = ""
    snapshot = approved_snapshot(payload)
    if target == "missing":
        del payload["questions"][0]["target_skill_id"]
        del snapshot["questions"][0]["target_skill_id"]
    request = payload if mode == "experimental" else approved_request(payload)
    app = setup_app(tmp_path, lambda *a: pytest.fail("No model call"), grading_snapshots=Snapshots(snapshot))
    with TestClient(app) as client:
        response = client.post("/api/v1/grading/jobs", headers=HEADERS, json=request)
    assert response.status_code == (422 if mode == "experimental" else 409)
    if mode == "approved_snapshot" or target in (None, "missing"):
        assert response.json()["error"]["code"] == "GRADING_CONTEXT_NOT_READY"


def test_conflicting_reviewed_primary_rejected_before_inference(tmp_path):
    payload = request_for(next(r for r in REPLAYS if r["name"] == "N10"))
    snapshot = approved_snapshot(payload)
    snapshot["questions"][0]["grading_context"] = {
        **payload["questions"][0], "target_skill_id": "A005",
    }
    with TestClient(setup_app(tmp_path, lambda *a: pytest.fail("No model call"),
                              grading_snapshots=Snapshots(snapshot))) as client:
        response = client.post("/api/v1/grading/jobs", headers=HEADERS, json=approved_request(payload))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "GRADING_CONTEXT_NOT_READY"


def test_legacy_sole_skill_resolves_without_changing_request_or_hash():
    payload = request_for(REPLAYS[0])
    del payload["questions"][0]["target_skill_id"]
    parsed = ExperimentalRequest.model_validate(payload)
    context = normalize_request(parsed, None)
    assert context.questions[0].target_skill_id == "A001"
    assert parsed.questions[0].target_skill_id is None
    assert fingerprint(parsed) == hashlib.sha256(encode(payload).encode("utf-8")).hexdigest()


def test_legacy_multi_skill_completed_retry_still_returns_saved_result(tmp_path):
    saved = next(r for r in REPLAYS if r["name"] == "N10")
    payload = request_for(saved)
    del payload["questions"][0]["target_skill_id"]
    parsed = ExperimentalRequest.model_validate(payload)
    old_context = {k: payload[k] for k in ("mode", "test_id", "student_id", "questions", "answers")}
    app = setup_app(tmp_path, lambda *a: pytest.fail("No inference for a completed retry"))
    store = app.state.grading.store
    store.initialize()
    job = store.admit(parsed, GradingContext.model_validate(old_context), app.state.grading.config)
    job_id = job["metadata"]["job_id"]
    # Preserve an actual pre-C03a incomplete result, including its old empty
    # attribution and real error step, rather than silently rewriting history.
    old_result = {
        "test_id": payload["test_id"], "student_id": payload["student_id"],
        "submissions": [copy.deepcopy(saved["expected_submission"])],
        "feedback": saved["expected_feedback"],
    }
    with store.connection() as db:
        metadata = {**job["metadata"], "state": "COMPLETED", "completed_questions": 1,
                    "definite_questions": 1, "integration_revision": "pre-C03a"}
        db.execute("UPDATE grading_jobs SET state='COMPLETED', metadata_json=?, result_json=? WHERE job_id=?",
                   (encode(metadata), encode(old_result), job_id))
    with TestClient(app) as client:
        assert post(client, payload) == job_id
        response = client.get(f"/api/v1/grading/jobs/{job_id}/result", headers=HEADERS)
        assert response.status_code == 200
        assert response.json()["result"] == old_result
        assert response.json()["metadata"]["integration_revision"] == "pre-C03a"
        changed = copy.deepcopy(payload)
        changed["questions"][0]["target_skill_id"] = "A004"
        response = client.post("/api/v1/grading/jobs", headers=HEADERS, json=changed)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "GRADING_IDEMPOTENCY_CONFLICT"


def test_approval_copies_explicit_target_to_reviewed_context():
    payload = request_for(next(r for r in REPLAYS if r["name"] == "N10"))
    q = payload["questions"][0]
    question = SimpleNamespace(
        question_id=q["question_id"], content_latex=q["question_text"],
        skill_ids=q["skill_ids"], target_skill_id="A004",
        answer=SimpleNamespace(correct_answer=q["reference_answer"], explanation=q["reference_solution"]),
    )
    review = QuestionGradingReview.model_validate({
        k: q[k] for k in ("question_id", "reference_answer", "rubric")
    })
    prepare_grading_review(SimpleNamespace(questions=[question]), [review])
    assert question.grading_context.target_skill_id == "A004"
    assert question.skill_ids == ["A005", "A004"]
    assert QuestionContext.model_validate(question.grading_context.model_dump()).target_skill_id == "A004"


@pytest.mark.parametrize("answer", ["", " \n\t "])
@pytest.mark.parametrize("legacy_sole_skill", [False, True])
def test_approved_blank_uses_snapshot_target_or_legacy_sole_skill(tmp_path, answer, legacy_sole_skill):
    saved = REPLAYS[0] if legacy_sole_skill else next(r for r in REPLAYS if r["name"] == "N10")
    payload = request_for(saved)
    payload["answers"][0]["student_answer"] = answer
    snapshot = approved_snapshot(payload)
    primary = TARGETS[saved["name"]]
    if legacy_sole_skill:
        del snapshot["questions"][0]["target_skill_id"]
    with TestClient(setup_app(tmp_path, lambda *a: pytest.fail("Blank must skip Qwen"),
                              grading_snapshots=Snapshots(snapshot))) as client:
        done = wait_job(client, post(client, approved_request(payload)))
    grade = done["result"]["submissions"][0]["grading_result"]
    assert grade["overall_result"] == "INCORRECT"
    assert grade["errors"][0]["error_type"] == "INCOMPLETE_SOLUTION"
    assert grade["errors"][0]["step"] == 0
    assert grade["errors"][0]["skill_ids"] == [primary]
    assert grade["step_results"] == []
    assert done["metadata"]["questions"][0]["inference_calls"] == 0


def test_invalid_incomplete_evidence_does_not_become_a_student_error(tmp_path):
    payload = request_for(next(r for r in REPLAYS if r["name"] == "N10"))
    calls = []

    def transport(path, data, timeout):
        calls.append(data)
        return envelope({
            "steps": [{
                "evidence": "Invented quotation that the student never wrote.",
                "description": "Học sinh chưa trình bày lập luận.",
                "rubric_ids": ["R1"], "decision": "INCOMPLETE_SOLUTION", "skill_errors": [],
            }],
            "final_answer_quote": "",
        }, model=data["model"])

    with TestClient(setup_app(tmp_path, transport)) as client:
        done = wait_job(client, post(client, payload))
    grade = done["result"]["submissions"][0]["grading_result"]
    assert grade["overall_result"] == "UNCERTAIN"
    assert grade["errors"] == []
    assert len(calls) == 2


@pytest.mark.parametrize("module", ["src.api.schemas", "src.exam_generator.api.schemas"])
def test_exam_schema_rejects_conflicting_reviewed_target(tmp_path, module):
    from importlib import import_module
    from tests.integration.test_teacher_grading_workflow import (
        HEADERS as WORKFLOW_HEADERS,
        REQUEST,
        application,
    )

    with TestClient(application(tmp_path, []), headers=WORKFLOW_HEADERS) as client:
        exam = client.post("/api/v1/exams/generate", json=REQUEST).json()
    q = exam["questions"][0]
    q.update(skill_ids=["A008", "A001"], target_skill_id="A001")
    q["grading_context"] = {
        "question_id": q["question_id"], "question_text": q["content_latex"],
        "reference_answer": "5", "skill_ids": q["skill_ids"], "target_skill_id": "A008",
        "rubric": [{"id": "R1", "description": "Synthetic mapping", "skill_ids": ["A001"]}],
    }
    with pytest.raises(ValueError, match="Grading context must bind"):
        import_module(module).ExamQuestion.model_validate(q)
