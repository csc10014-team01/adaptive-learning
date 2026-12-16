from src.grading.overall_feedback import build_overall_feedback, format_skills, skill_names

NAMES = {"A001": "Quy tắc cộng", "A002": "Quy tắc nhân"}


def test_skill_list_grammar_for_strengths_weaknesses_and_mixed_performance():
    assert format_skills(["Hoán vị"]) == "kỹ năng Hoán vị"
    assert format_skills(["Tổ hợp", "Hoán vị"]) == "các kỹ năng Hoán vị và Tổ hợp"
    assert format_skills(["Quy tắc nhân", "Hoán vị", "Quy tắc cộng"]) == (
        "các kỹ năng Hoán vị, Quy tắc cộng và Quy tắc nhân"
    )

    two_strengths = build_overall_feedback([
        submission("CORRECT", skill="A001"),
        submission("CORRECT", skill="A002"),
    ], NAMES)
    assert "Em làm tốt ở các kỹ năng Quy tắc cộng và Quy tắc nhân." in two_strengths

    two_weaknesses = build_overall_feedback([
        submission("INCORRECT", errors=[{"error_type": "METHOD_OR_CONDITION_ERROR", "step": 1, "skill_ids": ["A001"]}]),
        submission("INCORRECT", errors=[{"error_type": "METHOD_OR_CONDITION_ERROR", "step": 1, "skill_ids": ["A002"]}]),
    ], NAMES)
    assert "Em cần củng cố các kỹ năng Quy tắc cộng và Quy tắc nhân." in two_weaknesses

    mixed = build_overall_feedback([
        submission("CORRECT", skill="A001"),
        submission("CORRECT", skill="A002"),
        submission("INCORRECT", errors=[{"error_type": "METHOD_OR_CONDITION_ERROR", "step": 1, "skill_ids": ["A001"]}]),
        submission("INCORRECT", errors=[{"error_type": "METHOD_OR_CONDITION_ERROR", "step": 1, "skill_ids": ["A002"]}]),
    ], NAMES)
    assert "Em cần luyện tập thêm các kỹ năng Quy tắc cộng và Quy tắc nhân." in mixed

def submission(verdict, *, skill="A001", errors=None, status="AI_GRADED"):
    return {
        "target_skill_id": skill,
        "grading_result": {
            "overall_result": verdict,
            "grading_status": status,
            "errors": errors or [],
        },
    }

def test_correct_empty_errors_uses_only_main_skill_and_catalog_names():
    assert len(skill_names()) == 9
    row = submission("CORRECT", skill="A001")
    row["skill_ids"] = ["A001", "A002"]
    text = build_overall_feedback([row], NAMES)
    assert text.startswith("Em đã trả lời đúng câu hỏi này.")
    assert "Quy tắc cộng" in text
    assert "Quy tắc nhân" not in text
    assert "A001" not in text

def test_single_incorrect_wording_and_incomplete_recommendation():
    row = submission("INCORRECT", errors=[
        {"error_type": "INCOMPLETE_SOLUTION", "step": 0, "skill_ids": ["A002"]},
    ])
    text = build_overall_feedback([row], NAMES)
    assert text.startswith("Em chưa trả lời đúng câu hỏi này.")
    assert "trình bày đầy đủ" in text
    assert "A002" not in text and "QW_" not in text

def test_overlapping_performance_is_deduplicated_and_described_as_inconsistent():
    correct = submission("CORRECT", skill="A001")
    incorrect = submission("INCORRECT", errors=[
        {"error_type": "METHOD_OR_CONDITION_ERROR", "step": 1, "skill_ids": ["A001"]},
    ])
    text = build_overall_feedback([correct, incorrect], NAMES)
    assert text.count("Quy tắc cộng") == 1
    assert "luyện tập thêm kỹ năng Quy tắc cộng" in text
    assert "làm tốt ở kỹ năng Quy tắc cộng" not in text

def test_uncertain_is_not_incorrect_and_all_uncertain_copy_is_not_repetitive():
    one = submission("UNCERTAIN", status="NEEDS_REVIEW")
    text = build_overall_feedback([one], NAMES)
    assert "đang chờ giáo viên xem xét" in text
    assert "chưa trả lời đúng" not in text
    all_pending = build_overall_feedback([one, one], NAMES)
    assert all_pending.count("chờ giáo viên xem xét") == 1

def test_unknown_names_are_omitted_and_legacy_feedback_is_rebuilt():
    legacy = "Các kỹ năng có lỗi đã ghi nhận: A002. Câu QW_123 cần xem lại."
    row = submission("INCORRECT", errors=[
        {"error_type": "METHOD_OR_CONDITION_ERROR", "step": 1, "skill_ids": ["A002", "A009"]},
    ])
    text = build_overall_feedback([row], {"A002": "Quy tắc nhân"})
    assert text != legacy
    assert "Quy tắc nhân" in text
    assert "A002" not in text and "A009" not in text and "QW_123" not in text

def test_correct_and_incorrect_skill_evidence_are_not_conflated():
    rows = [
        submission("CORRECT", skill="A001"),
        submission("INCORRECT", errors=[
            {"error_type": "METHOD_OR_CONDITION_ERROR", "step": 1, "skill_ids": ["A002"]},
        ]),
        submission("UNCERTAIN", status="NEEDS_REVIEW"),
    ]
    text = build_overall_feedback(rows, NAMES)
    assert "đúng 1/3" in text
    assert "Quy tắc cộng" in text and "Quy tắc nhân" in text
    assert "câu đang chờ giáo viên xem xét" in text
