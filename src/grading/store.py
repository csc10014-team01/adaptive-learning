"""Application-owned transactional jobs, preserved inputs and compact results."""

import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.api.data_adapter import ApiFailure
from src.grading.engine import GRADING_REVISION
from src.grading.pcm import assess
from src.grading.assessment_store import AssessmentStore, attempt_identity, initialize_assessment
from src.grading.rubric import RUBRIC_VERSION

INTEGRATION_REVISION = "automatic-rubric-cumulative-pcm-v1"


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def fingerprint(payload):
    body = payload.model_dump(mode="json")
    # Adding an optional input field must not invalidate identical retries of
    # persisted pre-C03a experimental requests. Explicit targets still hash.
    for question in body.get("questions", []):
        if question.get("target_skill_id") is None:
            question.pop("target_skill_id", None)
        if question.get("rubric_version") == RUBRIC_VERSION:
            question.pop("rubric_version", None)
        if question.get("context_source") == "legacy":
            question.pop("context_source", None)
        if question.get("reference_status") == "supported":
            question.pop("reference_status", None)
        if question.get("context_issue") is None:
            question.pop("context_issue", None)
    if body.get("attempt_id") is None:
        body.pop("attempt_id", None)
    return hashlib.sha256(encode(body).encode("utf-8")).hexdigest()


