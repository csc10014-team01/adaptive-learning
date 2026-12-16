"""Counting diagnosis repairs preserve source, arithmetic and stopping safeguards."""

import copy
import json

import pytest

from src.grading import engine
from src.grading.config import GradingConfig
from src.grading.qwen_client import QwenClient
from src.grading.adapter import normalize_grading_reference
from tests.grading.test_engine import MODEL, REPLAYS, envelope


def qa0010_case(student_answer):
    return {
        "question_id": "QA0010",
        "question_text": "Có bao nhiêu số tự nhiên có chín chữ số mà các chữ số được viết theo thứ tự giảm dần?",
        "rubric": [{"id": "R1", "description": "Lập luận theo điều kiện đề bài và kết luận số lượng.",
                    "skill_ids": ["A003"]}],
        "reference_answer": normalize_grading_reference("10 số tự nhiên"),
        "reference_unit_category": engine.counting_unit_category("10 số tự nhiên"),
        "student_answer": student_answer,
        "skill_ids": ["A003"],
    }


def qa0010_proposal(answer, decision="CORRECT"):
    return {"steps": [{"evidence": answer, "description": "Áp dụng điều kiện của đề để xác định số lượng.",
                       "rubric_ids": ["R1"], "decision": decision, "skill_errors": []}],
            "final_answer_quote": answer.rsplit("là ", 1)[-1]}


@pytest.mark.parametrize("conclusion", ["10 số tự nhiên", "10 số", "10"])
def test_qa0010_counting_conclusions_share_value_after_rubric(conclusion):
    answer = "Theo điều kiện đề bài, kết quả đếm là " + conclusion + "."
    case = qa0010_case(answer)
    proposal = qa0010_proposal(answer)
    result, diag = engine.validate_case(case, proposal)
    assert result["overall_result"] == "CORRECT"
    assert diag["final_answer_extraction"]["normalized_value"] == "10"


def test_qa0010_bare_value_is_read_but_incomplete_work_is_not_correct():
    assert engine.normalize_answer_quote("10") == (10, "quoted_expression")
    result, diag = engine.validate_case(
        qa0010_case("10"), qa0010_proposal("10", decision="INCOMPLETE_SOLUTION")
    )
    assert result["overall_result"] == "INCORRECT"
    assert result["final_answer_correct"] is not True


def test_qa0010_wrong_count_and_conflicting_conclusions_are_not_accepted():
    wrong = "Theo điều kiện đề bài, kết quả đếm là 11 số."
    result, diag = engine.validate_case(qa0010_case(wrong), qa0010_proposal(wrong))
    assert result["overall_result"] == "UNCERTAIN"
    assert diag["final_answer_extraction"]["normalized_value"] == "11"

    conflicting = "Theo điều kiện đề bài, kết quả đếm là 10 số tự nhiên và 11 số tự nhiên."
    result, diag = engine.validate_case(qa0010_case(conflicting), qa0010_proposal(conflicting))
    assert result["overall_result"] == "UNCERTAIN"
    assert "normalized_value" not in diag["final_answer_extraction"]

    wrong_unit = "Theo điều kiện đề bài, kết quả đếm là 10 cách."
    result, diag = engine.validate_case(qa0010_case(wrong_unit), qa0010_proposal(wrong_unit))
    assert result["overall_result"] == "UNCERTAIN"
    assert diag["review_kind"] == "semantic"


