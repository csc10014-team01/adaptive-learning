"""Regeneration changes source IDs only within the existing blueprint rules."""

import json
from threading import BoundedSemaphore

import pytest

from src.exam_generator.adaptation.source_selector import SourceSelector
from src.exam_generator.ai.contracts import GenerationCandidate
from src.exam_generator.api.data_adapter import ApiFailure
from src.exam_generator.api.schemas import LEVELS
from src.exam_generator.orchestration.exam_service import ExamService
from tests.generator.unit.test_hybrid_sources import allocation, template
from tests.generator.unit.test_planner import make_data, profile, question, request


def select(bank=(), templates=(), previous=(), cells=None):
    selected, _ = SourceSelector().select(
        list(bank), list(templates), allocation(cells or {"A001": (1, 0, 0, 0)}),
        False, set(), [], previous_sources=previous,
    )
    return selected


def test_replaceable_template_changes_id_even_with_many_parameter_variants():
    old, fresh = template("A_OLD"), template("B_NEW")
    assert select(templates=[old, fresh])[0].source_id == "A_OLD"
    chosen = select(templates=[old, fresh], previous={("template", "A_OLD")})
    assert chosen[0].source_id == "B_NEW"
    assert chosen[0].primary_skill_id == "A001" and chosen[0].cognitive_level == LEVELS[0]


@pytest.mark.parametrize("with_template", [False, True])
def test_bank_preference_applies_to_bank_only_and_hybrid_selection(with_template):
    old, fresh = question(index=0), question(index=1)
    # An unrelated Template keeps the hybrid selector active without offering
    # a replacement for this A001 cell.
    templates = [template("UNRELATED", skills=("A002",), level=2)] if with_template else []
    chosen = select(bank=[old, fresh], templates=templates,
                    previous={("question", old.question_id)},
                    cells={"A001": (1, 0, 0, 0), "A002": (0, int(with_template), 0, 0)})
    assert chosen[0].source_id == fresh.question_id
    if with_template:
        assert chosen[1].source_id == "UNRELATED"


@pytest.mark.parametrize("kind", ["question", "template"])
def test_only_eligible_source_may_be_reused(kind):
    old = question() if kind == "question" else template("ONLY_TEMPLATE")
    sid = old.question_id if kind == "question" else old.template_id
    chosen = select(bank=[old] if kind == "question" else [],
                    templates=[old] if kind == "template" else [], previous={(kind, sid)})
    assert len(chosen) == 1 and chosen[0].source_id == sid


@pytest.mark.parametrize("changes", [{"level": LEVELS[1]}, {"skill": "A002"}])
def test_new_source_does_not_override_exact_skill_or_difficulty(changes):
    old = question()
    fresh = question(index=1, **changes)
    chosen = select(bank=[old, fresh], previous={("question", old.question_id)},
                    cells={"A001": (1, 0, 0, 0), "A002": (0, 0, 0, 0)})
    assert chosen[0].source_id == old.question_id


def test_new_bank_can_replace_previous_template_in_the_same_cell():
    old = template("OLD_TEMPLATE")
    fresh = question()
    chosen = select(bank=[fresh], templates=[old], previous={("template", old.template_id)})
    assert chosen[0].source_kind == "question" and chosen[0].source_id == fresh.question_id


def test_preference_never_reduces_count_when_reuse_is_needed():
    bank = [question(index=i) for i in range(2)]
    chosen = select(bank=bank, previous={("question", bank[0].question_id)},
                    cells={"A001": (2, 0, 0, 0)})
    assert {q.source_id for q in chosen} == {q.question_id for q in bank}


@pytest.mark.parametrize("failure", ["validation", "provider"])
def test_failed_alternative_allows_reuse_of_previous_template(failure):
    data = make_data(bank=[])
    data._templates = [template("A_OLD", level=2), template("B_NEW", level=2)]
    calls = []

    class Client:
        model = "test-model"
        exam_timeout = 10
        attempts = 1
        capacity = BoundedSemaphore(1)

        def generate_one(self, expression, **kwargs):
            tid = expression.template_context.definition.template_id
            calls.append(tid)
            text = expression.source_text
            if tid == "B_NEW":
                if failure == "provider":
                    raise ApiFailure(503, "QWEN_UNAVAILABLE", "Synthetic provider failure")
                text += " Có thêm 999 đối tượng."
            return GenerationCandidate(model=self.model, raw_response=json.dumps({"question": text}))

    exam = ExamService(data, Client(), instance_seed=0).generate(
        request(1), profile(), previous_sources={("template", "A_OLD")},
    )
    assert calls == ["B_NEW", "A_OLD"]
    assert exam.questions[0].source_ref.id == "A_OLD"
    assert exam.questions[0].target_skill_id == "A001"
    assert exam.questions[0].cognitive_level == LEVELS[1]
    assert any("B_NEW wording failed" in w for w in exam.planner_summary.warnings)
