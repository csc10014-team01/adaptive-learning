"""Full regeneration resolves stored references, never client-supplied sources."""

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app

HEADERS = {"Authorization": "Bearer regeneration-test"}
REQUEST = {
    "student_id": "ST006", "generation_mode": "adaptive",
    "selected_topic_ids": ["combinatorics"], "total_questions": 10, "duration_minutes": 45,
}


@pytest.fixture
def client(tmp_path):
    app = create_app(backend="fake", profile_source="m3", teacher_token="regeneration-test",
                     exam_db=tmp_path / "exams.db", instance_seed=0)
    with TestClient(app, headers=HEADERS) as client:
        yield client


def generate(client, body):
    response = client.post("/api/v1/exams/generate", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def sources(exam, kind):
    return {q["source_ref"]["id"] for q in exam["questions"] if q["source_ref"]["kind"] == kind}


def reference(exam):
    return {**REQUEST, "previous_exam_id": exam["exam_id"], "previous_exam_revision": exam["revision"]}


def test_first_generation_and_full_regeneration_preserve_blueprint_and_previous_exam(client):
    initial = generate(client, REQUEST)
    ordinary = generate(client, REQUEST)
    assert sources(initial, "template") == sources(ordinary, "template")
    assert sources(initial, "question") == sources(ordinary, "question")

    fresh = generate(client, reference(initial))
    assert fresh["exam_id"] != initial["exam_id"] and fresh["revision"] == 1
    assert not sources(initial, "template") & sources(fresh, "template")
    assert {"QA0040", "QA0005", "QA0054", "QA0057"}.isdisjoint(sources(fresh, "question"))
    assert {"QA0010", "QA0118", "QA0119"} <= sources(fresh, "question")
    assert fresh["total_questions"] == initial["total_questions"] == 10
    assert [(q["target_skill_id"], q["cognitive_level"]) for q in fresh["questions"]] == [
        (q["target_skill_id"], q["cognitive_level"]) for q in initial["questions"]
    ]
    assert fresh["planner_summary"]["quota_summary"] == initial["planner_summary"]["quota_summary"]
    assert client.get(f"/api/v1/exams/{initial['exam_id']}").json() == initial
    assert client.app.state.exams.get_revision(initial["exam_id"], 1).model_dump(mode="json") == initial

    following = generate(client, reference(fresh))
    assert not sources(fresh, "template") & sources(following, "template")
    assert client.get(f"/api/v1/exams/{fresh['exam_id']}").json() == fresh


@pytest.mark.parametrize("mutation,code", [
    ("missing", "EXAM_NOT_FOUND"), ("revision", "EXAM_REVISION_CONFLICT"),
    ("student", "REGENERATION_REFERENCE_MISMATCH"),
    ("count", "REGENERATION_REFERENCE_MISMATCH"),
    ("duration", "REGENERATION_REFERENCE_MISMATCH"),
])
def test_invalid_reference_is_rejected_without_generation_or_storage(client, mutation, code):
    initial = generate(client, REQUEST)
    body = reference(initial)
    if mutation == "missing":
        body["previous_exam_id"] = "DOES_NOT_EXIST"
    elif mutation == "revision":
        body["previous_exam_revision"] = 99
    elif mutation == "student":
        body["student_id"] = "ST010"
    elif mutation == "count":
        body["total_questions"] = 9
    else:
        body["duration_minutes"] = 60
    response = client.post("/api/v1/exams/generate", json=body)
    assert response.status_code == (404 if mutation == "missing" else 409)
    assert response.json()["error"]["code"] == code
    with client.app.state.exams._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM exam_drafts").fetchone()[0] == 1
    assert client.get(f"/api/v1/exams/{initial['exam_id']}").json() == initial


@pytest.mark.parametrize("changes", [
    {"previous_exam_revision": 1},
    {"previous_exam_id": "EX", "previous_exam_revision": 0},
    {"previous_exam_id": "EX", "previous_template_ids": ["EA0001"]},
    {"previous_exam_id": "EX", "generation_mode": "default_blueprint",
     "difficulty_distribution": {"recognition": 25, "understanding": 35, "application": 30, "advanced_application": 10}},
])
def test_invalid_or_client_authored_source_preferences_rejected(client, changes):
    response = client.post("/api/v1/exams/generate", json={**REQUEST, **changes})
    assert response.status_code == 422


def test_previous_standard_exam_cannot_be_used_for_adaptive_preferences(client):
    body = {**REQUEST, "generation_mode": "default_blueprint", "difficulty_distribution": {
        "recognition": 25, "understanding": 35, "application": 30, "advanced_application": 10,
    }}
    initial = generate(client, body)
    response = client.post("/api/v1/exams/generate", json=reference(initial))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REGENERATION_REFERENCE_MISMATCH"
    assert client.get(f"/api/v1/exams/{initial['exam_id']}").json() == initial


def test_reference_id_without_optional_revision_is_supported(client):
    initial = generate(client, REQUEST)
    fresh = generate(client, {**REQUEST, "previous_exam_id": initial["exam_id"]})
    assert not sources(initial, "template") & sources(fresh, "template")
    assert client.get(f"/api/v1/exams/{initial['exam_id']}").json() == initial
