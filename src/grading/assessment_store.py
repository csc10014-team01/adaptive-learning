"""Durable automatic assessment, kept separate from legacy manual PCM reviews."""

import hashlib
import json
from time import perf_counter

from src.api.data_adapter import ApiFailure
from src.grading.pcm import Registry, estimate, mastery_level
from src.grading.rubric import RUBRIC_VERSION


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def attempt_identity(payload, context):
    # Missing IDs conservatively identify identical submissions as the same
    # attempt. A genuinely new attempt (including identical answers) needs an ID.
    source = dict(student_id=context.student_id, exam_id=context.test_id,
                  revision=context.exam_revision,
                  answers=sorted([a.model_dump() for a in context.answers], key=lambda a: a["question_id"]))
    digest = hashlib.sha256(encoded(source).encode("utf-8")).hexdigest()
    return getattr(payload, "attempt_id", None) or "auto_" + digest, digest


def initialize_assessment(db):
    # Additive, idempotent runtime migration. Canonical databases are untouched.
    db.execute("""CREATE TABLE IF NOT EXISTS grading_attempts (
        student_id TEXT NOT NULL, attempt_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
        job_id TEXT NOT NULL, PRIMARY KEY(student_id, attempt_id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS grading_request_keys (
        idempotency_key TEXT PRIMARY KEY, request_hash TEXT NOT NULL, job_id TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS assessment_parameters (
        version TEXT PRIMARY KEY, parameters TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS assessment_observations (
        student_id TEXT NOT NULL, attempt_id TEXT NOT NULL, question_id TEXT NOT NULL,
        job_id TEXT NOT NULL, skill_id TEXT NOT NULL, level INTEGER NOT NULL CHECK(level BETWEEN 0 AND 4),
        source_json TEXT NOT NULL, rubric_version TEXT NOT NULL,
        parameter_version TEXT NOT NULL, item_json TEXT NOT NULL,
        PRIMARY KEY(student_id, attempt_id, question_id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS skill_assessments (
        student_id TEXT NOT NULL, skill_id TEXT NOT NULL, result TEXT NOT NULL,
        PRIMARY KEY(student_id, skill_id))""")
    db.execute("CREATE INDEX IF NOT EXISTS observation_skill ON assessment_observations(student_id, skill_id)")


