import json

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.grading.config import GradingConfig
from src.grading.pcm import Registry, Review, assess, estimate
from tests.integration.test_teacher_grading_workflow import HEADERS, REQUEST, review, wait


def test_joint_posterior():
    mean, sd = estimate([(0, [0]), (1, [0])])
    assert mean == pytest.approx(0, abs=1e-12)
    assert 0 < sd < estimate([(1, [0])])[1] < 1
    assert estimate([(2, [-1, 1])])[0] > 0


def test_symmetric_posterior_receives_inclusive_zero_mastery_cut():
    registry = Registry(version="v1", mastery_cuts=[-2, -1, 0, 1], items={
        "question:source": {"skill_id": "A001", "thresholds": [-2, 2],
                            "categories": ["missing", "partial", "complete"]}
    })
    snapshot = {"questions": [{"question_id": "q", "skill_ids": ["A001"],
                                "source_ref": {"kind": "question", "id": "source"}}]}
    result = assess(snapshot, Review(parameter_version="v1", levels={"q": 1}), registry)
    assert result["A001"]["theta_eap"] == pytest.approx(0, abs=1e-14)
    assert result["A001"]["mastery_score"] == 3


def test_pcm_submission_reaches_profile_and_plan_after_restart(tmp_path, monkeypatch):
    registry_path = tmp_path / "registry.json"
    registry = {"version": "test-v1", "mastery_cuts": [-2, -1, 0, 1], "items": {}}
    registry_path.write_text(json.dumps(registry), encoding="utf-8-sig")
    monkeypatch.setenv("PCM_REGISTRY_FILE", str(registry_path))
    def app():
        return create_app(backend="fake", profile_source="m3", teacher_token="workflow-test", instance_seed=42,
                          exam_db=tmp_path / "exams.db", grading_config=GradingConfig(db_path=tmp_path / "grading.db"))

    body = dict(REQUEST, student_id="ST001", generation_mode="adaptive", difficulty_distribution=None)
    with TestClient(app(), headers=HEADERS) as client:
        exam = client.post("/api/v1/exams/generate", json=body).json()
        approved_review = review(exam)
        approved = client.post(f"/api/v1/exams/{exam['exam_id']}/approve", json=approved_review)
        assert approved.is_success, approved.text
        questions = approved.json()["questions"]
        q = questions[0]
        skill = q["target_skill_id"] or q["skill_ids"][0]
        ref = q["source_ref"]
        registry["items"][f"{ref['kind']}:{ref['id']}"] = dict(skill_id=skill, thresholds=[0], categories=["missing", "complete"])
        registry_path.write_text(json.dumps(registry), encoding="utf-8-sig")
        job = client.post("/api/v1/grading/jobs", json=dict(mode="approved_snapshot", idempotency_key="pcm-test",
            exam_id=exam["exam_id"], exam_revision=approved.json()["revision"], student_id="ST001",
            answers=[dict(question_id=item["question_id"], student_answer="") for item in questions])).json()
        job_id = job["metadata"]["job_id"]
        wait(client, job_id)
    url = f"/api/v1/grading/jobs/{job_id}/pcm"
    payload = dict(parameter_version="test-v1", levels={q["question_id"]: 0})
    with TestClient(app(), headers=HEADERS) as client:
        assert client.put(url, json=dict(payload, levels={"alien": 1})).status_code == 422
        result = client.put(url, json=payload)
        assert result.is_success, result.text
        assert result.json()["skills"][skill]["evidence_count"] == 1
    with TestClient(app(), headers=HEADERS) as client:
        assert client.put(url, json=payload).json() == result.json()
        assert client.put(url, json=dict(payload, levels={q["question_id"]: 1})).status_code == 409
        profile = client.get("/api/v1/students/ST001/profile").json()
        current = next(row for row in profile["skill_mastery"] if row["skill_id"] == skill)
        assert current["mastery_score"] == result.json()["skills"][skill]["mastery_score"]
        assert current["evidence_count"] == 1
        plan = client.post("/api/v1/exams/plan", json=body)
        assert plan.json()["skill_classifications"][skill] == "PARTIAL"
        generated = client.post("/api/v1/exams/generate", json=body)
        assert generated.is_success, generated.text
        assert generated.json()["planner_summary"]["skill_classifications"][skill] == "PARTIAL"
