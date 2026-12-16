"""One bounded local worker. No generic inference retry or canonical DB writer."""

import logging
from threading import Event, RLock, Thread

from src.api.data_adapter import ApiFailure
from src.grading.adapter import normalize_request
from src.grading.descriptions import rewrite_display_descriptions
from src.grading.engine import (
    INCOMPLETE_REASON,
    exam_payload,
    grade_question,
    review_result,
)
from src.grading.schemas import CompactExam, GradingContext
from src.grading.rubric import RUBRIC_VERSION
from src.grading.rubric_assessment import assess_level
from src.grading.store import GradingStore, ProcessLease, encode, fingerprint

logger = logging.getLogger(__name__)


def blank_row(case):
    result = review_result()
    result.update(
        grading_status="AI_GRADED",
        requires_teacher=False,
        overall_result="INCORRECT",
        errors=[
            {
                "step": 0,
                "error_type": "INCOMPLETE_SOLUTION",
                "skill_ids": [case["target_skill_id"]],
                "reason": INCOMPLETE_REASON,
            }
        ],
    )
    return {
        **case,
        "proposal": None,
        "grading_result": result,
        "validation": {},
        "wall_seconds": 0,
        "calls": [],
    }


def compact(context, rows):
    output = exam_payload(rows, 1, len(context.questions))
    for submission, row in zip(output["submissions"], rows):
        if "rubric_assessment" in row:
            submission["rubric_assessment"] = row["rubric_assessment"]
    # Synthetic benchmark identity/repeat/complete are not business inputs.
    return CompactExam(
        test_id=context.test_id,
        student_id=context.student_id,
        submissions=output["submissions"],
        feedback=output["feedback"],
    ).model_dump(mode="json")


def question_issue(row):
    if row.get("context_issue"):
        return row["context_issue"]
    if row.get("reference_status") == "unsupported":
        return "unsupported_reference"
    if row.get("timed_out"):
        return "provider_timeout"
    kind = row.get("validation", {}).get("review_kind")
    if kind == "provider":
        return "provider_failure"
    if row["grading_result"]["overall_result"] != "UNCERTAIN":
        return None
    return "invalid_model_output" if kind == "schema" else "unresolved_judgment"


