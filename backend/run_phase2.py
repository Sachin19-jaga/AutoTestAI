
import json
import os

from app.openapi_parser import load_spec, parse_spec
from app.agents.requirement_analyzer import analyze_all


SPEC_URL = "http://localhost:9000/openapi.json"


def main():

    print("Starting Phase 2...")

    # Step 1: Load OpenAPI specification
    spec = load_spec(SPEC_URL)

    # Step 2: Parse API endpoints
    endpoints = parse_spec(spec)

    print(f"\nParsed {len(endpoints)} endpoints")

    # Step 3: Analyze requirements using Ollama
    requirements = analyze_all(endpoints)

    # Step 4: Save results
    os.makedirs("data", exist_ok=True)

    output_path = "data/requirements.json"

    with open(output_path, "w", encoding="utf-8") as f:

        json.dump(
            [r.model_dump() for r in requirements],
            f,
            indent=2
        )

    # Step 5: Display summary
    print("\n========== PHASE 2 SUMMARY ==========")

    for r in requirements:

        print(
            f"{r.method:6} "
            f"{r.path:30} "
            f"auth={str(r.requires_auth):5} "
            f"rules={len(r.rules)}"
        )

    print("\nSaved to:", output_path)

    print("\nPhase 2 completed!")


if __name__ == "__main__":
    main()
