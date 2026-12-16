import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.grading.config import GradingConfig

STUDENT = "DEMO_NEW_001"
OTHER = "DEMO_PARTIAL_001"
URL = f"/api/v1/students/{STUDENT}/exam-history"


def snapshot(db, revision, student=STUDENT, status="approved"):
    exam = {
        "exam_id": "test",
        "revision": revision,
        "student_id": student,
        "status": status,
        "teacher_review": {"approved_at": f"2025-12-{revision:02}T10:00:00Z"},
        "title": f"Đề {revision}",
        "questions": [
            {"question_id": f"q{i}", "order_index": i, "content_latex": f"Bài {i}",
             "target_skill_id": "A001"}
            for i in (3, 1, 2)
        ],
    }
    db.execute(
        "INSERT INTO exam_revisions VALUES (?, ?, ?)",
        ("test", revision, json.dumps(exam)),
    )


def attempt(db, revision, state, student=STUDENT, mode="approved_snapshot"):
    meta = {
        "mode": mode,
        "test_id": "test",
        "student_id": student,
        "exam_revision": revision,
    }
    request = {
        "answers": [
            {"question_id": "q1", "student_answer": "Một\nHai <b>"},
            {"question_id": "q3", "student_answer": ""},
        ]
    }
    result = {
        "feedback": "Các kỹ năng có lỗi đã ghi nhận: A009.",
        "submissions": [
            {
                "question_id": f"q{i}",
                "answer": "generated",
                "grading_result": {
                    "overall_result": grade,
                    "grading_status": "AI_GRADED",
                    "target_skill_id": "A001",
                    "errors": []
                    if i == 1
                    else [{"reason": "first"}, {"reason": "next"}],
                },
            }
            for i, grade in [(2, "UNCERTAIN"), (3, "INCORRECT"), (1, "CORRECT")]
        ],
    }
    db.execute(
        "INSERT INTO grading_jobs (metadata_json, state, request_json, result_json) VALUES (?,?,?,?)",
        (json.dumps(meta), state, json.dumps(request), json.dumps(result)),
    )


@pytest.fixture
def client(tmp_path):
    app = create_app(
        teacher_token="test",
        backend="fake",
        profile_source="json",
        exam_db=tmp_path / "exams.db",
        grading_config=GradingConfig(db_path=tmp_path / "grading.db"),
    )
    with app.state.exams._connect() as db:
        snapshot(db, 1)
        snapshot(db, 2)
        snapshot(db, 3, status="pending_teacher_review")
        snapshot(db, 4, OTHER)
    with TestClient(app, headers={"Authorization": "Bearer test"}) as c:
        yield c


def test_ungraded_and_access(client, tmp_path):
    assert client.get(URL, headers={"Authorization": ""}).status_code == 401
    assert client.get(URL.replace(STUDENT, "UNKNOWN")).status_code == 404
    items = client.get(URL).json()["items"]
    assert [e["revision"] for e in items] == [2, 1]
    assert [q["content_latex"] for q in items[0]["questions"]] == [
        "Bài 1",
        "Bài 2",
        "Bài 3",
    ]
    assert not (tmp_path / "grading.db").exists()
    assert client.get(URL.replace(STUDENT, OTHER)).json()["items"][0]["revision"] == 4
    with sqlite3.connect(tmp_path / "grading.db") as db:
        assert client.get(URL).json()["items"] == items
        db.execute("CREATE TABLE grading_jobs (broken TEXT)")
    assert client.get(URL).status_code == 500


@pytest.mark.parametrize("state", ["FAILED", "INTERRUPTED", "QUEUED", "RUNNING"])
def test_latest_per_revision(client, tmp_path, state):
    with sqlite3.connect(tmp_path / "grading.db") as db:
        db.execute(
            "CREATE TABLE grading_jobs (metadata_json, state, request_json, result_json)"
        )
        attempt(db, 2, "FAILED")
        attempt(db, 2, "COMPLETED")
        attempt(db, 2, "RUNNING", OTHER)
        attempt(db, 2, "FAILED", mode="experimental")
        attempt(db, 1, state)
    completed, pending = client.get(URL).json()["items"]
    assert completed["state"] == "COMPLETED"
    assert "Em đã làm đúng" in completed["feedback"]
    assert "A009" not in completed["feedback"]
    a, b, c = completed["questions"]
    assert a["student_answer"] == "Một\nHai <b>"
    assert b["overall_result"] == "UNCERTAIN" and b["reason"] == "first"
    assert b["student_answer"] == c["student_answer"] == ""
    assert pending["state"] == state and pending["feedback"] is None
    assert pending["questions"][0]["student_answer"] == a["student_answer"]
    assert pending["questions"][0]["overall_result"] is None
