
import json

with open("data/test_results.json", encoding="utf-8") as f:
    results = json.load(f)

for source in ("rule", "llm"):
    tests = [x for x in results if x["source"] == source]
    mismatches = [
        x for x in tests
        if not x["status_match"] and not x["error"]
    ]
    print(
        f"{source:5} tests={len(tests):3} "
        f"mismatched={len(mismatches)}"
    )

print("\nErrors:")
print([x["test_id"] for x in results if x["error"]])

print("\nSlow samples (>1500 ms):")
for x in results:
    for timing in x["timings_ms"]:
        if timing > 1500:
            print(x["test_id"], timing, "ms")

print("\nForbidden tests:")
for x in results:
    if x["category"] == "forbidden":
        print(
            x["test_id"],
            "expected", x["expected_status"],
            "got", x["actual_status"]
        )

print("\nAll mismatches:")
for x in results:
    if not x["status_match"] and not x["error"]:
        print(
            x["test_id"],
            x["endpoint"],
            "expected", x["expected_status"],
            "got", x["actual_status"],
            "source:", x["source"]
        )
