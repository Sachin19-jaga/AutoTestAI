
import argparse
import json

from app.models import TestCase, TestResult
from app.agents.executor import Executor
from app.agents.anomaly import train, score

ap = argparse.ArgumentParser()
ap.add_argument("--base-url", default="http://localhost:9000")
ap.add_argument("--reps", type=int, default=30)
ap.add_argument("--contamination", type=float, default=0.05)
args = ap.parse_args()


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


cases = [
    TestCase.model_validate(c)
    for c in load("data/test_cases.json")
]

results = [
    TestResult.model_validate(r)
    for r in load("data/test_results.json")
]

bugs = load("data/detected_bugs.json")

# 1. Collect normal-behaviour baseline
ex = Executor(args.base_url, perf_runs=3)

baseline = [
    ex.run_test(c)
    for c in cases
    if c.category == "happy"
    for _ in range(args.reps)
]

baseline = [
    r for r in baseline
    if r.status_match and not r.error
]

print(f"Baseline responses: {len(baseline)}")

# 2. Train endpoint-specific models
models = train(
    baseline,
    contamination=args.contamination
)

flagged = score(models, results)

# 3. Compare with Phase 5 findings (pseudo ground truth)
bug_tests = {
    test_id
    for bug in bugs
    for test_id in bug["test_ids"]
}

flagged_ids = set(flagged)

tp = len(flagged_ids & bug_tests)
fp = len(flagged_ids - bug_tests)
fn = len(bug_tests - flagged_ids)

precision = tp / (tp + fp) if tp + fp else 0
recall = tp / (tp + fn) if tp + fn else 0

f1 = (
    2 * precision * recall / (precision + recall)
    if precision + recall else 0
)

print(f"\nModels trained for {len(models)} endpoints")
print(f"Flagged tests: {len(flagged)}")
print(flagged)

print(
    f"Precision={precision:.2f} "
    f"Recall={recall:.2f} "
    f"F1={f1:.2f} "
    f"(TP={tp} FP={fp} FN={fn})"
)

print(
    "Flagged but in no Phase 5 bug "
    "(review by hand):",
    sorted(flagged_ids - bug_tests)
)

# 4. Save anomaly report
with open("data/anomalies.json", "w", encoding="utf-8") as f:
    json.dump(
        {
            "flagged": flagged,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "contamination": args.contamination,
            "models_trained": len(models),
            "baseline_responses": len(baseline)
        },
        f,
        indent=2
    )

print("\nSaved to data/anomalies.json")
