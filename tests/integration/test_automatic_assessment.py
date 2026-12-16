"""Automatic rubric → observations → cumulative PCM → profile/planner."""

import copy
import json
import math
import time
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from src.api.data_adapter import DEFAULT_BANK
from src.api.main import create_app
from src.grading.config import GradingConfig
from src.grading.pcm import Registry, estimate, mastery_level
from src.grading.qwen_client import QwenClient
from src.grading.rubric import RUBRIC_VERSION
from src.grading.rubric_assessment import assess_level
from tools.prepare_pcm_registry import build_registry

HEADERS = {"Authorization": "Bearer alignment-test"}
REQUEST = {"student_id": "ST001", "generation_mode": "adaptive",
           "selected_topic_ids": ["combinatorics"], "total_questions": 2,
           "duration_minutes": 45, "difficulty_distribution": None}


@pytest.fixture(scope="module")
def prototype_parameters():
    registry, missing = build_registry(DEFAULT_BANK)
    assert not missing
    return registry.model_dump(mode="json")


def configure(tmp_path, monkeypatch, parameters):
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(parameters), encoding="utf-8")
    monkeypatch.setenv("PCM_REGISTRY_FILE", str(path))


def application(tmp_path, calls, transport=None):
    config = GradingConfig(db_path=tmp_path / "grading.db")

    def provider(path, payload, timeout):
        data = json.loads(payload["prompt"].split("\nDATA:\n")[-1].split("\nREPAIR:")[0])
        calls.append(payload)
        if data["student_answer"] == "AMBIGUOUS":
            raise TimeoutError("synthetic provider timeout")
        if "observed_level" in payload["format"]["properties"]:
            output = {"observed_level": 4, "rationale": "Đúng và đủ căn cứ.",
                      "evidence": [data["student_answer"]]}
        else:
            output = {"steps": [{"evidence": data["student_answer"],
                       "description": "Học sinh kết luận số cách.", "rubric_ids": ["R1"],
                       "decision": "CORRECT", "skill_errors": []}],
                      "final_answer_quote": data["reference_answer"]}
        return {"model": payload["model"], "done": True, "done_reason": "stop",
                "response": json.dumps(output, ensure_ascii=False)}

    return create_app(backend="fake", profile_source="m3", teacher_token="alignment-test",
                      instance_seed=42, exam_db=tmp_path / "exams.db", grading_config=config,
                      grading_client=QwenClient(config, transport=transport or provider))


def approved_exam(client):
    response = client.post("/api/v1/exams/generate", json=REQUEST)
    assert response.status_code == 200, response.text
    exam = response.json()
    approved = client.post(f"/api/v1/exams/{exam['exam_id']}/approve",
                           json={"expected_revision": exam["revision"]})
    assert approved.status_code == 200, approved.text
    exam = approved.json()
    assert all(q["grading_context"]["context_source"] == "default" for q in exam["questions"])
    return exam


def submission(exam, attempt, values=None):
    return {"mode": "approved_snapshot", "exam_id": exam["exam_id"], "exam_revision": exam["revision"],
            "student_id": exam["student_id"], "attempt_id": attempt, "idempotency_key": "key-" + attempt,
            "answers": [{"question_id": q["question_id"], "student_answer":
                         values[i] if values is not None else q["grading_context"]["reference_answer"]}
                        for i, q in enumerate(exam["questions"])]}


def wait(client, job_id, update=True):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        saved = client.get(f"/api/v1/grading/jobs/{job_id}").json()
        assert saved["metadata"]["state"] not in ("FAILED", "INTERRUPTED"), saved
        if saved["metadata"]["state"] == "COMPLETED":
            if not update or saved["metadata"]["assessment"]["state"] != "pending":
                return saved
        time.sleep(0.01)
    pytest.fail("Automatic assessment did not complete")


def post(client, body):
    response = client.post("/api/v1/grading/jobs", json=body)
    assert response.status_code == 202, response.text
    return response.json()["metadata"]["job_id"]


