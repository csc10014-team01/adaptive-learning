import json
from locust import HttpUser, task, between
from src.grading.pcm import Registry, Review, assess

path = r"C:\Users\LENOVO\.ssh\adaptive-learning-1\src\grading\test_pcm.json"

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
