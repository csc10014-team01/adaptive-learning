"""Read-only teacher dashboard over assignments and current skill assessments."""

from datetime import datetime, time, timedelta, timezone
from typing import Literal

from src.exam_generator.adaptation.planner import RuleBasedPlanner

Period = Literal["this_week", "last_week"]
LOCAL_TIME = timezone(timedelta(hours=7))


def dashboard(data, exams, grading, current_profile, *, grade_level=None,
              period: Period = "this_week", at=None):
    at = (at or datetime.now(timezone.utc)).astimezone(LOCAL_TIME)
    start_date = at.date() - timedelta(days=at.weekday() + (7 if period == "last_week" else 0))
    start = datetime.combine(start_date, time.min, LOCAL_TIME)
    end = start + timedelta(days=7)
    students = [s for s in data.list_students() if grade_level is None or s.grade_level == grade_level]
    planner = RuleBasedPlanner(data)
    skills = {s.skill_id: s.name for s in data.topic.skills}
    weak_counts = dict.fromkeys(skills, 0)
    attention = []
    assigned_students, completed_students = set(), set()
    daily = [set() for _ in range(7)]
    completions = grading.assignment_completions()

    for student in students:
        profile = current_profile(data, student.student_id)
        scope = sorted(skills) if profile.grade_level == data.topic.grade_level else []
        classifications = planner.classify(profile, scope)
        weak = [key for key in scope if classifications[key] == "WEAK"]
        for key in weak:
            weak_counts[key] += 1
        if weak:
            scores = {s.skill_id: s.mastery_score for s in profile.skill_mastery}
            attention.append({
                "student_id": student.student_id, "student_name": student.student_name,
                "grade_level": student.grade_level,
                "weak_skills": [{"skill_id": key, "name": skills[key]} for key in weak],
                "lowest_mastery": min(scores[key] for key in weak),
            })

        assignments = exams.approved_history(student.student_id)
        weekly = []
        for exam in assignments:
            key = (student.student_id, exam["exam_id"], exam["revision"])
            completed_at = completions.get(key)
            if start <= datetime.fromisoformat(exam["teacher_review"]["approved_at"]) < end:
                weekly.append(completed_at is not None and completed_at <= at)
            if completed_at is not None and start <= completed_at < end and completed_at <= at:
                daily[(completed_at.astimezone(LOCAL_TIME).date() - start_date).days].add(student.student_id)
        if weekly:
            assigned_students.add(student.student_id)
            if all(weekly):
                completed_students.add(student.student_id)

    attention.sort(key=lambda s: (-len(s["weak_skills"]), s["lowest_mastery"], s["student_id"]))
    return {
        "updated_at": at.isoformat(), "period": period,
        "start_date": start_date.isoformat(), "end_date": (end.date() - timedelta(days=1)).isoformat(),
        "total_students": len(students), "assigned_students": len(assigned_students),
        "completed_students": len(completed_students), "support_students": len(attention),
        "daily_completions": [{"date": (start_date + timedelta(days=i)).isoformat(),
                               "students": len(ids)} for i, ids in enumerate(daily)],
        "weak_skills": [{"skill_id": key, "name": skills[key], "students": count}
                        for key, count in sorted(weak_counts.items(), key=lambda item: (-item[1], item[0]))
                        if count],
        "attention_students": attention,
    }
