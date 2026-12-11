
import argparse
import json
import os
from collections import Counter

from app.llm import get_llm
from app.models import TestCase, TestResult
from app.openapi_parser import load_spec
from app.agents.bug_detector import detect, GROUND_TYPE
from app.agents.root_cause import explain_all


ap = argparse.ArgumentParser()

ap.add_argument(
    "--results",
    default="data/test_results.json"
)

ap.add_argument(
    "--cases",
    default="data/test_cases.json"
)

ap.add_argument(
    "--spec-url",
    default="http://localhost:9000/openapi.json"
)

ap.add_argument(
    "--truth",
    default="../demo_app/bugs.json"
)

ap.add_argument(
    "--out",
    default="data/detected_bugs.json"
)

ap.add_argument(
    "--no-llm",
    action="store_true"
)

args = ap.parse_args()


def get_spec(url, cache="data/openapi.json"):

    try:

        spec = load_spec(url)

        with open(cache, "w", encoding="utf-8") as f:
            json.dump(spec, f)

        return spec

    except Exception as e:

        print(
            f"Could not reach {url} ({e}); "
            "using cached spec"
        )

        return load_spec(cache)


# Load OpenAPI specification
spec = get_spec(args.spec_url)


# Load test results
with open(args.results, encoding="utf-8") as f:

    results = [
        TestResult.model_validate(item)
        for item in json.load(f)
    ]


# Load test cases
with open(args.cases, encoding="utf-8") as f:

    cases = [
        TestCase.model_validate(item)
        for item in json.load(f)
    ]


# Detect bugs
bugs = detect(results, cases, spec)

print(
    f"Detected {len(bugs)} bugs "
    f"from {len(results)} results\n"
)


# IMPORTANT:
# Pass the get_llm FUNCTION itself.
# root_cause.py calls it with the actual prompt.
llm = None if args.no_llm else get_llm


# Generate root-cause explanations
bugs = explain_all(bugs, spec, llm)


# Save detected bugs
output_dir = os.path.dirname(args.out)

if output_dir:
    os.makedirs(output_dir, exist_ok=True)

with open(args.out, "w", encoding="utf-8") as f:

    json.dump(
        [bug.model_dump() for bug in bugs],
        f,
        indent=2
    )


# Display detected bugs
print("\n--- Detected bugs ---")

for bug in bugs:

    print(
        f"{bug.bug_id} "
        f"{bug.severity:8} "
        f"{bug.kind:24} "
        f"{bug.endpoint:26} "
        f"tests={len(bug.test_ids):2} "
        f"found_by={'+'.join(bug.sources)}"
    )


print(
    "\nFound by:",
    dict(
        Counter(
            "+".join(bug.sources)
            for bug in bugs
        )
    )
)

print(
    "Explained by:",
    dict(
        Counter(
            bug.explained_by
            for bug in bugs
        )
    )
)


# Compare against planted bugs
if os.path.exists(args.truth):

    with open(args.truth, encoding="utf-8") as f:
        truth = json.load(f)

    print("\n--- Planted bug coverage ---")

    covered = 0

    for planted in truth:

        endpoint = (
            f"{planted['method']} "
            f"{planted['path']}"
        )

        hits = [
            bug.bug_id
            for bug in bugs
            if (
                bug.endpoint == endpoint
                and GROUND_TYPE.get(bug.kind)
                == planted["type"]
            )
        ]

        if hits:
            covered += 1

        print(
            f"{planted['id']} "
            f"{endpoint:28} "
            f"{planted['type']:15} "
            f"{'FOUND ' + ','.join(hits) if hits else 'MISSED'}"
        )

    print(f"\nCovered {covered} of {len(truth)}")

    keys = {
        (
            f"{planted['method']} {planted['path']}",
            planted["type"]
        )
        for planted in truth
    }

    extras = [
        bug for bug in bugs
        if (
            bug.endpoint,
            GROUND_TYPE.get(bug.kind)
        ) not in keys
    ]

    print(
        "Detected bugs with no planted match:",
        [bug.bug_id for bug in extras]
    )


print(f"\nSaved to {args.out}")
