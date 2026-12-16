"""Deterministic student-facing feedback from one submission's grading evidence."""
import sqlite3
from pathlib import Path
from src.api.data_adapter import DEFAULT_BANK

def skill_names(bank_path: Path = DEFAULT_BANK) -> dict[str, str]:
    try:
        db = sqlite3.connect(bank_path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            db.execute("PRAGMA query_only=ON")
            return dict(db.execute("SELECT skill_id, name FROM skills"))
        finally:
            db.close()
    except (sqlite3.Error, OSError, ValueError):
        return {}


def format_skills(names):
    """Join skill labels with natural Vietnamese singular/plural grammar."""
    names = sorted(set(names))
    if not names:
        return ""
    if len(names) == 1:
        return "kỹ năng " + names[0]
    if len(names) == 2:
        return "các kỹ năng " + names[0] + " và " + names[1]
    return "các kỹ năng " + ", ".join(names[:-1]) + " và " + names[-1]

def build_overall_feedback(submissions, names=None):
    names = skill_names() if names is None else names
    grades = [s.get("grading_result") or {} for s in submissions]
    correct = sum(g.get("overall_result") == "CORRECT" for g in grades)
    incorrect = sum(g.get("overall_result") == "INCORRECT" for g in grades)
    uncertain = sum(g.get("overall_result") == "UNCERTAIN" for g in grades)
    strengths, improve = set(), set()
    for submission, grade in zip(submissions, grades):
        if grade.get("grading_status") != "AI_GRADED":
            continue
        verdict = grade.get("overall_result")
        if verdict not in {"CORRECT", "INCORRECT"}:
            continue
        evidence = {skill for error in grade.get("errors") or [] for skill in error.get("skill_ids") or []}
        if verdict == "INCORRECT":
            improve.update(evidence)
        else:
            skill = grade.get("target_skill_id") or grade.get("main_skill_id") or submission.get("target_skill_id") or submission.get("main_skill_id")
            if skill:
                strengths.add(skill)
    mixed = strengths & improve
    strengths -= mixed
    improve |= mixed
    label = lambda ids: sorted({names[s] for s in ids if s in names and names[s].strip()})
    strength_names, improve_names = label(strengths), label(improve)
    if not grades:
        return "Chưa có kết quả để nhận xét."
    if uncertain == len(grades):
        return "Bài làm của em đang chờ giáo viên xem xét. Nhận xét chi tiết sẽ được cập nhật sau khi có kết quả."
    if len(grades) == 1 and correct == 1:
        opening = "Em đã trả lời đúng câu hỏi này."
    elif len(grades) == 1 and incorrect == 1:
        opening = "Em chưa trả lời đúng câu hỏi này."
    elif incorrect == 0 and uncertain == 0:
        opening = f"Em đã làm đúng tất cả {len(grades)} câu hỏi."
    elif incorrect == 0:
        opening = f"Em đã làm đúng {correct}/{len(grades)} câu hỏi."
    elif correct == 0 and uncertain == 0:
        opening = f"Em chưa làm đúng câu nào trong {len(grades)} câu hỏi."
    else:
        opening = f"Em đã làm đúng {correct}/{len(grades)} câu hỏi."
    sentences = [opening]
    if strength_names:
        sentences.append("Em làm tốt ở " + format_skills(strength_names) + ".")
    if improve_names:
        sentences.append(("Em cần luyện tập thêm " if mixed else "Em cần củng cố ") + format_skills(improve_names) + ".")
        errors = [e for g in grades for e in g.get("errors", [])]
        if any(e.get("error_type") == "INCOMPLETE_SOLUTION" for e in errors):
            sentences.append("Em hãy trình bày đầy đủ các bước lập luận và tính toán.")
        elif any(e.get("error_type") == "ARITHMETIC_ERROR" for e in errors):
            sentences.append("Em hãy kiểm tra lại các phép tính trong bài.")
    elif strength_names and correct == len(grades):
        sentences.append("Hãy tiếp tục phát huy nhé!")
    if uncertain:
        sentences.append(f"Có {uncertain} câu đang chờ giáo viên xem xét.")
    return " ".join(sentences)
