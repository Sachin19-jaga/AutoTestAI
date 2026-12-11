
import json
import re

from app.llm import get_llm
from app.models import (
    Endpoint,
    EndpointRequirements,
    LLMOutput,
    Rule,
)


EXAMPLE = """Example input:
POST /cart
Description: Requires Bearer token. quantity must be at least 1.
Returns 404 if product does not exist.

Parameters: product_id (body, integer, required),
quantity (body, integer, required)

Example output:
{
  "requires_auth": true,
  "rules": [
    {
      "field": "quantity",
      "rule": "quantity must be at least 1",
      "expected_status": 422
    },
    {
      "field": "product_id",
      "rule": "product must exist",
      "expected_status": 404
    },
    {
      "field": null,
      "rule": "missing token is rejected",
      "expected_status": 401
    }
  ]
}"""


def format_params(ep: Endpoint) -> str:
    if not ep.params:
        return "none"

    return "; ".join(
        f"{p.name} ({p.location}, {p.type}, "
        f"{'required' if p.required else 'optional'}"
        f"{', ' + json.dumps(p.constraints) if p.constraints else ''})"
        for p in ep.params
    )


def build_prompt(ep: Endpoint) -> str:
    return (
        "You are an API testing analyst. "
        "Extract validation, authentication and business rules "
        "for the endpoint below.\n\n"

        "Return ONLY valid JSON with these keys:\n"
        "requires_auth: true or false\n"
        "rules: list of objects containing field, rule, expected_status\n\n"

        "Use these HTTP status codes:\n"
        "401 = authentication failure\n"
        "403 = forbidden\n"
        "404 = resource not found\n"
        "422 = invalid input\n"
        "400 = business rule violation\n\n"

        "Use field=null if the rule is not related to a field.\n\n"

        f"{EXAMPLE}\n\n"

        "Analyze this endpoint:\n"
        f"Method: {ep.method}\n"
        f"Path: {ep.path}\n"
        f"Summary: {ep.summary}\n"
        f"Description: {ep.description}\n"
        f"Parameters: {format_params(ep)}\n\n"

        "Return JSON only:"
    )


def rules_from_description(description: str) -> list[Rule]:
    """Extract HTTP status rules from API description."""

    rules = []

    for sentence in re.split(r"(?<=\.)\s+", description):
        codes = re.findall(r"\b([2345]\d\d)\b", sentence)

        for code in codes:
            rules.append(
                Rule(
                    rule=sentence.strip(),
                    expected_status=int(code),
                    source="spec"
                )
            )

    return rules


def analyze_endpoint(
    ep: Endpoint,
    max_retries: int = 3,
    use_llm: bool = True
) -> EndpointRequirements:

    print(f"\nAnalyzing {ep.method} {ep.path}")

    prompt = build_prompt(ep)

    llm_out = None
    last_error = ""

    # Call the LLM only when enabled.
    for attempt in range(1, (max_retries if use_llm else 0) + 1):
        full_prompt = prompt

        if last_error:
            full_prompt += (
                f"\n\nPrevious output was invalid: {last_error}\n"
                "Return corrected JSON only."
            )

        try:
            raw = get_llm(
                full_prompt,
                model="qwen2.5:3b",
                json_mode=True
            )

            llm_out = LLMOutput.model_validate(json.loads(raw))

            print("LLM analysis successful")
            break

        except Exception as e:
            last_error = str(e)[:300]

            print(
                f"Retry {attempt}/{max_retries}: "
                f"{last_error}"
            )

    # Extract rules from OpenAPI description.
    spec_rules = rules_from_description(ep.description)

    # Remove duplicate rules.
    seen = {
        (r.field, r.expected_status)
        for r in spec_rules
    }

    llm_rules = []

    if llm_out:
        llm_rules = [
            r for r in llm_out.rules
            if (r.field, r.expected_status) not in seen
        ]

    # Authentication determined by explicit API description.
    # Do not trust the LLM to decide authentication.
    requires_auth = (
        "bearer" in ep.description.lower()
    )

    return EndpointRequirements(
        method=ep.method,
        path=ep.path,
        requires_auth=requires_auth,
        params=ep.params,
        rules=spec_rules + llm_rules
    )


def analyze_all(
    endpoints: list[Endpoint],
    use_llm: bool = True
) -> list[EndpointRequirements]:

    results = []

    for ep in endpoints:
        result = analyze_endpoint(
            ep,
            use_llm=use_llm
        )

        results.append(result)

    return results
