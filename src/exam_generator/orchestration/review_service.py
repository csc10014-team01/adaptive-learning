"""Teacher decisions are explicit; model output cannot approve an exam."""

from datetime import UTC, datetime

from pydantic import ValidationError

from src.exam_generator.api.data_adapter import ApiFailure
from src.exam_generator.api.schemas import ApproveExamRequest, ExamResponse
from src.exam_generator.validation.exam_quality import ExamQualityEvaluator


def check_revision(exam: ExamResponse, expected_revision: int) -> None:
    if exam.revision != expected_revision:
        raise ApiFailure(
            409, "EXAM_REVISION_CONFLICT", "Reload the latest draft before changing it"
        )


def require_template_regeneration(exam, question_id):
    question = next((q for q in exam.questions if q.question_id == question_id), None)
    if question is None:
        raise ApiFailure(404, "QUESTION_NOT_FOUND", "Question is not in this exam")
    if question.source_ref.kind == "question":
        raise ApiFailure(
            409,
            "QUESTION_REGENERATION_FORBIDDEN",
            "Question Bank items are immutable; only Template instances can be regenerated",
        )
    if question.template_instance is None:
        raise ApiFailure(
            409,
            "TEMPLATE_INSTANCE_REQUIRED",
            "This older draft lacks verified template instance provenance",
        )
    return question


def require_question_regeneration(exam, question_id):
    if exam.generation_mode != "adaptive":
        return require_template_regeneration(exam, question_id)
    question = next((q for q in exam.questions if q.question_id == question_id), None)
    if question is None:
        raise ApiFailure(404, "QUESTION_NOT_FOUND", "Question is not in this exam")
    if question.target_skill_id is None:
        raise ApiFailure(409, "REPLACEMENT_CONTEXT_NOT_READY", "Câu cũ chưa có kỹ năng chính tường minh; không thể thay câu an toàn.")
    return question


def replacement_summary(exam, question, source_ref):
    """Keep quotas unchanged and update a substituted slot's source diagnostic."""
    summary = exam.planner_summary.model_copy(deep=True) if exam.planner_summary else None
    if summary and summary.selection_diagnostics:
        for substitution in summary.selection_diagnostics.substitutions:
            if substitution.slot == question.order_index:
                old_id = substitution.source_id
                summary.warnings = [
                    w.replace(f"({old_id}):", f"({source_ref.id}):")
                    if w.startswith("Substituted ") else w for w in summary.warnings
                ]
                substitution.source_kind = source_ref.kind
                substitution.source_id = source_ref.id
    return summary


def validate_replacement(original, updated, question_id, data):
    target = require_question_regeneration(original, question_id)
    allowed = {"questions", "status", "revision", "teacher_review", "provenance", "quality_report", "planner_summary"}
    if (
        updated.status != "pending_teacher_review" or updated.teacher_review is not None
        or updated.revision != original.revision + 1
        or len(updated.questions) != len(original.questions)
        or any(getattr(updated, f) != getattr(original, f) for f in type(original).model_fields if f not in allowed)
    ):
        raise ApiFailure(500, "INVALID_EXAM_OUTPUT", "Replacement changed the exam contract")
    for old, new in zip(original.questions, updated.questions):
        if old.question_id != question_id:
            if old != new:
                raise ApiFailure(500, "INVALID_EXAM_OUTPUT", "Replacement changed another slot")
            continue
        if new.question_id == old.question_id or new.source_ref.id == old.source_ref.id:
            raise ApiFailure(500, "INVALID_EXAM_OUTPUT", "Replacement requires a different source and question ID")
        expected = old.model_dump(mode="python")
        for field in (
            "question_id", "source_ref", "source_digest", "skill_ids", "content_latex",
            "generate_type", "expression_context_id", "template_instance", "template_presentation",
            "answer", "step_solutions", "rubric", "validation",
        ):
            expected[field] = new.model_dump(mode="python")[field]
        expected["grading_context"] = None
        if expected != new.model_dump(mode="python"):
            raise ApiFailure(500, "INVALID_EXAM_OUTPUT", "Replacement changed target, difficulty, order or score")
        if updated.planner_summary != replacement_summary(original, target, new.source_ref):
            raise ApiFailure(500, "INVALID_EXAM_OUTPUT", "Replacement changed the planner allocation")
    if data is None:
        raise ApiFailure(500, "INVALID_EXAM_OUTPUT", "Replacement requires trusted source validation")
    data.validate_exam_references(updated)


