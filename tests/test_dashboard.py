"""Dashboard policy, calendar boundaries and durable completion deduplication."""

import json
from datetime import datetime
from types import SimpleNamespace

from src.api.dashboard import dashboard
from src.api.schemas import StudentProfileResponse
from src.grading.store import GradingStore


def profile(student_id, score=None, count=0, grade=10):
    return StudentProfileResponse(
        student_id=student_id, student_name=student_id, grade_level=grade,
        skill_mastery=[{"skill_id": "A001", "mastery_score": score, "evidence_count": count}],
    )


def assignment(exam_id, approved_at):
    return {"exam_id": exam_id, "revision": 2, "teacher_review": {"approved_at": approved_at}}


def summary(profiles, assignments=None, completions=None, **kwargs):
    data = SimpleNamespace(
        list_students=lambda: profiles,
        topic=SimpleNamespace(grade_level=10, skills=[SimpleNamespace(skill_id="A001", name="Quy tắc cộng")]),
    )
    exams = SimpleNamespace(approved_history=lambda sid: (assignments or {}).get(sid, []))
    grading = SimpleNamespace(assignment_completions=lambda: completions or {})
    return dashboard(data, exams, grading, lambda _, sid: next(p for p in profiles if p.student_id == sid),
                     at=datetime.fromisoformat("2026-12-16T09:00:00+00:00"), **kwargs)


def test_support_uses_planner_policy_and_all_students_not_first_four():
    profiles = [profile(f"S{i}") for i in range(4)] + [
        profile("PARTIAL", 0, 2), profile("WEAK", 1, 3), profile("ACHIEVED", 2, 3),
        profile("OTHER_GRADE", 0, 3, grade=11),
    ]
    result = summary(profiles)
    assert result["total_students"] == 8
    assert result["support_students"] == 1
    assert result["attention_students"][0]["student_id"] == "WEAK"
    assert result["weak_skills"] == [{"skill_id": "A001", "name": "Quy tắc cộng", "students": 1}]
    assert summary(profiles, grade_level=11)["support_students"] == 0
    assert summary(profiles, grade_level=12)["total_students"] == 0


def test_completion_requires_all_weekly_assignments_and_counts_students_per_day():
    profiles = [profile("S1"), profile("S2"), profile("S3")]
    result = summary(profiles, {
        "S1": [assignment("E1", "2026-12-14T00:00:00+07:00"), assignment("E2", "2026-12-15T00:00:00+07:00")],
        "S2": [assignment("E3", "2026-12-14T00:00:00+07:00"), assignment("E4", "2026-12-15T00:00:00+07:00")],
        "S3": [assignment("OLD", "2026-12-10T00:00:00+07:00")],
    }, {
        ("S1", "E1", 2): datetime.fromisoformat("2026-12-15T12:00:00+07:00"),
        ("S1", "E2", 2): datetime.fromisoformat("2026-12-15T13:00:00+07:00"),
        ("S2", "E3", 2): datetime.fromisoformat("2026-12-15T13:00:00+07:00"),
        ("S3", "OLD", 2): datetime.fromisoformat("2026-12-15T13:00:00+07:00"),
    })
    assert result["assigned_students"] == 2
    assert result["completed_students"] == 1
    assert result["daily_completions"][1]["students"] == 3
    assert len(result["daily_completions"]) == 7


def test_last_week_and_vietnam_midnight_boundary():
    profiles = [profile("S1")]
    assignments = {"S1": [assignment("SUN", "2026-12-13T23:00:00+07:00"),
                           assignment("MON", "2026-12-13T17:00:00+00:00")]}
    completions = {("S1", "SUN", 2): datetime.fromisoformat("2026-12-13T16:59:59+00:00"),
                   ("S1", "MON", 2): datetime.fromisoformat("2026-12-13T17:00:00+00:00")}
    current = summary(profiles, assignments, completions)
    previous = summary(profiles, assignments, completions, period="last_week")
    assert current["start_date"] == "2026-12-14"
    assert current["daily_completions"][0]["students"] == 1
    assert previous["start_date"] == "2026-12-07"
    assert previous["end_date"] == "2026-12-13"
    assert previous["daily_completions"][6]["students"] == 1
    assert current["completed_students"] == previous["completed_students"] == 1


def test_current_support_ranking_is_independent_of_assignment_week():
    profiles = [profile("Z", 1, 3), profile("C", 0, 3), profile("B", 1, 3),
                profile("A", 0, 3), profile("D", 1, 3)]
    assignments = {"Z": [assignment("E", "2026-12-13T23:00:00+07:00")]}
    pending = summary(profiles, assignments, period="last_week")
    assert (pending["assigned_students"], pending["completed_students"]) == (1, 0)
    completions = {("Z", "E", 2): datetime.fromisoformat("2026-12-14T00:05:00+07:00")}
    previous = summary(profiles, assignments, completions, period="last_week")
    current = summary(profiles, assignments, completions)
    assert previous["completed_students"] == 1
    assert current["assigned_students"] == current["completed_students"] == 0
    assert current["daily_completions"][0]["students"] == 1
    assert previous["attention_students"] == current["attention_students"]
    assert [s["student_id"] for s in current["attention_students"]] == ["A", "C", "B", "D", "Z"]
    profiles[0] = profile("Z", 2, 4)
    updated = summary(profiles, assignments, completions, period="last_week")
    assert updated["support_students"] == updated["weak_skills"][0]["students"] == 4
    assert updated["completed_students"] == 1


def test_completion_store_is_read_only_and_uses_first_success(tmp_path):
    store = GradingStore(tmp_path / "grading.db")
    assert store.assignment_completions() == {}
    assert not store.path.exists()
    store.initialize()
    with store.connection() as db:
        for i, (state, mode, date) in enumerate([
            ("FAILED", "approved_snapshot", "2026-12-14T10:00:00+07:00"),
            ("COMPLETED", "approved_snapshot", "2026-12-15T10:00:00+07:00"),
            ("COMPLETED", "approved_snapshot", "2026-12-16T10:00:00+07:00"),
            ("COMPLETED", "experimental", "2026-12-13T10:00:00+07:00"),
        ]):
            metadata = dict(student_id="S1", test_id="E1", exam_revision=2, mode=mode, finished_at=date)
            db.execute("INSERT INTO grading_jobs VALUES (?,?,?,?,?,?,?,?)",
                       (str(i), str(i), "hash", "{}", "{}", state, json.dumps(metadata), "{}"))
    assert store.assignment_completions() == {("S1", "E1", 2): datetime.fromisoformat("2026-12-15T10:00:00+07:00")}