class GradingStore(AssessmentStore):
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connection(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS grading_jobs (
                job_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                request_hash TEXT NOT NULL, request_json TEXT NOT NULL,
                context_json TEXT NOT NULL, state TEXT NOT NULL,
                metadata_json TEXT NOT NULL, result_json TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS pcm_reviews (
                job_id TEXT PRIMARY KEY, student_id TEXT NOT NULL, submitted TEXT NOT NULL,
                review TEXT NOT NULL, parameters TEXT NOT NULL, result TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS grading_questions (
                job_id TEXT NOT NULL, position INTEGER NOT NULL,
                question_id TEXT NOT NULL, compact_json TEXT NOT NULL,
                progress_json TEXT NOT NULL, PRIMARY KEY(job_id, question_id),
                UNIQUE(job_id, position))""")
            initialize_assessment(db)
            db.execute("""CREATE TABLE IF NOT EXISTS demo_submissions (
                submission_id TEXT PRIMARY KEY,
                exam_id TEXT NOT NULL, exam_revision INTEGER NOT NULL,
                student_id TEXT NOT NULL, answers_json TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'PENDING',
                job_id TEXT, error TEXT, created_at TEXT NOT NULL,
                processed_at TEXT)""")

    def next_demo_submission(self):
        """Atomically claim the oldest complete pending inbox row."""
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM demo_submissions WHERE state='PENDING' "
                "ORDER BY created_at, submission_id LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            db.execute(
                "UPDATE demo_submissions SET state='PROCESSING',error=NULL "
                "WHERE submission_id=? AND state='PENDING'", (row['submission_id'],)
            )
            return dict(row)

    def has_pending_demo_submission(self):
        with self.connection() as db:
            return db.execute(
                "SELECT 1 FROM demo_submissions WHERE state='PENDING' LIMIT 1"
            ).fetchone() is not None

    def finish_demo_submission(self, submission_id, *, job_id=None, error=None):
        state = 'FAILED' if error else 'ADMITTED'
        with self.connection() as db:
            db.execute(
                "UPDATE demo_submissions SET state=?,job_id=?,error=?,processed_at=? "
                "WHERE submission_id=? AND state='PROCESSING'",
                (state, job_id, error, now(), submission_id),
            )
    def confirm_pcm(self, job_id, review, registry):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            job = db.execute("SELECT * FROM grading_jobs WHERE job_id=?", (job_id,)).fetchone()
            if job is None:
                raise ApiFailure(404, "GRADING_JOB_NOT_FOUND", "Unknown grading job.")
            context = json.loads(job["context_json"])
            if context.get("assessment_parameters") is not None:
                raise ApiFailure(409, "PCM_AUTOMATIC_ASSESSMENT", "This job uses automatic rubric levels; manual confirmation is disabled.")
            if job["state"] != "COMPLETED" or context["mode"] != "approved_snapshot":
                raise ApiFailure(409, "PCM_JOB_NOT_READY", "A completed approved submission is required.")
            previous = db.execute("SELECT review, result FROM pcm_reviews WHERE job_id=?", (job_id,)).fetchone()
            body = encode(review.model_dump())
            if previous:
                if previous["review"] != body:
                    raise ApiFailure(409, "PCM_REVIEW_CONFLICT", "A different review already exists.")
                return json.loads(previous["result"])
            results = assess(context["approved_snapshot"], review, registry)
            result = dict(job_id=job_id, student_id=context["student_id"], exam_id=context["test_id"],
                          revision=context["exam_revision"], parameter_version=registry.version,
                          prior_version="normal-0-1-grid12-step005-v1", skills=results)
            db.execute("INSERT INTO pcm_reviews VALUES (?,?,?,?,?,?)",
                       (job_id, context["student_id"], json.loads(job["metadata_json"])["created_at"],
                        body, encode(registry.model_dump()), encode(result)))
            return result

    def apply_pcm(self, profile):
        # Read only when the runtime store exists, including after a restart.
        if not self.path.exists() or profile.evidence_count is not None:
            return profile
        with self.connection() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pcm_reviews'").fetchone():
                return profile
            rows = db.execute("SELECT result FROM pcm_reviews WHERE student_id=? ORDER BY submitted, job_id",
                              (profile.student_id,)).fetchall()
            has_automatic = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='skill_assessments'").fetchone()
            accumulated = self.accumulated_skills(db, profile.student_id) if has_automatic else {}
            history = self.runtime_history(db, profile.student_id) if has_automatic else []
        latest = {}
        for row in rows:
            latest.update(json.loads(row["result"])["skills"])
        latest.update(accumulated)
        if not latest and not history:
            return profile
        profile = profile.model_copy(deep=True)
        for skill in profile.skill_mastery:
            if skill.skill_id in latest:
                score = latest[skill.skill_id]
                skill.mastery_score = score["mastery_score"]
                skill.evidence_count = score["evidence_count"]
        profile.assessment_details = {
            skill.skill_id: latest.get(skill.skill_id, {"source": "initial_profile"})
            for skill in profile.skill_mastery
        }
        existing_ids = {item.test_id for item in profile.learning_history}
        profile.learning_history.extend(item for item in history if item.test_id not in existing_ids)
        return profile

    def latest_snapshot_jobs(self, student_id: str) -> dict:
        if not self.path.exists():
            return {}
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='grading_jobs'").fetchone():
                return {}
            rows = db.execute("""
                SELECT json_extract(metadata_json, '$.test_id'),
                       json_extract(metadata_json, '$.exam_revision'),
                       state, request_json, result_json
                FROM grading_jobs WHERE rowid IN (
                    SELECT MAX(rowid) FROM grading_jobs
                    WHERE json_extract(metadata_json, '$.mode') = 'approved_snapshot'
                      AND json_extract(metadata_json, '$.student_id') = ?
                    GROUP BY json_extract(metadata_json, '$.test_id'),
                             json_extract(metadata_json, '$.exam_revision')
                )
            """, (student_id,))
            return {(eid, rev): (state, json.loads(request), json.loads(result))
                    for eid, rev, state, request, result in rows}

    def assignment_completions(self) -> dict:
        """First successful grading per assigned revision; retries count once.

        Dashboard reads must not create a database or start the grading worker.
        """
        if not self.path.exists():
            return {}
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='grading_jobs'").fetchone():
                return {}
            rows = db.execute("""SELECT metadata_json FROM grading_jobs
                WHERE state='COMPLETED'
                  AND json_extract(metadata_json, '$.mode')='approved_snapshot'""")
            completions = {}
            for (body,) in rows:
                metadata = json.loads(body)
                key = (metadata["student_id"], metadata["test_id"], metadata["exam_revision"])
                completed = datetime.fromisoformat(metadata["finished_at"])
                if key not in completions or completed < completions[key]:
                    completions[key] = completed
            return completions

    def list_jobs(self, exam_id=None, limit=20):
        where = " WHERE json_extract(metadata_json, '$.mode')='approved_snapshot' AND json_extract(metadata_json, '$.test_id')=?" if exam_id else ""
        parameters = (exam_id, limit) if exam_id else (limit,)
        with self.connection() as db:
            rows = db.execute(
                "SELECT metadata_json FROM grading_jobs" + where + " ORDER BY rowid DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [json.loads(row["metadata_json"]) for row in rows]

    def existing(self, key, request_hash):
        with self.connection() as db:
            row = db.execute(
                "SELECT job_id,request_hash FROM grading_jobs WHERE idempotency_key=? "
                "UNION ALL SELECT job_id,request_hash FROM grading_request_keys WHERE idempotency_key=?",
                (key, key),
            ).fetchone()
        if row is None:
            return None
        if row["request_hash"] != request_hash:
            raise ApiFailure(
                409,
                "GRADING_IDEMPOTENCY_CONFLICT",
                "Idempotency key đã dùng cho nội dung khác; dùng key mới cho bài làm mới.",
            )
        return self.get(row["job_id"])

    def admit(self, payload, context, config):
        body_hash = fingerprint(payload)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT job_id,request_hash FROM grading_jobs WHERE idempotency_key=? "
                "UNION ALL SELECT job_id,request_hash FROM grading_request_keys WHERE idempotency_key=?",
                (payload.idempotency_key, payload.idempotency_key),
            ).fetchone()
            if previous:
                if previous["request_hash"] != body_hash:
                    raise ApiFailure(
                        409,
                        "GRADING_IDEMPOTENCY_CONFLICT",
                        "Idempotency key đã dùng cho nội dung khác.",
                    )
                job_id = previous["job_id"]
            else:
                attempt_id = signature = None
                if context.mode == "approved_snapshot":
                    attempt_id, signature = attempt_identity(payload, context)
                    existing_attempt = db.execute(
                        "SELECT fingerprint,job_id FROM grading_attempts WHERE student_id=? AND attempt_id=?",
                        (context.student_id, attempt_id)).fetchone()
                    if existing_attempt:
                        if existing_attempt[0] != signature:
                            raise ApiFailure(409, "GRADING_ATTEMPT_CONFLICT", "A saved attempt cannot be replaced with different answers or revision.")
                        db.execute("INSERT INTO grading_request_keys VALUES (?,?,?)",
                                   (payload.idempotency_key, body_hash, existing_attempt[1]))
                        saved = db.execute("SELECT metadata_json,result_json FROM grading_jobs WHERE job_id=?",
                                           (existing_attempt[1],)).fetchone()
                        return {"metadata": json.loads(saved[0]), "result": json.loads(saved[1])}
                active = db.execute(
                    "SELECT COUNT(*) FROM grading_jobs WHERE state IN ('QUEUED','RUNNING')"
                ).fetchone()[0]
                if active >= config.capacity:
                    raise ApiFailure(
                        503,
                        "GRADING_QUEUE_FULL",
                        "Hàng đợi chấm đã đầy; chờ job đang chạy hoàn tất rồi gửi lại cùng key.",
                    )
                job_id = "G_" + uuid4().hex
                metadata = {
                    "job_id": job_id,
                    "state": "QUEUED",
                    "mode": context.mode,
                    "experimental": context.mode == "experimental",
                    "test_id": context.test_id,
                    "student_id": context.student_id,
                    "exam_revision": context.exam_revision,
                    "engine_revision": GRADING_REVISION,
                    "integration_revision": INTEGRATION_REVISION,
                    "configuration": {
                        **config.model_dump(
                            mode="json",
                            include={
                                "model",
                                "base_url",
                                "timeout_seconds",
                                "num_predict",
                                "num_ctx",
                                "max_repairs",
                                "rubric_enabled",
                                "rubric_num_predict",
                            },
                        ),
                        "think": False,
                        "temperature": 0,
                        "seed": 42,
                    },
                    "created_at": now(),
                    "started_at": None,
                    "finished_at": None,
                    "elapsed_seconds": 0,
                    "completed_questions": 0,
                    "total_questions": len(context.questions),
                    "definite_questions": 0,
                    "uncertain_questions": 0,
                    "provider_failures": 0,
                    "error_code": None,
                    "questions": [],
                    "attempt_id": attempt_id,
                    "assessment": {
                        "state": "pending" if context.assessment_parameters else
                                 ("not_configured" if context.mode == "approved_snapshot" else "not_requested"),
                        "rubric_version": RUBRIC_VERSION,
                    },
                }
                result = {
                    "test_id": context.test_id,
                    "student_id": context.student_id,
                    "submissions": [],
                    "feedback": None,
                }
                db.execute(
                    "INSERT INTO grading_jobs VALUES (?,?,?,?,?,?,?,?)",
                    (
                        job_id,
                        payload.idempotency_key,
                        body_hash,
                        payload.model_dump_json(),
                        context.model_dump_json(),
                        "QUEUED",
                        encode(metadata),
                        encode(result),
                    ),
                )
                if attempt_id:
                    db.execute("INSERT INTO grading_attempts VALUES (?,?,?,?)",
                               (context.student_id, attempt_id, signature, job_id))
        return self.get(job_id)

    def get(self, job_id):
        with self.connection() as db:
            row = db.execute(
                "SELECT metadata_json, result_json FROM grading_jobs WHERE job_id=?",
                (job_id,),
            ).fetchone()
        if row is None:
            raise ApiFailure(404, "GRADING_JOB_NOT_FOUND", "Không tìm thấy job chấm.")
        # Fresh decoded objects; retrieving never rewrites or regenerates feedback.
        return {"metadata": json.loads(row[0]), "result": json.loads(row[1])}

    def claim(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM grading_jobs WHERE state='QUEUED' ORDER BY rowid LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            metadata = json.loads(row["metadata_json"])
            metadata.update(state="RUNNING", started_at=now())
            db.execute(
                "UPDATE grading_jobs SET state='RUNNING',metadata_json=? WHERE job_id=?",
                (encode(metadata), row["job_id"]),
            )
            return row["job_id"], json.loads(row["context_json"])

    def processed(self, job_id, position, submission, progress, feedback=None):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT metadata_json,result_json,state FROM grading_jobs WHERE job_id=?",
                (job_id,),
            ).fetchone()
            if row["state"] != "RUNNING":
                return
            metadata, result = json.loads(row[0]), json.loads(row[1])
            db.execute(
                "INSERT INTO grading_questions VALUES (?,?,?,?,?)",
                (
                    job_id,
                    position,
                    submission["question_id"],
                    encode(submission),
                    encode(progress),
                ),
            )
            result["submissions"].append(submission)
            metadata["questions"].append(progress)
            metadata["completed_questions"] += 1
            metadata["elapsed_seconds"] = sum(
                p["seconds"] for p in metadata["questions"]
            )
            uncertain = progress["verdict"] == "UNCERTAIN"
            metadata["uncertain_questions"] += int(uncertain)
            metadata["definite_questions"] += int(not uncertain)
            metadata["provider_failures"] += int(
                progress["issue"] in ("provider_timeout", "provider_failure")
            )
            if metadata["completed_questions"] == metadata["total_questions"]:
                if feedback is None:
                    raise ValueError(
                        "Full-exam feedback must be persisted with the last processed question"
                    )
                result["feedback"] = feedback
                metadata.update(state="COMPLETED", finished_at=now())
            elif feedback is not None:
                raise ValueError("Feedback cannot be attached to a partial exam")
            db.execute(
                "UPDATE grading_jobs SET state=?, metadata_json=?, result_json=? WHERE job_id=?",
                (
                    metadata["state"],
                    encode(metadata),
                    encode(result),
                    job_id,
                ),
            )

    def finish_unfinished(
        self, state="INTERRUPTED", code="GRADING_INTERRUPTED", job_id=None
    ):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            query = "SELECT job_id,metadata_json FROM grading_jobs WHERE state IN ('QUEUED','RUNNING')"
            rows = db.execute(
                query + (" AND job_id=?" if job_id else ""), (job_id,) if job_id else ()
            ).fetchall()
            for row in rows:
                metadata = json.loads(row[1])
                metadata.update(state=state, error_code=code, finished_at=now())
                db.execute(
                    "UPDATE grading_jobs SET state=?,metadata_json=? WHERE job_id=?",
                    (state, encode(metadata), row[0]),
                )


class ProcessLease:
    """Fail closed when two local processes try to own the same grading store."""

    def __init__(self, path):
        self.path = path.with_suffix(path.suffix + ".worker.lock")
        self.handle = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+b")
        try:
            if __import__("os").name == "nt":
                import msvcrt

                self.handle.seek(0)
                if not self.handle.read(1):
                    self.handle.write(b"0")
                    self.handle.flush()
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.handle = None
            raise ApiFailure(
                503,
                "GRADING_WORKER_ALREADY_ACTIVE",
                "Chỉ chạy một process/worker cho cùng GRADING_DB.",
            ) from None

    def close(self):
        if self.handle:
            self.handle.close()
            self.handle = None