def reference_eap(observations):
    # Independent direct-likelihood composite Simpson integration, not the
    # production log-likelihood quadrature. Same N(0,1) prior and [-12,12].
    density, numerator, second = [], [], []
    for index in range(2401):
        theta = -12 + index * 0.01
        probability = math.exp(-theta * theta / 2)
        for level, thresholds in observations:
            numerators = [1.0]
            cumulative = 0
            for threshold in thresholds:
                cumulative += theta - threshold
                numerators.append(math.exp(cumulative))
            probability *= numerators[level] / sum(numerators)
        weight = 1 if index in (0, 2400) else (4 if index % 2 else 2)
        density.append(weight * probability)
        numerator.append(weight * probability * theta)
        second.append(weight * probability * theta * theta)
    total = math.fsum(density)
    mean = math.fsum(numerator) / total
    return mean, math.sqrt(math.fsum(second) / total - mean * mean)


@pytest.mark.parametrize("levels", [[0], [1], [2], [3], [4], [0, 4], [1, 2, 3, 4]])
def test_eap_and_sd_against_independent_integration(levels):
    observations = [(level, [-1.5, -0.5, 0.5, 1.5]) for level in levels]
    expected = reference_eap(observations)
    assert estimate(observations) == pytest.approx(expected, abs=0.001)


@pytest.mark.parametrize("index", range(4))
def test_each_mastery_boundary(index):
    cuts = [-1.5, -0.5, 0.5, 1.5]
    assert mastery_level(cuts[index] - 0.00001, cuts) == index
    assert mastery_level(cuts[index], cuts) == index + 1
    assert mastery_level(cuts[index] + 0.00001, cuts) == index + 1


def test_accumulates_distinct_attempts_reuses_regrade_and_survives_restart(tmp_path, monkeypatch, prototype_parameters):
    configure(tmp_path, monkeypatch, prototype_parameters)
    calls = []
    app = application(tmp_path, calls)
    with TestClient(app, headers=HEADERS) as client:
        exam = approved_exam(client)
        dashboard_before = client.get("/api/v1/dashboard").json()
        assert dashboard_before["assigned_students"] == 1
        assert dashboard_before["completed_students"] == 0
        assert dashboard_before["automatic_assessment"] is True
        body = submission(exam, "first")
        first_id = post(client, body)
        first = wait(client, first_id)
        assert first["metadata"]["assessment"]["state"] == "applied", first
        assert [s["rubric_assessment"]["observed_level"] for s in first["result"]["submissions"]] == [4, 4]
        assert len(calls) == 4  # verdict + whole-answer level for each answer
        assert post(client, dict(body, idempotency_key="regrade-key")) == first_id
        assert len(calls) == 4
        changed = copy.deepcopy(body)
        changed.update(idempotency_key="changed-key")
        changed["answers"][0]["student_answer"] = "different answer"
        assert client.post("/api/v1/grading/jobs", json=changed).json()["error"]["code"] == "GRADING_ATTEMPT_CONFLICT"
        # A real new attempt may contain exactly the same answers.
        second_id = post(client, submission(exam, "second"))
        assert second_id != first_id
        second = wait(client, second_id)
        counts = Counter(q["target_skill_id"] for q in exam["questions"])
        registry = Registry.model_validate(prototype_parameters)
        for skill, count in counts.items():
            record = second["metadata"]["assessment"]["skills"][skill]
            assert record["evidence_count"] == count * 2
            observations = [(4, registry.item_for(q["source_ref"], skill).thresholds)
                            for q in exam["questions"] if q["target_skill_id"] == skill] * 2
            assert record["theta_eap"] == pytest.approx(reference_eap(observations)[0], abs=0.001)
        profile = client.get("/api/v1/students/ST001/profile").json()
        assert any(h["test_id"] == second_id for h in profile["learning_history"])
        with app.state.grading.store.connection() as db:
            saved = {row["skill_id"]: row["observation_count"] for row in db.execute(
                "SELECT skill_id, COUNT(*) AS observation_count FROM assessment_observations "
                "WHERE student_id=? GROUP BY skill_id", ("ST001",))}
        for skill, count in counts.items():
            actual = next(s for s in profile["skill_mastery"] if s["skill_id"] == skill)
            assert actual["evidence_count"] == saved[skill]
            assert actual["evidence_count"] == count * 2
            assert profile["assessment_details"][skill]["source"] == "pcm_accumulated"
        for skill in {record["skill_id"] for record in profile["skill_mastery"]} - counts.keys():
            assert profile["assessment_details"][skill]["source"] == "initial_profile"
        plan = client.post("/api/v1/exams/plan", json=REQUEST)
        assert plan.status_code == 200, plan.text
        generated = client.post("/api/v1/exams/generate", json=REQUEST)
        assert generated.status_code == 200, generated.text
        assert generated.json()["planner_summary"]["skill_classifications"] == plan.json()["skill_classifications"]
        dashboard_after = client.get("/api/v1/dashboard").json()
        assert dashboard_after["completed_students"] == 1
        assert sum(day["students"] for day in dashboard_after["daily_completions"]) == 1
        # Repeated attempts and generated drafts do not create more assignments.
        assert dashboard_after["assigned_students"] == 1
    with TestClient(application(tmp_path, calls), headers=HEADERS) as client:
        assert post(client, dict(body, idempotency_key="regrade-key")) == first_id
        assert client.get("/api/v1/students/ST001/profile").json() == profile
        assert client.post(f"/api/v1/grading/jobs/{second_id}/assessment/retry").json()["state"] == "applied"
        assert len(calls) == 8
        restarted = client.get("/api/v1/dashboard").json()
        assert {k: v for k, v in restarted.items() if k != "updated_at"} == {
            k: v for k, v in dashboard_after.items() if k != "updated_at"}


