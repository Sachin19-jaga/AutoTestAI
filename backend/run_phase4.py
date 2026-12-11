
import json
from pathlib import Path
from collections import Counter

from app.models import TestCase
from app.agents.executor import Executor


def main():
    print("\n========== PHASE 4: TEST EXECUTION ==========\n")

    input_path = Path("data/test_cases.json")
    output_path = Path("data/test_results.json")

    # Load generated test cases
    with open(input_path, "r", encoding="utf-8") as f:
        raw_cases = json.load(f)

    cases = [TestCase.model_validate(item) for item in raw_cases]

    print(f"Loaded {len(cases)} test cases")

    # Execute all test cases
    executor = Executor(base_url="http://localhost:9000")
    results = executor.run_all(cases)

    # Save execution results
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            [r.model_dump() for r in results],
            f,
            indent=2,
            default=str
        )

    # Summary
    passed = sum(1 for r in results if r.status_match)
    failed = len(results) - passed

    print("\n========== PHASE 4 SUMMARY ==========")
    print(f"Total executed : {len(results)}")
    print(f"Passed         : {passed}")
    print(f"Failed         : {failed}")

    print("\nResults by endpoint:")
    print(dict(Counter(r.endpoint for r in results)))

    print("\nSaved to:", output_path)
    print("\nPhase 4 completed!")


if __name__ == "__main__":
    main()
