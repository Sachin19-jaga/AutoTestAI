
import json

from app.models import TestCase, TestResult
from app.agents.bug_detector import detect, GROUND_TYPE


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


spec = load("data/openapi.json")
cases = [TestCase.model_validate(c) for c in load("data/test_cases.json")]
results = [TestResult.model_validate(r) for r in load("data/test_results.json")]
truth = load("../demo_app/bugs.json")

subsets = {
    "rule-based": [r for r in results if r.source == "rule"],
    "LLM only": [r for r in results if r.source == "llm"],
    "combined": results,
}

for name, subset in subsets.items():
    ids = {r.test_id for r in subset}
    selected_cases = [c for c in cases if c.id in ids]

    bugs = detect(subset, selected_cases, spec)

    found = [
        t["id"] for t in truth
        if any(
            b.endpoint == f'{t["method"]} {t["path"]}'
            and GROUND_TYPE.get(b.kind) == t["type"]
            for b in bugs
        )
    ]

    missed = [t["id"] for t in truth if t["id"] not in found]

    print(
        f"{name:11} tests={len(subset):3} "
        f"bugs={len(bugs):2} "
        f"planted found={len(found):2}/{len(truth)} "
        f"missed={missed}"
    )
