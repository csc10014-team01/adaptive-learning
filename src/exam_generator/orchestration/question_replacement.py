"""Atomic single-slot replacement using the existing selector and generation pipeline."""

import secrets
import time

from src.exam_generator.adaptation.contracts import AllocationPlan
from src.exam_generator.adaptation.planner import PlannedQuestion
from src.exam_generator.adaptation.source_selector import SourceSelector
from src.exam_generator.ai.contracts import ValidatedQuestion, ValidationResult
from src.exam_generator.ai.expression_planner import ExpressionPlanner
from src.exam_generator.api.data_adapter import ApiFailure
from src.exam_generator.api.schemas import ExamResponse, LEVELS
from src.exam_generator.orchestration.review_service import (
    replacement_summary,
    require_question_regeneration,
    validate_replacement,
)


def replace_question(service, exam, question_id):
    target = require_question_regeneration(exam, question_id)
    try:
        service.data.validate_exam_references(exam)
    except ValueError as exc:
        raise ApiFailure(409, "SOURCE_CHANGED", "Stored source proof changed; reload the source data.") from exc
    if service.fake and exam.provenance.generator != "fake":
        raise ApiFailure(409, "REGENERATION_UNSUPPORTED", "Open this draft with the Qwen backend to replace its question.")

    skill, level = target.target_skill_id, target.cognitive_level
    # The approved/generated slot fixes the constraints. Do not reallocate
    # the exam using today's profile or relax skill/level to fill this slot.
    counts = {lv: int(lv == level) for lv in LEVELS}
    allocation = AllocationPlan(
        strategy="replacement", focus=[], groups={"replacement": [skill]},
        group_counts={"replacement": 1}, skill_counts={skill: 1},
        weights={skill: (25, 35, 30, 10)}, skill_levels={skill: counts}, levels=counts,
    )
    siblings = [q for q in exam.questions if q.question_id != question_id]
    excluded_bank = {q.source_ref.id for q in siblings if q.source_ref.kind == "question"}
    excluded_bank.add(target.source_ref.id)
    excluded_templates = {target.source_ref.id}
    excluded_instances = {q.template_instance.signature for q in exam.questions if q.template_instance}
    bank = {
        q.question_id: q for q in service.data.questions
        if q.grade_level == exam.grade_level and q.topic_id == exam.topic_id
        and q.primary_skill_id == skill and q.cognitive_level == level
    }
    templates = [
        t for t in service.data.templates if t.grade_level == exam.grade_level
        and t.topic_id == exam.topic_id and skill in t.skill_ids and t.cognitive_level == level
    ]
    deadline = time.monotonic() + (service.client.exam_timeout if service.client else 180)
    seed = service.instance_seed if service.instance_seed is not None else secrets.randbits(64)
    failures = []
    for _ in range(len(bank) + len(templates) + 1):
        if time.monotonic() >= deadline:
            break
        try:
            selected, _ = SourceSelector().select(
                [q for qid, q in bank.items() if qid not in excluded_bank],
                templates, allocation, True, set(), [], seed=seed,
                excluded_templates=excluded_templates, excluded_instances=excluded_instances,
            )
        except ApiFailure as exc:
            if exc.code == "INSUFFICIENT_QUESTION_BANK":
                break
            raise
        chosen = selected[0]
        # Each source ID gets one bounded generation/validation budget. A failed
        # Template cannot be retried indefinitely by merely changing parameters.
        if chosen.source_kind == "question":
            excluded_bank.add(chosen.source_id)
            source = bank[chosen.source_id]
        else:
            excluded_templates.add(chosen.source_id)
            source = chosen.instance
        try:
            if chosen.source_kind == "question":
                expression = ExpressionPlanner().plan_expression(source)
                candidate = ValidatedQuestion(
                    expression=expression, content=source.content,
                    validation=ValidationResult(status="needs_review", question=source.content,
                        reasons=["Immutable Question Bank replacement; Qwen was not invoked."]),
                )
            else:
                candidate = service._word_template(source, deadline)
            if time.monotonic() >= deadline:
                break
            item = PlannedQuestion(
                source_id=chosen.source_id, source_kind=chosen.source_kind,
                template_instance=source.record if chosen.source_kind == "template" else None,
                target_skill_id=skill, skill_ids=chosen.skill_ids, cognitive_level=level,
                group="replacement", targeted=False,
                reasons=[f"Replaced source {target.source_ref.id} with {chosen.source_id}.", *failures],
            )
            assembled = list(siblings)
            service.assembler.append_question(
                assembled, item, candidate, source, round(target.max_score * 4),
                index=target.order_index, backend="fake" if service.fake else "qwen",
            )
            replacement = assembled[-1]
            value = exam.model_dump(mode="python")
            value["questions"][target.order_index - 1] = replacement.model_dump(mode="python")
            summary = replacement_summary(exam, target, replacement.source_ref)
            value.update(status="pending_teacher_review", teacher_review=None,
                         revision=exam.revision + 1, quality_report=None,
                         planner_summary=summary.model_dump(mode="python") if summary else None)
            has_template = any(q["source_ref"]["kind"] == "template" for q in value["questions"])
            value["provenance"] = {
                "generator": "fake" if service.fake else "qwen" if has_template else "question_bank",
                "model": None if service.fake or not has_template else service.client.model,
            }
            updated = ExamResponse.model_validate(value)
            validate_replacement(exam, updated, question_id, service.data)
            return updated
        except ApiFailure as exc:
            if exc.code in {"SOURCE_CHANGED", "DATA_SOURCE_ERROR", "PRESENTATION_CONFIG_ERROR"}:
                raise
            failures.append(f"Replacement source {chosen.source_id} rejected ({exc.code}).")
        except (ValueError, TypeError, KeyError) as exc:
            failures.append(f"Replacement source {chosen.source_id} rejected ({type(exc).__name__}).")
    raise ApiFailure(
        409, "NO_ELIGIBLE_REPLACEMENT",
        f"Không có nguồn khác hợp lệ cho kỹ năng {skill}, mức {level} trong thời gian cho phép. "
        "Đề hiện tại được giữ nguyên.",
    )