class AssessmentStore:
    def finalize_assessment(self, job_id):
        """Commit observations, cumulative estimates and update state atomically."""
        started = perf_counter()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            job = db.execute("SELECT * FROM grading_jobs WHERE job_id=?", (job_id,)).fetchone()
            if job is None:
                raise ApiFailure(404, "GRADING_JOB_NOT_FOUND", "Unknown grading job")
            metadata = json.loads(job["metadata_json"])
            update = metadata.get("assessment", {})
            if job["state"] != "COMPLETED":
                raise ApiFailure(409, "PCM_JOB_NOT_READY", "Grading has not completed")
            if update.get("state") not in ("pending", "failed"):
                return update
            context = json.loads(job["context_json"])
            registry = Registry.model_validate(context["assessment_parameters"])
            if registry.rubric_version != RUBRIC_VERSION:
                raise ApiFailure(409, "PCM_VERSION_CONFLICT", "Unsupported automatic rubric")
            result = json.loads(job["result_json"])
            excluded, eligible = [], []
            by_id = {q["question_id"]: q for q in context["approved_snapshot"]["questions"]}
            for submission in result["submissions"]:
                qid = submission["question_id"]
                assessment = submission.get("rubric_assessment") or {}
                if (submission["grading_result"]["overall_result"] == "UNCERTAIN"
                        or assessment.get("status") != "ASSESSED"):
                    excluded.append({"question_id": qid,
                                     "reason": assessment.get("reason_code") or "verdict_unresolved"})
                    continue
                question = by_id[qid]
                source = question["source_ref"]
                primary = question.get("target_skill_id")
                if primary is None and len(question["skill_ids"]) == 1:
                    (primary,) = question["skill_ids"]
                item = registry.item_for(source, primary)
                level = assessment.get("observed_level")
                if (not item or not primary or item.skill_id != primary
                    or assessment.get("rubric_version") != registry.rubric_version
                    or type(level) is not int or not 0 <= level <= 4):
                    raise ApiFailure(422, "PCM_INVALID_OBSERVATION", "Missing or mismatched item parameters")
                eligible.append((qid, source, item, level))
            parameters = encoded(registry.model_dump(mode="json"))
            if eligible:
                previous = db.execute("SELECT parameters FROM assessment_parameters WHERE version=?",
                                      (registry.version,)).fetchone()
                if previous and previous[0] != parameters:
                    raise ApiFailure(409, "PCM_PARAMETER_CONFLICT", "Registry changed without a new version")
                incompatible = db.execute("""SELECT 1 FROM assessment_observations
                    WHERE student_id=? AND parameter_version<>? LIMIT 1""",
                    (context["student_id"], registry.version)).fetchone()
                if incompatible:
                    raise ApiFailure(409, "PCM_VERSION_CONFLICT", "Explicit migration required for historical evidence")
                db.execute("INSERT OR IGNORE INTO assessment_parameters VALUES (?,?)", (registry.version, parameters))
            for qid, source, item, level in eligible:
                db.execute("INSERT INTO assessment_observations VALUES (?,?,?,?,?,?,?,?,?,?)", (
                    context["student_id"], metadata["attempt_id"], qid, job_id,
                    item.skill_id, level, encoded(source), RUBRIC_VERSION,
                    registry.version, encoded(item.model_dump(mode="json")),
                ))
            skills = {}
            for skill in sorted({item.skill_id for _, _, item, _ in eligible}):
                rows = db.execute("""SELECT * FROM assessment_observations
                    WHERE student_id=? AND skill_id=? ORDER BY rowid""",
                    (context["student_id"], skill)).fetchall()
                observations = [(row["level"], json.loads(row["item_json"])["thresholds"]) for row in rows]
                theta, sd = estimate(observations)
                record = {
                    "theta_eap": theta, "posterior_sd": sd,
                    "mastery_score": mastery_level(theta, registry.mastery_cuts),
                    "evidence_count": len(rows), "parameter_version": registry.version,
                    "rubric_version": RUBRIC_VERSION, "parameter_status": registry.parameter_status,
                    "source": "pcm_accumulated", "last_job_id": job_id,
                }
                db.execute("INSERT OR REPLACE INTO skill_assessments VALUES (?,?,?)",
                           (context["student_id"], skill, encoded(record)))
                skills[skill] = record
            update = {
                "state": "applied" if eligible else "no_eligible_evidence",
                "used_questions": len(eligible), "total_questions": len(result["submissions"]),
                "excluded": excluded, "skills": skills, "parameter_version": registry.version,
                "rubric_version": RUBRIC_VERSION, "seconds": perf_counter() - started,
            }
            metadata["assessment"] = update
            db.execute("UPDATE grading_jobs SET metadata_json=? WHERE job_id=?", (encoded(metadata), job_id))
            return update

    def assessment_failed(self, job_id, code):
        with self.connection() as db:
            row = db.execute("SELECT metadata_json FROM grading_jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                return
            metadata = json.loads(row[0])
            if metadata.get("assessment", {}).get("state") not in ("pending", "failed"):
                return
            metadata["assessment"] = {"state": "failed", "error_code": code}
            db.execute("UPDATE grading_jobs SET metadata_json=? WHERE job_id=?", (encoded(metadata), job_id))

    def pending_assessments(self):
        with self.connection() as db:
            return [row[0] for row in db.execute("""SELECT job_id FROM grading_jobs
                WHERE state='COMPLETED' AND json_extract(metadata_json,'$.assessment.state')='pending'""")]

    def accumulated_skills(self, db, student_id):
        return {row[0]: json.loads(row[1]) for row in db.execute(
            "SELECT skill_id,result FROM skill_assessments WHERE student_id=?", (student_id,))}

    def runtime_history(self, db, student_id):
        from src.api.schemas import LearningHistoryItem

        history = []
        for row in db.execute("""SELECT job_id,context_json,result_json FROM grading_jobs
            WHERE state='COMPLETED' AND json_extract(metadata_json,'$.mode')='approved_snapshot'
            AND json_extract(metadata_json,'$.student_id')=? ORDER BY rowid""", (student_id,)):
            context, result = json.loads(row[1]), json.loads(row[2])
            sources = {q["question_id"]: q["source_ref"]["id"] for q in context["approved_snapshot"]["questions"]}
            wrong = [sources[s["question_id"]] for s in result["submissions"]
                     if s["grading_result"]["overall_result"] == "INCORRECT"]
            history.append(LearningHistoryItem(test_id=row[0], wrong_questions=wrong))
        return history
