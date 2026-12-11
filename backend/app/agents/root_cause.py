
import json

from pydantic import BaseModel, Field

from app.models import Bug


TEMPLATES = {
    "auth_bypass": (
        "The endpoint does not verify the credentials or token "
        "before processing the request.",
        "Add an authentication check that validates the Bearer "
        "token and returns 401 when it is missing or invalid."
    ),

    "access_control_bypass": (
        "The handler returns the resource without checking "
        "that it belongs to the requesting user.",
        "Compare the resource owner with the authenticated user "
        "and return 403 when they differ."
    ),

    "missing_validation": (
        "Input constraints stated in the specification are "
        "not enforced by the request model or handler.",
        "Add the required constraints to the request model, "
        "such as ge=1, min_length or email format."
    ),

    "missing_business_rule": (
        "A business rule from the specification is not "
        "implemented in the handler.",
        "Check the business rule before processing and return "
        "400 when it is violated."
    ),

    "missing_existence_check": (
        "The handler does not check whether the referenced "
        "resource exists before using it.",
        "Look up the resource first and return 404 when it "
        "does not exist."
    ),

    "unhandled_error": (
        "The handler raises an unhandled exception for an "
        "unexpected input.",
        "Use safe lookups and return an appropriate 404 or "
        "422 response instead of allowing a 500 error."
    ),

    "wrong_status_code": (
        "The endpoint rejects the request but returns a "
        "different status code from the specification.",
        "Align the validation and error handling with the "
        "status codes documented in the specification."
    ),

    "schema_mismatch": (
        "The response contains a value whose type differs "
        "from the documented schema.",
        "Return fields using their declared types and enforce "
        "them with a response model."
    ),

    "invariant_violation": (
        "A calculated response field does not match the "
        "data from which it is derived.",
        "Recompute the value from the underlying data and "
        "add a unit test for the calculation."
    ),

    "slow_response": (
        "Some requests take much longer than normal, "
        "suggesting intermittent performance problems.",
        "Profile the endpoint, investigate blocking operations, "
        "and add performance tests."
    )
}


class Explanation(BaseModel):
    root_cause: str = Field(min_length=15)
    suggested_fix: str = Field(min_length=15)


EXAMPLE = """
Example input:
Endpoint: POST /cart
Problem: missing_validation - expected 422, got 201
Spec says: quantity must be at least 1
Request: {"auth": "valid",
          "request_body": {"product_id": 1, "quantity": 0}}
Response: {"message": "Added to cart"}

Example output:
{
  "root_cause": "The handler never checks that quantity is
  at least 1 before adding it to the cart.",
  "suggested_fix": "Declare quantity as Field(ge=1) in
  the request model so invalid values are rejected."
}
"""


def endpoint_text(spec: dict, endpoint: str) -> str:

    method, path = endpoint.split(" ", 1)

    operation = (
        spec.get("paths", {})
        .get(path, {})
        .get(method.lower(), {})
    )

    return (
        f"{operation.get('summary', '')}. "
        f"{operation.get('description', '')}"
    ).strip()


def build_prompt(bug: Bug, spec_text: str) -> str:

    evidence = bug.evidence

    request = {
        key: evidence[key]
        for key in (
            "auth",
            "request_body",
            "query",
            "path_params"
        )
        if evidence.get(key)
    }

    return (
        "You are a senior backend engineer. Explain the most "
        "likely root cause of this API bug and how to fix it. "
        "Use only the facts below. Do not invent code. "
        "Return ONLY valid JSON with keys 'root_cause' and "
        "'suggested_fix'. Write one or two sentences each.\n\n"

        f"{EXAMPLE}\n\n"

        "Now analyze this bug:\n"
        f"Endpoint: {bug.endpoint}\n"
        f"Problem: {bug.kind} - {evidence['detail']}\n"
        f"Spec says: {spec_text[:400]}\n"
        f"Request: {json.dumps(request, default=str)}\n"
        f"Response: {evidence['response_snippet']}\n\n"
        "Output:"
    )


def explain(
    bug: Bug,
    spec: dict,
    llm,
    retries: int = 3
) -> Bug:

    if llm is not None:

        prompt = build_prompt(
            bug,
            endpoint_text(spec, bug.endpoint)
        )

        error = ""

        for attempt in range(1, retries + 1):

            try:

                current_prompt = prompt

                if error:
                    current_prompt += (
                        f"\n\nPrevious answer invalid: {error}\n"
                        "Return corrected JSON only."
                    )

                # Correct integration with your app/llm.py
                # get_llm(prompt, model, json_mode) returns a string.
                response = llm(
                    current_prompt,
                    json_mode=True
                )

                explanation = Explanation.model_validate(
                    json.loads(response)
                )

                bug.root_cause = explanation.root_cause
                bug.suggested_fix = explanation.suggested_fix
                bug.explained_by = "llm"

                return bug

            except Exception as e:

                error = str(e)[:250]

                print(
                    f"Retry {attempt}/{retries} "
                    f"for {bug.bug_id}: {error[:100]}"
                )

    # Fallback if the LLM is unavailable or returns invalid output
    bug.root_cause, bug.suggested_fix = TEMPLATES[bug.kind]
    bug.explained_by = "template"

    return bug


def explain_all(
    bugs: list[Bug],
    spec: dict,
    llm
) -> list[Bug]:

    for bug in bugs:

        print(
            f"Explaining {bug.bug_id} "
            f"{bug.endpoint} ({bug.kind})"
        )

        explain(bug, spec, llm)

    return bugs
