"""Reproducible numerical, integration and local HTTP checks; no live AI claims.

Run with python -m tools.recheck_assessment. Runtime databases are isolated.
The model transport is scripted, so this measures SA/functional behavior, not AG.
"""

import json
import os
import platform
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from fastapi.testclient import TestClient

from src.api.data_adapter import DEFAULT_BANK
from src.api.schemas import SkillMastery
from src.grading.pcm import estimate, mastery_level
from src.grading.rubric import RUBRIC_VERSION
from tests.integration.test_automatic_assessment import (
    HEADERS, REQUEST, application, approved_exam, post, reference_eap, submission, wait,
)
from tools.prepare_pcm_registry import build_registry

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output/evaluation-recheck"


def numerical_checks():
    rows = []
    base = [-1.5, -0.5, 0.5, 1.5]
    for family in range(5):
        for level in range(5):
            if family == 0:
                observations = [(level, base)]
            elif family == 1:
                observations = [(level, base)] * 2
            elif family == 2:
                observations = [(level, base), (4 - level, base)]
            elif family == 3:
                observations = [(level, [v - 0.6 for v in base]),
                                ((level + 1) % 5, [v + 0.6 for v in base])]
            else:
                observations = [((level + j) % 5, [v + (j % 3 - 1) * 0.6 for v in base])
                                for j in range(10)]
            actual, expected = estimate(observations), reference_eap(observations)
            rows.append({"case_id": f"N{family * 5 + level + 1:02}",
                         "observations": observations, "eap_actual": actual[0], "sd_actual": actual[1],
                         "eap_reference": expected[0], "sd_reference": expected[1],
                         "eap_error": abs(actual[0] - expected[0]), "sd_error": abs(actual[1] - expected[1])})
    cuts = [-1.5, -0.5, 0.5, 1.5]
    boundaries = [{"theta": cut + delta, "expected": i + int(delta >= 0),
                   "actual": mastery_level(cut + delta, cuts)}
                  for i, cut in enumerate(cuts) for delta in (-0.00001, 0, 0.00001)]
    empty = SkillMastery(skill_id="A001", mastery_score=2.0, evidence_count=0)
    boundaries.append({"scenario": "no_evidence", "expected": None, "actual": empty.mastery_score})
    return {"cases": rows, "mastery_checks": boundaries,
            "max_eap_error": max(r["eap_error"] for r in rows),
            "max_sd_error": max(r["sd_error"] for r in rows),
            "numerical_passed": sum(r["eap_error"] <= 0.001 for r in rows),
            "mastery_passed": sum(r["actual"] == r["expected"] for r in boundaries)}


def integration_checks(runtime):
    registry, _ = build_registry(DEFAULT_BANK)
    registry_file = runtime / "registry.json"
    registry_file.write_text(registry.model_dump_json(indent=2), encoding="utf-8")
    os.environ["PCM_REGISTRY_FILE"] = str(registry_file)
    calls, checks = [], []
    expected_levels = defaultdict(list)

    def check(name, student_id="ST001"):
        with sqlite3.connect(runtime / "grading.db") as db:
            rows = dict(db.execute("SELECT skill_id,COUNT(*) FROM assessment_observations WHERE student_id=? GROUP BY skill_id",
                                   (student_id,)).fetchall())
        expected = {skill: len(values) for skill, values in expected_levels.items()}
        row = {"case_id": f"C{len(checks)+1:02}", "scenario": name,
               "expected_counts": expected, "actual_counts": rows, "passed": rows == expected}
        checks.append(row)
        assert row["passed"], row

    def add(exam, indices, level):
        for i in indices:
            question = exam["questions"][i]
            primary = question["target_skill_id"]
            item = registry.item_for(question["source_ref"], primary)
            expected_levels[primary].append((level, item.thresholds))

    app = application(runtime, calls)
    with TestClient(app, headers=HEADERS) as client:
        exam = approved_exam(client)
        blank = submission(exam, "audit-first", ["", ""])
        first = post(client, blank)
        assert wait(client, first)["metadata"]["assessment"]["state"] == "applied"
        add(exam, range(2), 0)
        check("first_attempt")
        assert post(client, blank) == first
        check("same_idempotency_key")
        assert post(client, dict(blank, idempotency_key="audit-regrade")) == first
        check("same_attempt_new_key")
        wait(client, post(client, submission(exam, "audit-second", ["", ""])))
        add(exam, range(2), 0)
        check("new_attempt_identical_answers")
        wait(client, post(client, submission(exam, "audit-mixed", ["", "AMBIGUOUS"])))
        add(exam, [0], 0)
        check("timeout_excluded_blank_included")
        all_u = wait(client, post(client, submission(exam, "audit-all-u", ["AMBIGUOUS", "AMBIGUOUS"])))
        assert all_u["metadata"]["assessment"]["state"] == "no_eligible_evidence"
        check("all_unresolved_no_update")
        wait(client, post(client, submission(exam, "audit-correct")))
        add(exam, range(2), 4)
        check("valid_nonblank_levels")
        changed = submission(exam, "audit-first", ["changed", ""])
        changed["idempotency_key"] = "audit-conflicting-attempt"
        assert client.post("/api/v1/grading/jobs", json=changed).status_code == 409
        check("conflicting_attempt_rejected")
        changed["idempotency_key"] = "audit-regrade"
        assert client.post("/api/v1/grading/jobs", json=changed).status_code == 409
        check("conflicting_alias_rejected")
        for _ in range(5):
            assert client.get("/api/v1/students/ST001/profile").status_code == 200
        check("profile_reads_do_not_add_evidence")
        profile = client.get("/api/v1/students/ST001/profile").json()
        plan = client.post("/api/v1/exams/plan", json=REQUEST)
        generated = client.post("/api/v1/exams/generate", json=REQUEST)
        assert plan.status_code == generated.status_code == 200
        assert plan.json()["skill_classifications"] == generated.json()["planner_summary"]["skill_classifications"]
    with TestClient(application(runtime, calls), headers=HEADERS) as client:
        assert client.get("/api/v1/students/ST001/profile").json() == profile
        check("restart_preserves_evidence_and_profile")
        assert post(client, dict(blank, idempotency_key="audit-regrade")) == first
        check("regrade_after_restart")
    cumulative = []
    for skill, observations in expected_levels.items():
        expected = reference_eap(observations)
        actual = profile["assessment_details"][skill]
        cumulative.append({"skill_id": skill, "observations": observations,
                           "eap_actual": actual["theta_eap"], "eap_reference": expected[0],
                           "eap_error": abs(actual["theta_eap"] - expected[0])})
    return {"cases": checks, "passed": sum(r["passed"] for r in checks),
            "cumulative_reference": cumulative, "scripted_model_calls": len(calls),
            "registry_version": registry.version, "parameter_status": "synthetic"}


