"""The smoke harness must not time out while configured model calls are valid."""

from src.grading.config import GradingConfig
from tools.run_grading_smoke import processing_budget


def test_smoke_deadline_covers_both_stages_and_repairs():
    config = GradingConfig()
    assert processing_budget(2, config) == 990
    assert processing_budget(2, config.model_copy(update={"rubric_enabled": False})) == 510