def test_dashboard_support_refreshes_from_automatic_assessment(tmp_path, monkeypatch, prototype_parameters):
    configure(tmp_path, monkeypatch, prototype_parameters)
    with TestClient(application(tmp_path, []), headers=HEADERS) as client:
        exam = approved_exam(client)
        for index in range(3):
            wait(client, post(client, submission(exam, f"blank-{index}", ["", ""])))
        profile = client.get("/api/v1/students/ST001/profile").json()
        counts = Counter(q["target_skill_id"] for q in exam["questions"])
        for skill, count in counts.items():
            record = next(row for row in profile["skill_mastery"] if row["skill_id"] == skill)
            assert record["evidence_count"] == count * 3
            assert record["mastery_score"] < 2
        result = client.get("/api/v1/dashboard").json()
        student = next(row for row in result["attention_students"] if row["student_id"] == "ST001")
        assert set(counts).issubset({skill["skill_id"] for skill in student["weak_skills"]})
        assert result["completed_students"] == 1
        assert sum(day["students"] for day in result["daily_completions"]) == 1


def test_blank_is_evidence_zero_timeout_is_excluded(tmp_path, monkeypatch, prototype_parameters):
    configure(tmp_path, monkeypatch, prototype_parameters)
    calls = []
    with TestClient(application(tmp_path, calls), headers=HEADERS) as client:
        exam = approved_exam(client)
        result = wait(client, post(client, submission(exam, "mixed", ["", "AMBIGUOUS"])))
        update = result["metadata"]["assessment"]
        assert update["state"] == "applied" and update["used_questions"] == 1
        assert len(update["excluded"]) == 1
        assert result["result"]["submissions"][0]["rubric_assessment"]["observed_level"] == 0
        assert result["result"]["submissions"][1]["rubric_assessment"]["observed_level"] is None
        assert len(calls) == 1  # No model for blank or for an unresolved verdict's level.
        previous = client.get("/api/v1/students/ST001/profile").json()["skill_mastery"]
        all_u = wait(client, post(client, submission(exam, "all-u", ["AMBIGUOUS", "AMBIGUOUS"])))
        assert all_u["metadata"]["assessment"]["state"] == "no_eligible_evidence"
        assert client.get("/api/v1/students/ST001/profile").json()["skill_mastery"] == previous