class GradingService:
    def __init__(self, config, client, snapshots, registry=None):
        self.config, self.client, self.snapshots = config, client, snapshots
        self.store = GradingStore(config.db_path)
        self.lease = ProcessLease(config.db_path)
        self.lock = RLock()
        self.wake, self.stopping = Event(), Event()
        self.thread = None
        self.registry = registry

    def start(self):
        with self.lock:
            if self.thread is not None:
                if self.stopping.is_set():
                    raise ApiFailure(
                        503,
                        "GRADING_SHUTTING_DOWN",
                        "Worker đang dừng; khởi động lại backend để gửi job mới.",
                    )
                if not self.thread.is_alive():
                    raise ApiFailure(
                        503,
                        "GRADING_WORKER_UNAVAILABLE",
                        "Worker đã dừng do lỗi nội bộ; khởi động lại backend và kiểm tra runtime storage.",
                    )
                return
            self.lease.acquire()
            try:
                self.store.initialize()
                self.store.finish_unfinished()
                for job_id in self.store.pending_assessments():
                    self.finalize(job_id)
                self.thread = Thread(target=self._run, name="mira-grading", daemon=True)
                self.thread.start()
            except Exception:
                self.lease.close()
                raise

    def submit(self, payload):
        self.start()
        # Return an identical durable request even if its source is no longer current.
        existing = self.store.existing(payload.idempotency_key, fingerprint(payload))
        if existing:
            return existing
        context = normalize_request(payload, self.snapshots)
        if (context.mode == "approved_snapshot" and self.config.rubric_enabled
            and self.registry is not None and self.registry.rubric_version == RUBRIC_VERSION):
            sources = {q["question_id"]: q["source_ref"] for q in context.approved_snapshot["questions"]}
            for question in context.questions:
                if question.reference_status == "unsupported" or question.context_issue:
                    continue
                item = self.registry.item_for(sources[question.question_id], question.target_skill_id)
                if not item or item.skill_id != question.target_skill_id:
                    raise ApiFailure(409, "PCM_CONTEXT_NOT_READY",
                                     "Thiếu tham số PCM đúng kỹ năng chính cho câu " + question.question_id)
            context.assessment_parameters = self.registry.model_dump(mode="json")
        with self.lock:
            if self.stopping.is_set():
                raise ApiFailure(503, "GRADING_SHUTTING_DOWN", "Worker đang dừng.")
            envelope = self.store.admit(payload, context, self.config)
            self.wake.set()
            return envelope

    def get(self, job_id):
        self.start()
        return self.store.get(job_id)

    def list_jobs(self, exam_id=None, limit=20):
        self.start()
        return {"items": self.store.list_jobs(exam_id, limit)}

    def finalize(self, job_id):
        try:
            return self.store.finalize_assessment(job_id)
        except ApiFailure as exc:
            self.store.assessment_failed(job_id, exc.code)
        except Exception:
            logger.error("Assessment update failed for job %s", job_id)
            self.store.assessment_failed(job_id, "PCM_UPDATE_FAILED")
        return self.store.get(job_id)["metadata"]["assessment"]

    def stop(self):
        with self.lock:
            if self.thread is None:
                return
            self.stopping.set()
            self.wake.set()
            self.store.finish_unfinished()
        # In-flight HTTP is bounded by the configured timeout. Do not resume jobs.
        # The thread retains the process lease until its outstanding call returns.
        self.thread.join(timeout=0.2)

    def _run(self):
        try:
            while not self.stopping.is_set():
                claimed = self.store.claim()
                if claimed is None:
                    self.wake.wait(0.5)
                    self.wake.clear()
                    continue
                job_id, snapshot = claimed
                try:
                    self._process(job_id, GradingContext.model_validate(snapshot))
                except (
                    Exception
                ):  # Unexpected implementation/storage failure, not a student error.
                    logger.error("Grading job %s failed internally", job_id)
                    self.store.finish_unfinished(
                        "FAILED", "GRADING_PROCESSING_FAILED", job_id
                    )
        except Exception:
            logger.error("Grading worker stopped after an internal storage failure")
            self.store.finish_unfinished("FAILED", "GRADING_WORKER_FAILED")
        finally:
            self.lease.close()

    def _process(self, job_id, context):
        rows = []
        answers = {a.question_id: a.student_answer for a in context.answers}
        for position, question in enumerate(context.questions, 1):
            if self.stopping.is_set():
                return
            case = question.model_dump(exclude={"reference_solution"})
            case["student_answer"] = answers[question.question_id]
            if question.reference_status == "unsupported" or question.context_issue:
                # Keep unsupported multi-part/symbolic reference text intact.
                # It is a system capability limit, not a student mistake.
                row = {**case, "grading_result": review_result(), "proposal": None,
                       "validation": {}, "wall_seconds": 0, "calls": []}
            else:
                row = blank_row(case) if not case["student_answer"].strip() else grade_question(
                    case,
                    self.config.model,
                    budget=self.config.num_predict,
                    context=self.config.num_ctx,
                    timeout=self.config.timeout_seconds,
                    max_repairs=self.config.max_repairs,
                    client=self.client,
                )
            result = row["grading_result"]
            if (
                result["grading_status"] == "AI_GRADED"
                and result["overall_result"] == "INCORRECT"
            ):
                for error in result["errors"]:
                    if error["error_type"] == "INCOMPLETE_SOLUTION":
                        # Attribution follows the accepted verdict, never the
                        # model proposal or a failed evidence/repair check.
                        # Zero marks missing work only in the error record;
                        # retain real assessed steps and their source spans.
                        error["step"] = 0
                        error["skill_ids"] = [question.target_skill_id]
            assessment = assess_level(
                {**question.model_dump(), "student_answer": answers[question.question_id]},
                result["overall_result"], self.config, self.client,
            )
            if self.config.rubric_enabled:
                row["rubric_assessment"] = assessment
            rewrite_display_descriptions(
                row["validation"].get("assessed_steps", []),
                self.client,
                self.config,
                row.get("rubric_assessment"),
            )
            rows.append(row)
            output = compact(context, rows)
            if self.stopping.is_set():
                return
            self.store.processed(
                job_id,
                position,
                output["submissions"][-1],
                {
                    "question_id": question.question_id,
                    "seconds": row["wall_seconds"] + assessment["seconds"],
                    "inference_calls": len(row["calls"]) + assessment["inference_calls"],
                    "repair_calls": row.get("repair_calls", 0) + assessment["repair_calls"],
                    "verdict": row["grading_result"]["overall_result"],
                    "issue": question_issue(row),
                },
                output["feedback"],
            )
            # In-memory evidence lives through the transaction above. Optional
            # debug files are written only after compact results are durable.
            if self.config.debug_enabled:
                try:
                    folder = self.config.debug_dir / job_id
                    folder.mkdir(parents=True, exist_ok=True)
                    (folder / f"{position:02d}.json").write_text(
                        encode(row), encoding="utf-8"
                    )
                except OSError:
                    logger.warning(
                        "Could not save optional grading diagnostics for %s", job_id
                    )
        if not self.stopping.is_set() and self.store.get(job_id)["metadata"]["state"] == "COMPLETED":
            self.finalize(job_id)
