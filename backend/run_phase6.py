
import argparse
import json
from pathlib import Path

from app.models import TestCase, TestResult
from app.agents.executor import Executor
from app.agents.anomaly import train, score


# ---------------- ARGUMENTS ----------------

parser = argparse.ArgumentParser(
    description="AutoTestAI Phase 6 - Isolation Forest"
)

parser.add_argument("--base-url", default="http://localhost:9000")
parser.add_argument("--reps", type=int, default=30)
parser.add_argument("--contamination", type=float, default=0.05)
parser.add_argument(
    "--baseline-file",
    default="data/anomaly_baseline.json"
)
parser.add_argument(
    "--refresh-baseline",
    action="store_true",
    help="Collect a new baseline instead of reusing the saved one"
)

args = parser.parse_args()

if args.reps < 1:
    parser.error("--reps must be at least 1")

if not 0 < args.contamination <= 0.5:
    parser.error("--contamination must be greater than 0 and at most 0.5")


# ---------------- LOAD DATA ----------------

def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


cases = [
    TestCase.model_validate(item)
    for item in load("data/test_cases.json")
]

results = [
    TestResult.model_validate(item)
    for item in load("data/test_results.json")
]

bugs = load("data/detected_bugs.json")

baseline_path = Path(args.baseline_file)
baseline_path.parent.mkdir(parents=True, exist_ok=True)


# ---------------- BASELINE COLLECTION / REUSE ----------------

if baseline_path.exists() and not args.refresh_baseline:
    print("\nLoading saved baseline...")

    baseline_data = load(str(baseline_path))
    baseline = [
        TestResult.model_validate(item)
        for item in baseline_data["responses"]
    ]

    print("Reusing the existing baseline.")
    print(f"Original repetitions: {baseline_data['reps']}")

else:
    print("\nCollecting normal-behaviour baseline...")

    executor = Executor(
        args.base_url,
        perf_runs=3
    )

    baseline = [
        executor.run_test(case)
        for case in cases
        if case.category == "happy"
        for _ in range(args.reps)
    ]

    baseline = [
        result for result in baseline
        if result.status_match and not result.error
    ]

    baseline_data = {
        "base_url": args.base_url,
        "reps": args.reps,
        "responses": [
            result.model_dump(mode="json")
            for result in baseline
        ]
    }

    with open(baseline_path, "w", encoding="utf-8") as f:
        json.dump(baseline_data, f, indent=2)

    print(f"Baseline saved to: {baseline_path}")

print(f"Baseline responses: {len(baseline)}")


# ---------------- TRAIN MODELS ----------------

print("\nTraining Isolation Forest models...")

models = train(
    baseline,
    contamination=args.contamination
)

print(f"Models trained: {len(models)}")


# ---------------- SCORE TEST RESULTS ----------------

print("\nScoring test results...")

flagged = score(models, results)
flagged_ids = set(flagged)


# ---------------- EVALUATION ----------------

bug_tests = {
    test_id
    for bug in bugs
    for test_id in bug["test_ids"]
}

true_positives = len(flagged_ids & bug_tests)
false_positives = len(flagged_ids - bug_tests)
false_negatives = len(bug_tests - flagged_ids)

precision = (
    true_positives / (true_positives + false_positives)
    if true_positives + false_positives else 0
)

recall = (
    true_positives / (true_positives + false_negatives)
    if true_positives + false_negatives else 0
)

f1 = (
    2 * precision * recall / (precision + recall)
    if precision + recall else 0
)


# ---------------- DISPLAY RESULTS ----------------

print("\n========== PHASE 6 RESULTS ==========")

print(f"Contamination: {args.contamination}")
print(f"Baseline responses: {len(baseline)}")
print(f"Models trained: {len(models)}")
print(f"Flagged tests: {len(flagged)}")

print("\nFlagged test scores:")
print(flagged)

print("\nEvaluation metrics:")
print(f"Precision: {precision:.2f}")
print(f"Recall:    {recall:.2f}")
print(f"F1 Score:  {f1:.2f}")

print(
    f"\nTP={true_positives} "
    f"FP={false_positives} "
    f"FN={false_negatives}"
)

print(
    "\nFlagged tests not associated with Phase 5 findings:",
    sorted(flagged_ids - bug_tests)
)


# ---------------- SAVE RESULTS ----------------

output_file = f"data/anomalies_{args.contamination:.2f}.json"

report = {
    "contamination": args.contamination,
    "baseline_file": str(baseline_path),
    "baseline_responses": len(baseline),
    "models_trained": len(models),
    "flagged": flagged,
    "precision": precision,
    "recall": recall,
    "f1": f1,
    "true_positives": true_positives,
    "false_positives": false_positives,
    "false_negatives": false_negatives
}

with open(output_file, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2, default=str)

print(f"\nResults saved to: {output_file}")
print("\nPhase 6 completed successfully.")
