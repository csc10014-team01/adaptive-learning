
import csv
import json
import statistics
import sys
import time

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.grading.pcm import Registry, Review, assess


DATA_PATH = ROOT / "src" / "grading" / "test_pcm.json"
OUTPUT_DIR = ROOT / "tests" / "performance" / "results"

SEQUENTIAL_RUNS = 100
CONCURRENT_REQUESTS = 100
WORKER_LEVELS = [5, 10, 20, 50]
WARMUP_RUNS = 5


def load_cases():
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    cases = []

    for test_id, item in data.items():
        cases.append({
            "test_id": test_id,
            "snapshot": item["snapshot"],
            "review": Review.model_validate(item["review"]),
            "registry": Registry.model_validate(item["registry"]),
        })

    if not cases:
        raise ValueError("No PCM test cases found.")

    return cases


def execute_pcm(case):
    start = time.perf_counter()

    try:
        result = assess(
            case["snapshot"],
            case["review"],
            case["registry"],
        )

        elapsed = (time.perf_counter() - start) * 1000

        if not isinstance(result, dict) or not result:
            raise ValueError("Invalid PCM result")

        return elapsed, True, None

    except Exception as exc:
        elapsed = (time.perf_counter() - start) * 1000
        return elapsed, False, str(exc)


def percentile(values, p):
    values = sorted(values)

    if not values:
        return 0.0

    position = (len(values) - 1) * p
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)

    return values[lower] + (
        values[upper] - values[lower]
    ) * (position - lower)


def summarize(name, workers, records, wall_time):
    latencies = [r[0] for r in records]
    failures = [r for r in records if not r[1]]

    success = len(records) - len(failures)
    total = len(records)

    return {
        "test": name,
        "workers": workers,
        "total_requests": total,
        "successful_requests": success,
        "failed_requests": len(failures),
        "failure_rate_percent": (
            len(failures) / total * 100 if total else 0
        ),
        "avg_ms": statistics.mean(latencies) if latencies else 0,
        "median_ms": statistics.median(latencies) if latencies else 0,
        "p95_ms": percentile(latencies, 0.95),
        "p99_ms": percentile(latencies, 0.99),
        "throughput_rps": (
            success / wall_time if wall_time > 0 else 0
        ),
        "wall_time_seconds": wall_time,
    }


def print_result(result):
    print(f"\n--- {result['test']} ---")
    print(f"Workers: {result['workers']}")
    print(f"Total requests: {result['total_requests']}")
    print(f"Successful: {result['successful_requests']}")
    print(f"Failed: {result['failed_requests']}")
    print(f"Failure rate: {result['failure_rate_percent']:.2f}%")
    print(f"Average: {result['avg_ms']:.3f} ms")
    print(f"Median: {result['median_ms']:.3f} ms")
    print(f"P95: {result['p95_ms']:.3f} ms")
    print(f"P99: {result['p99_ms']:.3f} ms")
    print(f"Throughput: {result['throughput_rps']:.2f} req/s")
    print(f"Wall time: {result['wall_time_seconds']:.3f} s")


def run_sequential(cases):
    print("\n=== RESPONSE TIME TEST ===")

    for i in range(WARMUP_RUNS):
        _, success, error = execute_pcm(cases[i % len(cases)])

        if not success:
            raise RuntimeError(f"Warm-up failed: {error}")

    records = []
    start = time.perf_counter()

    for i in range(SEQUENTIAL_RUNS):
        records.append(execute_pcm(cases[i % len(cases)]))

    wall_time = time.perf_counter() - start

    result = summarize("Sequential", 1, records, wall_time)
    print_result(result)

    return result


def run_concurrency(cases, workers):
    print(f"\n=== CONCURRENCY TEST: {workers} WORKERS ===")

    selected_cases = [
        cases[i % len(cases)]
        for i in range(CONCURRENT_REQUESTS)
    ]

    records = []
    start = time.perf_counter()

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(execute_pcm, case)
            for case in selected_cases
        ]

        for future in futures:
            records.append(future.result())

    wall_time = time.perf_counter() - start

    result = summarize(
        f"Concurrency_{workers}",
        workers,
        records,
        wall_time,
    )

    print_result(result)

    return result


def save_results(results):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    csv_path = OUTPUT_DIR / "pcm_performance.csv"
    json_path = OUTPUT_DIR / "pcm_performance.json"

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=results[0].keys(),
        )
        writer.writeheader()
        writer.writerows(results)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=4, ensure_ascii=False)

    print("\n=== OUTPUT FILES ===")
    print(csv_path)
    print(json_path)


def main():
    print("PCM PERFORMANCE BENCHMARK")
    print("=========================")

    cases = load_cases()

    print(f"Loaded {len(cases)} PCM test cases.")

    for case in cases:
        _, success, error = execute_pcm(case)

        if not success:
            raise RuntimeError(
                f"PCM validation failed for {case['test_id']}: {error}"
            )

    results = [run_sequential(cases)]

    for workers in WORKER_LEVELS:
        results.append(run_concurrency(cases, workers))

    save_results(results)

    print("\nBenchmark completed.")


if __name__ == "__main__":
    main()