@pytest.mark.parametrize("defect", ["true_arithmetic", "rubric_as_evidence"])
def test_repair_reassesses_actual_counting_action_without_weakening_validator(defect):
    case = copy.deepcopy(next(r["case"] for r in REPLAYS if r["name"] == "P06"))
    accepted = {
        "steps": [{"evidence": case["student_answer"],
                   "description": "Học sinh chưa loại lựa chọn vi phạm điều kiện của đề.",
                   "rubric_ids": ["R1", "R2"], "decision": "METHOD_OR_CONDITION_ERROR",
                   "skill_errors": [{"skill_id": "A009", "reason": "Chưa loại lựa chọn vi phạm điều kiện không phải vợ chồng."}]}],
        "final_answer_quote": "64",
    }
    rejected = copy.deepcopy(accepted)
    if defect == "true_arithmetic":
        rejected["steps"][0].update(decision="ARITHMETIC_ERROR", skill_errors=[
            {"skill_id": "A008", "reason": "Nhầm lỗi thiết lập đếm thành lỗi số học."}])
        kind = "arithmetic_contradiction"
    else:
        rejected["steps"][0]["evidence"] = case["rubric"][0]["description"]
        kind = "source_evidence"
    before, diag = engine.validate_case(case, rejected)
    assert before["overall_result"] == "UNCERTAIN" and before["errors"] == []
    assert diag["review_kind"] == kind
    calls = []

    def transport(path, data, timeout):
        calls.append(data)
        assert data["prompt"].count(engine.COUNTING_SETUP_GUIDANCE) == 1
        # Rubric remains a separate evaluation standard. No fabricated student
        # quotation, primary-skill choice or expected verdict is added to DATA.
        assert json.loads(data["prompt"].split("\nDATA:\n")[-1]) == engine.question_data(case)
        return envelope(rejected if len(calls) == 1 else accepted)

    row = engine.grade_question(case, MODEL, client=QwenClient(GradingConfig(), transport=transport))
    assert len(calls) == 2 and row["repair_calls"] == 1
    assert row["calls"][0]["validation"]["review_kind"] == kind
    assert row["grading_result"]["overall_result"] == "INCORRECT"
    assert row["grading_result"]["errors"][0] == {
        "step": 1, "error_type": "METHOD_OR_CONDITION_ERROR", "skill_ids": ["A009"],
        "reason": "Sai phương pháp hoặc điều kiện áp dụng.",
    }


def test_unresolved_rubric_quote_still_stops_after_one_repair_without_skill_error():
    case = copy.deepcopy(REPLAYS[0]["case"])
    proposal = {"steps": [{"evidence": case["rubric"][0]["description"],
        "description": "Model trích nhầm rubric.", "rubric_ids": ["R1"],
        "decision": "INCOMPLETE_SOLUTION", "skill_errors": []}], "final_answer_quote": ""}
    calls = []

    def transport(path, data, timeout):
        calls.append(data)
        return envelope(proposal)

    row = engine.grade_question(case, MODEL, client=QwenClient(GradingConfig(), transport=transport))
    assert len(calls) == 2
    assert row["validation"]["review_kind"] == "source_evidence"
    assert row["grading_result"]["overall_result"] == "UNCERTAIN"
    assert row["grading_result"]["errors"] == []


def test_false_arithmetic_and_omitted_prefix_repair_keep_arithmetic_attribution():
    case = copy.deepcopy(next(r["case"] for r in REPLAYS if r["name"] == "P10"))
    accepted = {"steps": [{"evidence": case["student_answer"],
        "description": "Học sinh tính giá trị biểu thức chưa đúng.", "rubric_ids": ["R1", "R2"],
        "decision": "ARITHMETIC_ERROR", "skill_errors": [
            {"skill_id": "A008", "reason": "Giá trị phép tính viết trong bài không đúng."}]}],
        "final_answer_quote": "16 nhóm"}
    omitted = copy.deepcopy(accepted)
    omitted["steps"][0]["evidence"] = case["student_answer"][case["student_answer"].index("em lấy"):]
    calls = []

    def transport(path, data, timeout):
        calls.append(data)
        return envelope(omitted if len(calls) == 1 else accepted)

    row = engine.grade_question(case, MODEL, client=QwenClient(GradingConfig(), transport=transport))
    assert len(calls) == 2
    assert row["calls"][0]["validation"]["review_kind"] == "source_coverage"
    assert row["grading_result"]["overall_result"] == "INCORRECT"
    assert {k: row["grading_result"]["errors"][0][k] for k in ("step", "error_type", "skill_ids")} == {
        "step": 1, "error_type": "ARITHMETIC_ERROR", "skill_ids": ["A008"]}