def test_update_failure_rolls_back_and_retry_uses_saved_levels(tmp_path, monkeypatch, prototype_parameters):
    configure(tmp_path, monkeypatch, prototype_parameters)
    calls = []
    import src.grading.assessment_store as persistence
    original = persistence.estimate
    monkeypatch.setattr(persistence, "estimate", lambda _: (_ for _ in ()).throw(ArithmeticError()))
    app = application(tmp_path, calls)
    with TestClient(app, headers=HEADERS) as client:
        exam = approved_exam(client)
        job_id = post(client, submission(exam, "rollback", ["", ""]))
        saved = wait(client, job_id)
        assert saved["metadata"]["assessment"]["state"] == "failed"
        assert len(saved["result"]["submissions"]) == 2
        with app.state.grading.store.connection() as db:
            assert db.execute("SELECT COUNT(*) FROM assessment_observations").fetchone()[0] == 0
        monkeypatch.setattr(persistence, "estimate", original)
        retried = client.post(f"/api/v1/grading/jobs/{job_id}/assessment/retry").json()
        assert retried["state"] == "applied" and retried["used_questions"] == 2
        assert not calls
        assert client.post(f"/api/v1/grading/jobs/{job_id}/assessment/retry").json() == retried


def test_restart_finishes_pending_update_without_model_calls(tmp_path, monkeypatch, prototype_parameters):
    configure(tmp_path, monkeypatch, prototype_parameters)
    calls = []
    app = application(tmp_path, calls)
    monkeypatch.setattr(app.state.grading, "finalize", lambda _: None)
    with TestClient(app, headers=HEADERS) as client:
        exam = approved_exam(client)
        job_id = post(client, submission(exam, "crash-window", ["", ""]))
        assert wait(client, job_id, update=False)["metadata"]["assessment"]["state"] == "pending"
    with TestClient(application(tmp_path, calls), headers=HEADERS) as client:
        assert wait(client, job_id)["metadata"]["assessment"]["state"] == "applied"
        assert not calls


def test_missing_parameters_rejected_before_inference(tmp_path, monkeypatch, prototype_parameters):
    parameters = copy.deepcopy(prototype_parameters)
    parameters["items"] = {}
    configure(tmp_path, monkeypatch, parameters)
    calls = []
    app = application(tmp_path, calls)
    with TestClient(app, headers=HEADERS) as client:
        exam = approved_exam(client)
        response = client.post("/api/v1/grading/jobs", json=submission(exam, "missing", ["", ""]))
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "PCM_CONTEXT_NOT_READY"
        assert not calls
        with app.state.grading.store.connection() as db:
            assert db.execute("SELECT COUNT(*) FROM assessment_observations").fetchone()[0] == 0
            assert db.execute("SELECT COUNT(*) FROM grading_jobs").fetchone()[0] == 0


def test_registry_versions_cannot_reinterpret_accumulated_evidence(tmp_path, monkeypatch, prototype_parameters):
    configure(tmp_path, monkeypatch, prototype_parameters)
    app = application(tmp_path, [])
    with TestClient(app, headers=HEADERS) as client:
        exam = approved_exam(client)
        first_id = post(client, submission(exam, "parameters-original", ["", ""]))
        assert wait(client, first_id)["metadata"]["assessment"]["state"] == "applied"
        changed = copy.deepcopy(prototype_parameters)
        next(iter(changed["items"].values()))["thresholds"][0] += 0.2
        app.state.grading.registry = Registry.model_validate(changed)
        second_id = post(client, submission(exam, "parameters-changed", ["", ""]))
        assert wait(client, second_id)["metadata"]["assessment"]["error_code"] == "PCM_PARAMETER_CONFLICT"
        changed["version"] = "new-version-needs-migration"
        app.state.grading.registry = Registry.model_validate(changed)
        third_id = post(client, submission(exam, "new-version", ["", ""]))
        assert wait(client, third_id)["metadata"]["assessment"]["error_code"] == "PCM_VERSION_CONFLICT"
        with app.state.grading.store.connection() as db:
            assert db.execute("SELECT COUNT(*) FROM assessment_observations").fetchone()[0] == 2