def profile_http_checks(runtime):
    token = secrets.token_urlsafe(32)
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    env = {**os.environ, "API_TEACHER_TOKEN": token, "EXAM_BACKEND": "fake", "PROFILE_SOURCE": "m3",
           "EXAM_DB": str(runtime / "exams.db"), "GRADING_DB": str(runtime / "grading.db"),
           "PCM_REGISTRY_FILE": str(runtime / "registry.json"), "KORO_EXPERIMENTAL_INDIRECT": "0"}
    opener = build_opener(ProxyHandler({}))
    request = Request(f"http://127.0.0.1:{port}/api/v1/students/ST001/profile",
                      headers={"Authorization": "Bearer " + token})
    with (OUTPUT / "profile-server.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "src.api.main:app", "--host", "127.0.0.1",
                                    "--port", str(port), "--workers", "1", "--log-level", "warning"],
                                   cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    with opener.open(request, timeout=2) as response:
                        data = json.loads(response.read())
                    break
                except OSError:
                    if time.monotonic() > deadline or process.poll() is not None:
                        raise RuntimeError("Local profile server did not become ready")
                    time.sleep(0.1)
            rows = []
            for i in range(30):
                started = time.perf_counter()
                with opener.open(request, timeout=5) as response:
                    raw = response.read()
                elapsed = time.perf_counter() - started
                profile = json.loads(raw)
                assert profile == data
                rows.append({"request": i+1, "seconds": elapsed, "status": 200, "response_bytes": len(raw)})
            return {"requests": rows, "warmup_requests": 1, "concurrency": 1,
                    "protocol": "HTTP over localhost to one uvicorn process", "failures": 0,
                    "max_seconds": max(r["seconds"] for r in rows),
                    "mean_seconds": sum(r["seconds"] for r in rows) / len(rows)}
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    runtime = ROOT / "data/runtime/evaluation-recheck" / stamp
    runtime.mkdir(parents=True)
    result = {"run_id": stamp, "reporting_date": "2026-12-16", "rubric_version": RUBRIC_VERSION,
              "python": platform.python_version(), "os": platform.platform(),
              "live_model": False, "runtime": str(runtime)}
    previous_registry = os.environ.get("PCM_REGISTRY_FILE")
    try:
        result["numerical"] = numerical_checks()
        result["integration"] = integration_checks(runtime)
        result["profile_http"] = profile_http_checks(runtime)
    finally:
        if previous_registry is None:
            os.environ.pop("PCM_REGISTRY_FILE", None)
        else:
            os.environ["PCM_REGISTRY_FILE"] = previous_registry
        (OUTPUT / "assessment_recheck.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"numerical_passed": result["numerical"]["numerical_passed"],
                      "max_eap_error": result["numerical"]["max_eap_error"],
                      "max_sd_error": result["numerical"]["max_sd_error"],
                      "mastery_passed": result["numerical"]["mastery_passed"],
                      "evidence_checks_passed": result["integration"]["passed"],
                      "profile_max_seconds": result["profile_http"]["max_seconds"],
                      "artifact": str(OUTPUT / "assessment_recheck.json")}, ensure_ascii=True))


if __name__ == "__main__":
    main()
