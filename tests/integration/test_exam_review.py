"""Durable teacher review and regeneration using a local HTTP provider double."""

import json
import shutil
import sqlite3

from fastapi.testclient import TestClient
import pytest

from src.api.data_adapter import ApiFailure, DEFAULT_BANK
from src.api.exam_store import SQLiteExamStore
from src.api.main import create_app
from src.api.schemas import ApproveExamRequest, ExamResponse
from src.orchestration.review_service import approve_exam
from tests.integration import test_real_api
from tests.integration.test_real_api import HEADERS, payload

ollama = test_real_api.ollama


def approve_payload(exam):
    return {"expected_revision": exam["revision"],
            "accepted_question_ids": [q["question_id"] for q in exam["questions"]], "notes": "Checked all questions."}


def test_approval_regeneration_and_revision_history_survive_restart(tmp_path, ollama):
    qwen, calls, state = ollama
    path = tmp_path / "exams.db"
    app = create_app(backend="qwen", teacher_token="teacher-test", qwen_client=qwen, instance_seed=42, exam_db=path)
    with TestClient(app, headers=HEADERS) as c:
        exam = c.post("/api/v1/exams/generate", json=payload()).json()
        base = "/api/v1/exams/" + exam["exam_id"]
        accepted = c.post(base + "/approve", json=approve_payload(exam))
        assert accepted.status_code == 200, accepted.text
        approved = accepted.json()
        assert approved["status"] == "approved" and approved["revision"] == 2
        assert all(q["validation"]["teacher_approved"] for q in approved["questions"])
        template_count = sum(q["source_ref"]["kind"] == "template" for q in exam["questions"])
        assert len(calls) == template_count and template_count > 0
        assert c.post(base + "/approve", json=approve_payload(exam)).status_code == 409
        index = next(i for i, q in enumerate(exam["questions"]) if q["source_ref"]["kind"] == "template")
        qid = exam["questions"][index]["question_id"]
        url = base + f"/questions/{qid}/regenerate"
        assert c.post(url, json={"expected_revision": 1}).status_code == 409
        regenerated = c.post(url, json={"expected_revision": 2})
        assert regenerated.status_code == 200, regenerated.text
        updated = regenerated.json()
        assert updated["revision"] == 3 and updated["status"] == "pending_teacher_review"
        assert updated["teacher_review"] is None
        assert not updated["questions"][index]["validation"]["teacher_approved"]
        assert all(old == new for i, (old, new) in enumerate(zip(approved["questions"], updated["questions"])) if i != index)
        assert updated["questions"][index]["question_id"] != qid
        assert updated["questions"][index]["template_instance"] != exam["questions"][index]["template_instance"] or updated["questions"][index]["template_presentation"] != exam["questions"][index]["template_presentation"]
        assert updated["questions"][index]["source_ref"]["id"] != exam["questions"][index]["source_ref"]["id"]
        assert len(calls) == template_count + 1
    with TestClient(create_app(backend="qwen", teacher_token="teacher-test", exam_db=path), headers=HEADERS) as c:
        assert c.get(base).json() == updated
    with sqlite3.connect(path) as connection:
        versions = connection.execute("SELECT revision, body FROM exam_revisions ORDER BY revision").fetchall()
    assert [v[0] for v in versions] == [1, 2, 3]
    assert json.loads(versions[1][1])["teacher_review"]["notes"] == "Checked all questions."


def test_invalid_template_replacement_falls_back_to_bank_and_preserves_other_approved_questions(tmp_path, ollama):
    qwen, calls, state = ollama
    app = create_app(backend="qwen", teacher_token="teacher-test", qwen_client=qwen, instance_seed=42, exam_db=tmp_path / "e.db")
    with TestClient(app, headers=HEADERS) as c:
        exam = c.post("/api/v1/exams/generate", json=payload()).json()
        base = "/api/v1/exams/" + exam["exam_id"]
        approved = c.post(base + "/approve", json=approve_payload(exam)).json()
        state["kind"] = "numbers"
        target = next(q for q in exam["questions"] if q["source_ref"]["kind"] == "template")
        result = c.post(base + f"/questions/{target['question_id']}/regenerate",
                        json={"expected_revision": 2})
        assert result.status_code == 200, result.text
        updated = result.json()
        changed = updated["questions"][target["order_index"] - 1]
        assert changed["source_ref"]["kind"] == "question"
        assert changed["source_ref"]["id"] != target["source_ref"]["id"]
        assert all(old == new for old, new in zip(approved["questions"], updated["questions"])
                   if old["question_id"] != target["question_id"])
        assert c.app.state.exams.get_revision(exam["exam_id"], 2).model_dump(mode="json") == approved


