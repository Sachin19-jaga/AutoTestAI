
import json

with open("data/test_cases.json", encoding="utf-8") as f:
    cases = json.load(f)

with open("data/test_results.json", encoding="utf-8") as f:
    results = json.load(f)

wanted = {"T015", "T018", "T057", "T058"}

print("========== TEST CASE DETAILS ==========")

for case in cases:
    if case.get("id") in wanted:
        print("\nTEST CASE:", case["id"])
        print(json.dumps(case, indent=2))

print("\n========== EXECUTION DETAILS ==========")

for result in results:
    if result.get("test_id") in wanted:
        print("\nRESULT:", result["test_id"])
        print(json.dumps(result, indent=2))
