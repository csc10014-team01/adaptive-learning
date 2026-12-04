"""Counting diagnosis repairs preserve source, arithmetic and stopping safeguards."""

import copy
import json

import pytest

from src.grading import engine
from src.grading.config import GradingConfig
from src.grading.qwen_client import QwenClient
from tests.grading.test_engine import MODEL, REPLAYS, envelope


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
