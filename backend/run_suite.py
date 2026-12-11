
import argparse
import json

from app.models import TestCase
from app.agents.executor import Executor
from app.agents.bug_detector import detect, GROUND_TYPE

ap = argparse.ArgumentParser()
ap.add_argument("--cases", default="data/manual_cases.json")
ap.add_argument("--out", default="data/manual_results.json")
ap.add_argument("--base-url", default="http://localhost:9000")
args = ap.parse_args()


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


cases = [TestCase.model_validate(c) for c in load(args.cases)]

spec = load("data/openapi.json")
truth = load("../demo_app/bugs.json")

results = Executor(args.base_url).run_all(cases)

with open(args.out, "w", encoding="utf-8") as f:
    json.dump([r.model_dump() for r in results], f, indent=2)

bugs = detect(results, cases, spec)

found = [
    t["id"] for t in truth
    if any(
        b.endpoint == f"{t['method']} {t['path']}"
        and GROUND_TYPE.get(b.kind) == t["type"]
        for b in bugs
    )
]

print(f"\ntests={len(cases)} bugs={len(bugs)} planted found={len(found)}/{len(truth)}")
print("missed:", [t["id"] for t in truth if t["id"] not in found])
print(f"planted bugs found per test: {len(found) / len(cases):.2f}")
