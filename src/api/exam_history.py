"""Teacher-facing projection of immutable assignments and their latest attempts."""

import sqlite3

from src.api.data_adapter import ApiFailure
from src.grading.overall_feedback import build_overall_feedback


def exam_history(exams, grading, student_id):
    try:
        snapshots = exams.approved_history(student_id)
        jobs = grading.latest_snapshot_jobs(student_id) if snapshots else {}
        return {
            "items": [
                _assignment(exam, jobs.get((exam["exam_id"], exam["revision"])))
                for exam in snapshots
            ]
        }
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError) as exc:
        raise ApiFailure(
            500, "HISTORY_UNAVAILABLE", "Không thể tải lịch sử bài kiểm tra."
        ) from exc


def _assignment(exam, job):
    state, request, result = job or (None, {}, {})
    answers = {
        a["question_id"]: a["student_answer"] for a in request.get("answers", [])
    }
    grades = {}
    if state == "COMPLETED":
        grades = {s["question_id"]: s["grading_result"] for s in result["submissions"]}

    questions = []
    for q in sorted(exam["questions"], key=lambda item: item["order_index"]):
        key = q["question_id"]
        grade = grades.get(key) or {}
        errors = grade.get("errors") or []
        questions.append(
            {
                "question_id": key,
                "content_latex": q["content_latex"],
                "student_answer": answers.get(key, ""),
                "overall_result": grade.get("overall_result"),
                "reason": errors[0]["reason"] if errors else None,
            }
        )
    return {
        "exam_id": exam["exam_id"],
        "revision": exam["revision"],
        "approved_at": exam["teacher_review"]["approved_at"],
        "title": exam["title"],
        "state": state,
        "feedback": build_overall_feedback([
            {
                **submission,
                "target_skill_id": next(
                    (q.get("target_skill_id") or q.get("primary_skill_id")
                     for q in exam["questions"]
                     if q["question_id"] == submission["question_id"]),
                    None,
                ),
            }
            for submission in result.get("submissions", [])
        ]) if state == "COMPLETED" else None,
        "questions": questions,
    }