def test_unsupported_reference_is_never_a_student_error(tmp_path, monkeypatch):
    monkeypatch.delenv("PCM_REGISTRY_FILE", raising=False)
    app = application(tmp_path, [], transport=lambda *args: pytest.fail("Unsupported reference must not invoke the model"))
    payload = {"mode": "experimental", "idempotency_key": "unsupported", "student_id": "SYN",
               "test_id": "SYN", "questions": [{"question_id": "Q1", "question_text": "Câu gồm hai phần",
                   "reference_answer": "a) 2; b) 4", "reference_status": "unsupported", "context_source": "default",
                   "skill_ids": ["A001"], "rubric": [{"id": "R1", "description": "Đúng cả hai phần", "skill_ids": ["A001"]}]}],
               "answers": [{"question_id": "Q1", "student_answer": "a) 2; b) 4"}]}
    with TestClient(app, headers=HEADERS) as client:
        saved = wait(client, post(client, payload))
        answer = saved["result"]["submissions"][0]
        assert answer["grading_result"]["overall_result"] == "UNCERTAIN"
        assert answer["grading_result"]["errors"] == []
        assert answer["rubric_assessment"]["observed_level"] is None
        assert answer["rubric_assessment"]["reason_code"] == "unsupported_reference"


def test_rubric_timeout_never_returns_level_zero(tmp_path):
    config = GradingConfig(db_path=tmp_path / "grading.db")
    calls = []
    def transport(*args):
        calls.append(args)
        raise TimeoutError("synthetic timeout")
    result = assess_level({"student_answer": "Một bài làm"}, "INCORRECT", config,
                          QwenClient(config, transport=transport))
    assert result["observed_level"] is None and result["reason_code"] == "rubric_timeout"
    assert len(calls) == 1


@pytest.mark.parametrize("level", range(5))
def test_whole_answer_level_is_not_a_step_count(tmp_path, level):
    case = {"question_text": "Chọn nhóm", "student_answer": "Một lời giải tổng hợp.",
            "reference_answer": "56", "reference_solution": "Lời giải tham chiếu.",
            "rubric": [], "target_skill_id": "A004"}
    config = GradingConfig(db_path=tmp_path / "grading.db")
    def transport(path, payload, timeout):
        assert case["student_answer"] in payload["prompt"]
        assert case["reference_solution"] in payload["prompt"]
        return {"model": payload["model"], "done": True, "done_reason": "stop",
                "response": json.dumps({"observed_level": level, "rationale": "Căn cứ theo mức.",
                                        "evidence": [case["student_answer"]]})}
    result = assess_level(case, "CORRECT" if level == 4 else "INCORRECT", config,
                          QwenClient(config, transport=transport))
    assert result["observed_level"] == level


@pytest.mark.parametrize("proposal,reason", [
    ({"observed_level": 4, "rationale": "Đúng", "evidence": ["invented"]}, "rubric_invalid_output"),
    ({"observed_level": 9, "rationale": "Đúng", "evidence": ["actual"]}, "rubric_invalid_output"),
    ({"observed_level": 4, "rationale": "Đúng", "evidence": ["actual"]}, "rubric_verdict_conflict"),
])
def test_bad_level_or_evidence_never_becomes_pcm_observation(tmp_path, proposal, reason):
    config = GradingConfig(db_path=tmp_path / "grading.db")
    calls = []
    def transport(path, payload, timeout):
        calls.append(payload)
        return {"model": payload["model"], "done": True, "done_reason": "stop", "response": json.dumps(proposal)}
    result = assess_level({"student_answer": "actual"}, "INCORRECT", config, QwenClient(config, transport=transport))
    assert result["observed_level"] is None and result["reason_code"] == reason
    assert len(calls) == 2