def approve_exam(
    exam: ExamResponse, request: ApproveExamRequest, *, evaluator=None
) -> ExamResponse:
    check_revision(exam, request.expected_revision)
    if exam.status != "pending_teacher_review":
        raise ApiFailure(409, "EXAM_ALREADY_APPROVED", "Exam has already been approved")
    try:
        exam = ExamResponse.model_validate(exam.model_dump(mode="python"))
    except (ValueError, ValidationError) as exc:
        raise ApiFailure(
            409, "EXAM_NOT_READY", "A complete valid draft is required for approval"
        ) from exc
    if any(
        q.validation.blocking_errors
        or (
            exam.provenance.generator != "fake"
            and q.validation.auto_status == "not_evaluated"
        )
        for q in exam.questions
    ):
        raise ApiFailure(
            409,
            "EXAM_NOT_READY",
            "Required automated validation is incomplete or has blocking errors",
        )
    expected = {q.question_id for q in exam.questions}
    accepted = set(request.accepted_question_ids)
    if len(accepted) != len(request.accepted_question_ids) or not accepted.issubset(
        expected
    ):
        raise ApiFailure(
            422,
            "INVALID_QUESTION_REVIEW",
            "Individual review IDs must be distinct questions in this draft",
        )
    (evaluator or ExamQualityEvaluator()).require_approval_ready(exam)
    value = exam.model_dump(mode="python")
    value.update(
        status="approved",
        revision=exam.revision + 1,
        teacher_review={
            "approved_at": datetime.now(UTC),
            "notes": request.notes,
        },
    )
    for question in value["questions"]:
        if question["question_id"] in accepted:
            question["validation"]["teacher_approved"] = True
    value["quality_report"]["revision"] = value["revision"]
    return ExamResponse.model_validate(value)


def validate_regeneration(
    original: ExamResponse, updated: ExamResponse, question_id: str, *, data=None
) -> None:
    """Adaptive replacement or legacy non-adaptive Template regeneration."""
    if original.generation_mode == "adaptive":
        validate_replacement(original, updated, question_id, data)
        return
    old_target = require_template_regeneration(original, question_id)
    allowed = {"questions", "status", "revision", "teacher_review", "provenance", "quality_report"}
    if (
        updated.status != "pending_teacher_review"
        or updated.revision != original.revision + 1
        or any(
            getattr(updated, f) != getattr(original, f)
            for f in ExamResponse.model_fields
            if f not in allowed
        )
    ):
        raise ApiFailure(
            500, "INVALID_EXAM_OUTPUT", "Regeneration changed the exam contract"
        )
    if question_id not in {q.question_id for q in original.questions}:
        raise ApiFailure(404, "QUESTION_NOT_FOUND", "Question is not in this exam")
    if len(original.questions) != len(updated.questions):
        raise ApiFailure(
            500, "INVALID_EXAM_OUTPUT", "Regeneration changed question count"
        )
    for old, new in zip(original.questions, updated.questions):
        expected = old.model_dump(mode="python")
        expected["validation"]["teacher_approved"] = False
        if old.question_id == question_id:
            if new.question_id == old.question_id:
                raise ApiFailure(
                    500,
                    "INVALID_EXAM_OUTPUT",
                    "Regeneration requires a new question revision ID",
                )
            expected.update(
                question_id=new.question_id,
                content_latex=new.content_latex,
                validation=new.validation.model_dump(mode="python"),
                template_instance=new.template_instance.model_dump(mode="python")
                if new.template_instance
                else None,
                answer=new.answer.model_dump(mode="python"),
                step_solutions=[
                    s.model_dump(mode="python") for s in new.step_solutions
                ],
                rubric=[r.model_dump(mode="python") for r in new.rubric],
                grading_context=None,
            )
            presentation_changed = (
                new.generate_type != old.generate_type
                or new.template_presentation != old.template_presentation
            )
            if presentation_changed:
                if data is None:
                    raise ApiFailure(
                        500,
                        "INVALID_EXAM_OUTPUT",
                        "Presentation changes require trusted source validation",
                    )
                try:
                    data.validate_exam_references(updated)
                except ValueError as exc:
                    raise ApiFailure(
                        500,
                        "INVALID_EXAM_OUTPUT",
                        "Invalid Template presentation provenance or mathematics",
                    ) from exc
                expected.update(
                    generate_type=new.generate_type,
                    template_presentation=new.template_presentation.model_dump(
                        mode="python"
                    )
                    if new.template_presentation
                    else None,
                )
            old_pid = (
                old.template_presentation.presentation_id
                if old.template_presentation
                else "sql_direct"
            )
            new_pid = (
                new.template_presentation.presentation_id
                if new.template_presentation
                else "sql_direct"
            )
            different_presentation = (
                new.generate_type != old.generate_type or new_pid != old_pid
            )
            if new.template_instance is None or (
                new.template_instance.signature
                == old_target.template_instance.signature
                and not different_presentation
            ):
                raise ApiFailure(
                    500,
                    "INVALID_EXAM_OUTPUT",
                    "Regeneration requires a new mathematical instance or compatible presentation",
                )
        if expected != new.model_dump(mode="python"):
            raise ApiFailure(
                500,
                "INVALID_EXAM_OUTPUT",
                "Regeneration changed source metadata or scoring",
            )
