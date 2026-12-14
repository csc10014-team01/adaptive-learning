import json
from locust import HttpUser, task, between
from src.grading.pcm import Registry, Review, assess 
import math
from pathlib import Path
from collections import Counter, defaultdict
from types import SimpleNamespace
from math import isclose
import pytest

CURRENT_DIR = Path(__file__).resolve().parent

INPUT_FILE = CURRENT_DIR / "test_pcm.json"
OUTPUT_FILE = CURRENT_DIR / "test_pcm.txt"

print("Current file:", Path(__file__).resolve())
print("Input file:", INPUT_FILE.resolve())
print("Input exists:", INPUT_FILE.exists())
print("Output file:", OUTPUT_FILE.resolve())

def extract_tests(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    tests = []

    for test_id, test_data in data.items():
        tests.append({
            "test_id": test_id,
            "snapshot": test_data["snapshot"],
            "review": Review.model_validate(test_data["review"]),
            "registry": Registry.model_validate(test_data["registry"])
        })

    return tests

def run_pcm_tests(file_path):
    tests = extract_tests(file_path)
   
    results = []

    for test in tests: 
        
        try:
            result = assess(
                test["snapshot"],
                test["review"],
                test["registry"]
            )

            results.append({
                "test_id": test["test_id"],
                "result": result
            })

        except Exception as e:
            results.append({
                "test_id": test["test_id"],
                "error": str(e)
            })

    return results


# =========================================================
# CONFIGURATION
# =========================================================



@pytest.fixture(scope="module")
def raw_data():
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        return json.load(f)
    
@pytest.fixture(scope="module")
def extracted_tests():
    return extract_tests(str(INPUT_FILE))

@pytest.fixture(scope="module")
def results():
    return run_pcm_tests(str(INPUT_FILE))


def write_distribution_report(results, raw_data, output_file):
    mastery_counter = Counter()
    review_counter = Counter()

    # Mastery distribution from PCM output
    for item in results:
        if "error" in item:
            continue

        for skill_id, values in item["result"].items():
            mastery_counter[values["mastery_score"]] += 1

    # Review level distribution from input JSON
    for test_data in raw_data.values():
        for level in test_data["review"]["levels"].values():
            review_counter[level] += 1

    total_mastery = sum(mastery_counter.values())
    total_review = sum(review_counter.values())

    with open(output_file, "w", encoding="utf-8") as f:

        f.write("========== MASTERY SCORE DISTRIBUTION ==========\n")
        f.write(f"Total assessments: {total_mastery}\n\n")

        for level in range(5):
            count = mastery_counter[level]
            percentage = count / total_mastery * 100 if total_mastery else 0

            f.write(
                f"Mastery {level}: {count} "
                f"({percentage:.2f}%)\n"
            )

        f.write("\n========== REVIEW LEVEL DISTRIBUTION ==========\n")
        f.write(f"Total observations: {total_review}\n\n")

        for level in range(3):
            count = review_counter[level]
            percentage = count / total_review * 100 if total_review else 0

            f.write(
                f"Review Level {level}: {count} "
                f"({percentage:.2f}%)\n"
            )

def test_write_distribution_report(results, raw_data):
    write_distribution_report(
        results,
        raw_data,
        OUTPUT_FILE
    )

    assert OUTPUT_FILE.exists()
    assert OUTPUT_FILE.stat().st_size > 0

# =========================================================
# PCM-01: OUTPUT SCHEMA VALIDATION
# =========================================================

def test_output_schema(results, raw_data):
    """Validate the structure of run_pcm_tests output."""

    assert isinstance(results, list)
    assert len(results) == len(raw_data)

    expected_fields = {
        "theta_eap",
        "posterior_sd",
        "evidence_count",
        "mastery_score"
    }

    for item in results:
        assert "test_id" in item
        assert item["test_id"] in raw_data

        # Successful result
        if "result" in item:
            assert isinstance(item["result"], dict)

            for skill_id, values in item["result"].items():
                assert expected_fields.issubset(values.keys()), (
                    f"Missing fields: {item['test_id']} - {skill_id}"
                )

        # Failed result
        elif "error" in item:
            assert isinstance(item["error"], str)

        else:
            pytest.fail(
                f"Invalid output format: {item['test_id']}"
            )


# =========================================================
# PCM-02: EAP -> MASTERY BOUNDARY TESTING
# =========================================================

@pytest.mark.parametrize(
    "theta, expected_mastery",
    [
        (-2.01, 0),
        (-2.00, 1),
        (-1.99, 1),

        (-1.00 - 1e-13, 1),
        (-1.00, 2),
        (-1.00 + 1e-13, 2),

        (-1e-13, 2),
        (0.00, 3),
        (1e-13, 3),

        (1.00 - 1e-13, 3),
        (1.00, 4),
        (1.01, 4),
    ]
)
def test_eap_mastery_boundaries(theta, expected_mastery, monkeypatch):
    """
    Test mastery classification around all four cut points.

    Mock estimate() to isolate the EAP-to-mastery conversion
    logic inside assess().
    """

    # Minimal valid input for assess()
    question_id = "FQ_TEST"
    source_kind = "question"
    source_id = "QA_TEST"

    snapshot = {
        "questions": [
            {
                "question_id": question_id,
                "source_ref": {
                    "kind": source_kind,
                    "id": source_id
                },
                "skill_ids": ["A001"]
            }
        ]
    }

    review = SimpleNamespace(
        parameter_version="v1",
        levels={question_id: 1}
    )

    item = SimpleNamespace(
        skill_id="A001",
        thresholds=[0.5]
    )

    registry = SimpleNamespace(
        version="v1",
        mastery_cuts=[-2, -1, 0, 1],
        items={
            f"{source_kind}:{source_id}": item
        }
    )

    # Control EAP and posterior SD
    monkeypatch.setattr(
        "src.grading.pcm.estimate",
        lambda observations: (theta, 0.8)
    )

    result = assess(snapshot, review, registry)

    assert result["A001"]["mastery_score"] == expected_mastery


# =========================================================
# PCM-03: MASTERY DISTRIBUTION
# =========================================================

def test_mastery_distribution(results):
    """
    Analyze mastery distribution across all successful
    test cases and skill assessments.
    """

    mastery_counter = Counter()

    for item in results:

        if "error" in item:
            continue

        for skill_id, values in item["result"].items():

            mastery = values["mastery_score"]

            assert isinstance(mastery, int)
            assert 0 <= mastery <= 4

            mastery_counter[mastery] += 1

    total = sum(mastery_counter.values())

    assert total > 0

    print("\n========== MASTERY DISTRIBUTION ==========")

    for level in range(5):
        count = mastery_counter[level]
        percentage = count / total * 100

        print(
            f"Mastery {level}: "
            f"{count}/{total} ({percentage:.2f}%)"
        )

    print(f"Total skill assessments: {total}")


# =========================================================
# PCM-04: REVIEW LEVEL DISTRIBUTION
# =========================================================

def test_review_level_distribution(raw_data):
    """
    Analyze the distribution of review levels
    across all 25 test cases.
    """

    level_counter = Counter()

    for test_id, test_data in raw_data.items():

        levels = test_data["review"]["levels"]

        for question_id, level in levels.items():

            assert isinstance(level, int)
            assert level in [0, 1, 2], (
                f"Invalid level: {test_id} - {question_id}"
            )

            level_counter[level] += 1

    total = sum(level_counter.values())

    assert total == 100, (
        f"Expected 100 review observations, got {total}"
    )

    print("\n========== REVIEW LEVEL DISTRIBUTION ==========")

    for level in range(3):
        count = level_counter[level]
        percentage = count / total * 100

        print(
            f"Review Level {level}: "
            f"{count}/{total} ({percentage:.2f}%)"
        )

    print(f"Total review observations: {total}")


# =========================================================
# PCM-05: EVIDENCE COUNT CONSISTENCY
# =========================================================

def test_evidence_count_consistency(results, extracted_tests):
    """
    Verify evidence_count against the actual number
    of observations grouped by skill.
    """

    input_by_id = {
        test["test_id"]: test
        for test in extracted_tests
    }

    for output in results:

        if "error" in output:
            continue

        test = input_by_id[output["test_id"]]

        snapshot = test["snapshot"]
        review = test["review"]
        registry = test["registry"]

        questions = {
            q["question_id"]: q
            for q in snapshot["questions"]
        }

        expected_counts = Counter()

        for qid, level in review.levels.items():

            question = questions[qid]
            source = question["source_ref"]

            item = registry.items.get(
                f"{source['kind']}:{source['id']}"
            )

            if item:
                expected_counts[item.skill_id] += 1

        for skill_id, values in output["result"].items():

            assert values["evidence_count"] == expected_counts[skill_id], (
                f"Evidence mismatch: "
                f"{output['test_id']} - {skill_id}"
            )


# =========================================================
# PCM-06: POSTERIOR SD AND EAP VALIDATION
# =========================================================

def test_estimation_values_validity(results):

    for output in results:

        if "error" in output:
            continue

        for skill_id, values in output["result"].items():

            theta = values["theta_eap"]
            sd = values["posterior_sd"]
            evidence = values["evidence_count"]

            assert math.isfinite(theta), (
                f"Invalid EAP: {output['test_id']} - {skill_id}"
            )

            assert math.isfinite(sd), (
                f"Invalid SD: {output['test_id']} - {skill_id}"
            )

            assert sd > 0
            assert evidence > 0


# =========================================================
# PCM-07: MASTERY CONSISTENCY WITH EAP
# =========================================================

def test_mastery_consistency_with_eap(results, extracted_tests):

    input_by_id = {
        test["test_id"]: test
        for test in extracted_tests
    }

    for output in results:

        if "error" in output:
            continue

        registry = input_by_id[output["test_id"]]["registry"]

        for skill_id, values in output["result"].items():

            theta = values["theta_eap"]

            expected = sum(
                theta >= cut or isclose(
                    theta, cut,
                    rel_tol=0,
                    abs_tol=1e-14
                )
                for cut in registry.mastery_cuts
            )

            assert values["mastery_score"] == expected, (
                f"Mastery inconsistent with EAP: "
                f"{output['test_id']} - {skill_id}"
            )


# =========================================================
# PCM-08: TEST ID CONSISTENCY
# =========================================================

def test_test_id_consistency(results, raw_data):

    input_ids = set(raw_data.keys())
    output_ids = [item["test_id"] for item in results]

    assert len(output_ids) == len(set(output_ids))
    assert set(output_ids) == input_ids


# =========================================================
# PCM-09: ERROR RATE REPORT
# =========================================================

def test_error_rate_report(results):

    total = len(results)

    failed = [
        item for item in results
        if "error" in item
    ]

    successful = total - len(failed)

    error_rate = failed.__len__() / total * 100 if total else 0

    print("\n========== PCM EXECUTION REPORT ==========")
    print(f"Total tests: {total}")
    print(f"Successful: {successful}")
    print(f"Failed: {len(failed)}")
    print(f"Error rate: {error_rate:.2f}%")

    for item in failed:
        print(f"FAILED: {item['test_id']} - {item['error']}")

    assert total > 0
