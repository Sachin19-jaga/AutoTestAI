
import json
import os
import sys
from collections import Counter

from app.llm import get_llm
from app.models import EndpointRequirements
from app.openapi_parser import load_spec, parse_spec
from app.agents.test_generator import generate_all


def main():

    print("Starting Phase 3...")

    use_llm = "--no-llm" not in sys.argv

    # Read API specification
    spec = load_spec("http://localhost:9000/openapi.json")
    endpoints = parse_spec(spec)

    # Read Phase 2 requirements
    with open("data/requirements.json", encoding="utf-8") as f:
        requirements = [
            EndpointRequirements.model_validate(r)
            for r in json.load(f)
        ]

    print(f"Parsed {len(endpoints)} endpoints")

    # Connect Ollama
    llm = (
        lambda prompt: get_llm(prompt, json_mode=True)
    ) if use_llm else None

    if use_llm:
        print("LLM generation enabled")
    else:
        print("Rule-based generation only")

    # Generate test cases
    cases = generate_all(endpoints, requirements, llm)

    # Save output
    os.makedirs("data", exist_ok=True)

    output_path = "data/test_cases.json"

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            [c.model_dump() for c in cases],
            f,
            indent=2
        )

    # Summary
    print("\n========== PHASE 3 SUMMARY ==========")

    print(f"Total test cases: {len(cases)}")

    print("\nBy category:")
    print(dict(Counter(c.category for c in cases)))

    print("\nBy source:")
    print(dict(Counter(c.source for c in cases)))

    print("\nSaved to:", output_path)

    print("\nPhase 3 completed!")


if __name__ == "__main__":
    main()
