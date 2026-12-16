import copy

import pytest

from src.grading.config import ROOT, GradingConfig
from src.grading.descriptions import (
    FALLBACK_DESCRIPTION,
    FALLBACK_RATIONALE,
    clearly_english,
    rewrite_display_descriptions,
)


class MockQwen:
    def __init__(self, responses=()):
        self.responses = list(responses)
        self.calls = []

    def call_model(self, payload, timeout, phase):
        self.calls.append((payload, timeout, phase))
        return self.responses.pop(0)


def config():
    return GradingConfig(db_path=ROOT / ".pytest_tmp_mira" / "grading.db")


def test_vietnamese_description_does_not_call_qwen():
    client = MockQwen()
    steps = [{"step": 1, "description": "Học sinh tính số cách chọn."}]

    rewrite_display_descriptions(steps, client, config())

    assert not clearly_english(steps[0]["description"])
    assert client.calls == []


def test_vietnamese_rationale_does_not_call_qwen():
    client = MockQwen()
    assessment = {"rationale": "Bài làm nêu đúng yêu cầu và công thức."}

    rewrite_display_descriptions([], client, config(), assessment)

    assert assessment["rationale"] == "Bài làm nêu đúng yêu cầu và công thức."
    assert client.calls == []


def test_english_descriptions_are_rewritten_once_without_changing_grade_data():
    client = MockQwen(
        [
            {
                "proposal": {
                    "steps": [
                        {"step": 2, "description": "Học sinh nhân hai số lượng."},
                        {"step": 1, "description": "Học sinh chọn 8 cách cho mỗi nhóm."},
                    ]
                }
            }
        ]
    )
    steps = [
        {"step": 1, "description": "Student claims 8 choices for male and 8 for female."},
        {"step": 2, "description": "Then multiplies them to get 64."},
    ]
    grade = {
        "overall_result": "INCORRECT",
        "errors": [{"step": 2, "skill_ids": ["A009"], "reason": "evidence stays unchanged"}],
        "rubric_assessment": {"status": "ASSESSED", "observed_level": 1},
    }
    grade_before = copy.deepcopy(grade)

    rewrite_display_descriptions(steps, client, config())

    assert len(client.calls) == 1
    payload, timeout, phase = client.calls[0]
    assert timeout == config().timeout_seconds
    assert phase == "description_rewrite"
    assert '"step": 1' in payload["prompt"] and '"step": 2' in payload["prompt"]
    assert steps == [
        {"step": 1, "description": "Học sinh chọn 8 cách cho mỗi nhóm."},
        {"step": 2, "description": "Học sinh nhân hai số lượng."},
    ]
    assert grade == grade_before


@pytest.mark.parametrize(
    "response",
    [
        {"proposal": {"unexpected": []}},
        {"proposal": {"steps": [{"step": 1, "description": "The student multiplies the choices."}]}},
        {"technical_error": "TimeoutError: timed out", "timeout": True},
        {"proposal": {"steps": []}},
    ],
)
def test_invalid_english_rewrite_uses_fallback_and_finishes(response):
    client = MockQwen([response])
    steps = [{"step": 1, "description": "Student multiplies the choices."}]

    rewrite_display_descriptions(steps, client, config())

    assert len(client.calls) == 1
    assert FALLBACK_DESCRIPTION == (
        "Ch\u01b0a c\u00f3 m\u00f4 t\u1ea3 ti\u1ebfng Vi\u1ec7t cho b\u01b0\u1edbc n\u00e0y."
    )
    assert steps[0]["description"] == FALLBACK_DESCRIPTION


def test_formula_and_unaccented_vietnamese_do_not_trigger_rewrite():
    client = MockQwen()
    steps = [
        {"step": 1, "description": "8 × 8 = 64"},
        {"step": 2, "description": "Hoc sinh tinh so cach chon."},
    ]

    rewrite_display_descriptions(steps, client, config())

    assert client.calls == []


def test_english_rationale_and_step_share_one_rewrite_and_preserve_assessment():
    client = MockQwen([{
        "proposal": {
            "steps": [{"step": 1, "description": "Học sinh tính số cách chọn."}],
            "rationale": "Bài làm xác định đúng yêu cầu và áp dụng công thức phù hợp.",
        }
    }])
    steps = [{"step": 1, "description": "Student multiplies the choices."}]
    assessment = {
        "status": "ASSESSED", "observed_level": 4,
        "rationale": "Student answer correctly identifies the problem and applies the formula.",
        "evidence": ["8 × 8 = 64"], "rubric_version": "v1",
    }
    before = copy.deepcopy(assessment)

    rewrite_display_descriptions(steps, client, config(), assessment)

    assert len(client.calls) == 1
    payload, timeout, phase = client.calls[0]
    assert timeout == config().timeout_seconds
    assert phase == "description_rewrite"
    assert '"rationale": "Student answer correctly' in payload["prompt"]
    assert steps[0]["description"] == "Học sinh tính số cách chọn."
    assert assessment["rationale"] == "Bài làm xác định đúng yêu cầu và áp dụng công thức phù hợp."
    assert {key: value for key, value in assessment.items() if key != "rationale"} == {
        key: value for key, value in before.items() if key != "rationale"
    }


@pytest.mark.parametrize(
    "response",
    [
        {"proposal": {"steps": []}},
        {"proposal": {"steps": [], "rationale": "The student correctly applies the formula."}},
        {"technical_error": "TimeoutError: timed out", "timeout": True},
    ],
)
def test_failed_rationale_rewrite_uses_fallback_without_changing_level_or_evidence(response):
    client = MockQwen([response])
    assessment = {
        "status": "ASSESSED", "observed_level": 2,
        "rationale": "Student recognized each match between two teams.",
        "evidence": ["Each match has two teams."], "rubric_version": "v1",
    }
    before = copy.deepcopy(assessment)

    rewrite_display_descriptions([], client, config(), assessment)

    assert len(client.calls) == 1
    assert assessment["rationale"] == FALLBACK_RATIONALE
    assert assessment["observed_level"] == before["observed_level"]
    assert assessment["status"] == before["status"]
    assert assessment["evidence"] == before["evidence"]