def test_review_requires_access_and_valid_question_ids():
    app = create_app(backend="fake", teacher_token="teacher-test")
    with TestClient(app) as c:
        req = payload("DEMO_NEW_001", generation_mode="default_blueprint")
        exam = c.post("/api/v1/exams/generate", json=req, headers=HEADERS).json()
        url = f"/api/v1/exams/{exam['exam_id']}/approve"
        assert c.post(url, json=approve_payload(exam)).status_code == 401
        body = approve_payload(exam)
        body["accepted_question_ids"] = ["UNKNOWN"]
        assert c.post(url, json=body, headers=HEADERS).status_code == 422
        assert c.post(url, json=approve_payload(exam), headers=HEADERS).status_code == 200


def test_store_rejects_stale_write(tmp_path, ollama):
    qwen, _, _ = ollama
    path = tmp_path / "e.db"
    with TestClient(create_app(backend="qwen", teacher_token="teacher-test", qwen_client=qwen, instance_seed=42, exam_db=path), headers=HEADERS) as c:
        draft = c.post("/api/v1/exams/generate", json=payload()).json()
    original = ExamResponse.model_validate(draft)
    accepted = approve_exam(original, ApproveExamRequest.model_validate(approve_payload(draft)))
    first, second = SQLiteExamStore(path), SQLiteExamStore(path)
    first.replace(accepted, expected_revision=1)
    with pytest.raises(ApiFailure) as failure:
        second.replace(accepted, expected_revision=1)
    assert failure.value.code == "EXAM_REVISION_CONFLICT"


def test_changed_template_blocks_regeneration_before_model_call(tmp_path, ollama):
    qwen, calls, _ = ollama
    bank = tmp_path / "questions.db"
    shutil.copyfile(DEFAULT_BANK, bank)
    app = create_app(backend="qwen", teacher_token="teacher-test", qwen_client=qwen, instance_seed=42, exam_db=tmp_path / "e.db", bank_path=bank)
    with TestClient(app, headers=HEADERS) as c:
        draft = c.post("/api/v1/exams/generate", json=payload()).json()
        first = next(q for q in draft["questions"] if q["source_ref"]["kind"] == "template")
        with sqlite3.connect(bank) as connection:
            connection.execute("DELETE FROM question_template_skills WHERE template_id = ?", (first["source_ref"]["id"],))
        before = len(calls)
        url = f"/api/v1/exams/{draft['exam_id']}/questions/{first['question_id']}/regenerate"
        result = c.post(url, json={"expected_revision": 1})
        assert result.status_code == 409 and result.json()["error"]["code"] == "SOURCE_CHANGED"
        assert len(calls) == before


def test_generator_cannot_self_approve():
    from src.api.data_adapter import StaticDataAdapter
    from src.api.services import FakeExamGenerator

    class SelfApproving:
        def generate(self, req, student):
            draft = FakeExamGenerator(StaticDataAdapter()).generate(req, student)
            return approve_exam(draft, ApproveExamRequest(expected_revision=1,
                accepted_question_ids=[q.question_id for q in draft.questions]))

    app = create_app(backend="fake", teacher_token="teacher-test", generator=SelfApproving())
    with TestClient(app, headers=HEADERS) as c:
        result = c.post("/api/v1/exams/generate", json=payload("DEMO_NEW_001", generation_mode="default_blueprint"))
        assert result.status_code == 500 and result.json()["error"]["code"] == "INVALID_EXAM_OUTPUT"
