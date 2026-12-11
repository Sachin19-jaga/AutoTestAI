
import json
import re

from app.models import (
    Endpoint,
    EndpointRequirements,
    LLMCases,
    TestCase,
)


# Demo Shop-specific setup workflows.
# These are retained only for the existing Demo Shop API.
SETUP_HINTS = {
    ("POST", "/orders"): ["fill_cart"],
    ("DELETE", "/cart/{product_id}"): ["fill_cart"],
    ("GET", "/orders/{order_id}"): ["create_order"],
}

# Familiar test values for Demo Shop compatibility.
SEED = {
    "email": "user@test.com",
    "password": "pass1234",
    "product_id": 1,
    "quantity": 1,
    "limit": 5,
}

PATH_SEEDS = {
    "product_id": [1, 2, 3],
    "order_id": ["{{order_id}}"],
}

TYPE_DEFAULTS = {
    "string": "test",
    "integer": 1,
    "number": 1.0,
    "boolean": True,
    "array": [],
    "object": {},
}

BAD_ID = {
    "integer": 99999,
    "number": 99999,
    "string": "nonexistent",
}


def _has_empty(values: dict) -> bool:
    return any(
        value is None
        or (isinstance(value, str) and not value.strip())
        for value in values.values()
    )


def _valid_value(param):
    """Create a valid example value from OpenAPI constraints."""

    constraints = param.constraints or {}

    if "default" in constraints:
        return constraints["default"]

    if "enum" in constraints and constraints["enum"]:
        return constraints["enum"][0]

    if param.name in SEED:
        return SEED[param.name]

    value_type = param.type

    if value_type == "string":
        fmt = constraints.get("format")

        if fmt == "email":
            value = "test@example.com"
        elif fmt == "date":
            value = "2026-01-15"
        elif fmt == "date-time":
            value = "2026-01-15T10:30:00Z"
        elif fmt == "uuid":
            value = "123e4567-e89b-12d3-a456-426614174000"
        else:
            value = "test"

        minimum = constraints.get("minLength", 0)

        if len(value) < minimum:
            value = value + ("x" * (minimum - len(value)))

        return value

    if value_type in ("integer", "number"):
        minimum = constraints.get("minimum")

        if minimum is not None:
            value = minimum

            if constraints.get("exclusiveMinimum"):
                value = minimum + 1

            return int(value) if value_type == "integer" else float(value)

        return TYPE_DEFAULTS[value_type]

    if value_type == "boolean":
        return True

    if value_type == "array":
        return []

    if value_type == "object":
        return {}

    return "test"


def _defaults(endpoint: Endpoint):
    """Build valid path, query and body data."""

    path_params = {}
    query = {}
    body = {}

    for param in endpoint.params:
        value = _valid_value(param)

        if param.location == "path":
            seeds = PATH_SEEDS.get(param.name)

            path_params[param.name] = (
                seeds[0] if seeds else value
            )

        elif param.location == "query":
            if param.required or param.name in SEED:
                query[param.name] = value

        elif param.location == "body":
            body[param.name] = value

    return path_params, query, body or None


def _success_status(endpoint: Endpoint) -> int:
    """Choose a documented success response."""

    for code in endpoint.response_codes:
        try:
            status = int(code)
        except (TypeError, ValueError):
            continue

        if 200 <= status < 300:
            return status

    return 200


def _invalid_status(endpoint: Endpoint) -> int:
    """Choose a likely validation response."""

    codes = set(endpoint.response_codes)

    if "422" in codes:
        return 422

    if "400" in codes:
        return 400

    # Common framework validation response.
    return 422


def _wrong_value(param):
    """Return a value with the wrong JSON type."""

    if param.type == "string":
        return 12345

    if param.type in ("integer", "number"):
        return "invalid-number"

    if param.type == "boolean":
        return "not-a-boolean"

    if param.type == "array":
        return "not-an-array"

    if param.type == "object":
        return "not-an-object"

    return None


def _add_case(
    cases,
    endpoint,
    name,
    category,
    expected,
    path_params,
    query,
    body,
    auth,
    setup,
    source="rule",
):
    cases.append(
        TestCase(
            endpoint=f"{endpoint.method} {endpoint.path}",
            method=endpoint.method,
            path=endpoint.path,
            name=name,
            category=category,
            expected_status=expected,
            auth=auth,
            path_params=dict(path_params or {}),
            query=dict(query or {}),
            body=body,
            setup=list(setup or []),
            source=source,
        )
    )


# --------------------------------------------------
# RULE-BASED GENERATOR
# --------------------------------------------------

def rule_based(
    endpoint: Endpoint,
    requirements: EndpointRequirements,
) -> list[TestCase]:

    cases = []

    path_params, query, body = _defaults(endpoint)

    path_fields = [
        p for p in endpoint.params
        if p.location == "path"
    ]

    query_fields = [
        p for p in endpoint.params
        if p.location == "query"
    ]

    body_fields = [
        p for p in endpoint.params
        if p.location == "body"
    ]

    auth = "valid" if requirements.requires_auth else "none"
    setup = SETUP_HINTS.get(
        (endpoint.method, endpoint.path),
        []
    )

    success = _success_status(endpoint)
    invalid = _invalid_status(endpoint)

    def add(name, category, expected, **kwargs):
        _add_case(
            cases,
            endpoint,
            name,
            category,
            expected,
            kwargs.get("path_params", path_params),
            kwargs.get("query", query),
            kwargs.get("body", body),
            kwargs.get("auth", auth),
            kwargs.get("setup", setup),
        )

    # 1. Valid request
    if path_fields:
        first = path_fields[0]

        values = PATH_SEEDS.get(
            first.name,
            [path_params[first.name]]
        )

        for value in values:
            add(
                f"valid request with {first.name}={value}",
                "happy",
                success,
                path_params={
                    **path_params,
                    first.name: value,
                },
            )
    else:
        add(
            "valid request",
            "happy",
            success,
        )

    # 2. Required body fields
    for param in body_fields:

        if param.required and body:
            add(
                f"missing required field {param.name}",
                "missing_field",
                invalid,
                body={
                    key: value
                    for key, value in body.items()
                    if key != param.name
                },
            )

        # Wrong JSON data type
        bad_value = _wrong_value(param)

        if bad_value is not None and body is not None:
            add(
                f"wrong type for {param.name}",
                "wrong_type",
                invalid,
                body={
                    **body,
                    param.name: bad_value,
                },
            )

        # String boundary checks
        if param.type == "string":

            constraints = param.constraints or {}

            if constraints.get("minLength", 0) > 0:
                minimum = constraints["minLength"]

                add(
                    f"{param.name} below minimum length",
                    "boundary",
                    invalid,
                    body={
                        **body,
                        param.name: "a" * max(0, minimum - 1),
                    },
                )

            if constraints.get("format") == "email":
                add(
                    f"invalid email format for {param.name}",
                    "validation",
                    invalid,
                    body={
                        **body,
                        param.name: "not-an-email",
                    },
                )

    # 3. Query parameter validation
    for param in query_fields:

        bad_value = _wrong_value(param)

        if bad_value is not None:
            add(
                f"wrong query type for {param.name}",
                "wrong_type",
                invalid,
                query={
                    **query,
                    param.name: bad_value,
                },
            )

        constraints = param.constraints or {}

        if param.type in ("integer", "number"):

            if "minimum" in constraints:
                minimum = constraints["minimum"]

                add(
                    f"{param.name} below minimum",
                    "boundary",
                    invalid,
                    query={
                        **query,
                        param.name: minimum - 1,
                    },
                )

            elif param.name not in ("product_id", "order_id"):
                add(
                    f"negative {param.name}",
                    "boundary",
                    invalid,
                    query={
                        **query,
                        param.name: -1,
                    },
                )

    # 4. Numeric body boundaries
    for param in body_fields:

        if param.type not in ("integer", "number"):
            continue

        constraints = param.constraints or {}

        if "minimum" in constraints:
            value = constraints["minimum"] - 1

            add(
                f"{param.name} below minimum",
                "boundary",
                invalid,
                body={
                    **body,
                    param.name: value,
                },
            )

        elif param.name not in ("product_id", "order_id"):
            add(
                f"negative {param.name}",
                "boundary",
                invalid,
                body={
                    **body,
                    param.name: -1,
                },
            )

        if "maximum" in constraints:
            value = constraints["maximum"] + 1

            add(
                f"{param.name} above maximum",
                "boundary",
                invalid,
                body={
                    **body,
                    param.name: value,
                },
            )

    # 5. Authentication tests
    # These require the Executor to provide appropriate credentials.
    if requirements.requires_auth:
        add(
            "request without authentication",
            "auth",
            401,
            auth="none",
        )

        add(
            "request with invalid authentication",
            "auth",
            401,
            auth="invalid",
        )

    # 6. Nonexistent path resource
    if "404" in endpoint.response_codes:

        for param in path_fields:
            add(
                f"nonexistent {param.name}",
                "not_found",
                404,
                path_params={
                    **path_params,
                    param.name: BAD_ID.get(
                        param.type,
                        "nonexistent",
                    ),
                },
            )

    return cases


# --------------------------------------------------
# LLM GENERATOR
# --------------------------------------------------

def llm_cases(
    endpoint: Endpoint,
    requirements: EndpointRequirements,
    llm,
    max_retries: int = 3,
) -> list[TestCase]:

    path_params, query, body = _defaults(endpoint)

    allowed_body = set(body or {})
    allowed_path = set(path_params)

    allowed_query = {
        p.name
        for p in endpoint.params
        if p.location == "query"
    }

    parameter_info = "; ".join(
        f"{p.name} ({p.location}, {p.type}, "
        f"required={p.required}, constraints={p.constraints})"
        for p in endpoint.params
    ) or "No parameters"

    rules = "; ".join(
        f"{r.rule} -> expected HTTP {r.expected_status}"
        for r in requirements.rules[:8]
    ) or "No additional rules"

    prompt = (
        "You are an expert API testing engineer.\n"
        "Generate up to 3 additional useful edge test cases "
        "for this API endpoint.\n"
        "Do not assume any particular application, login route, "
        "cart, order, product or database structure.\n"
        "Use only the parameter names provided below.\n"
        "Do not invent authentication credentials.\n"
        "Return JSON only in this format:\n"
        '{"cases":[{"name":"case name",'
        '"auth":"valid","path_params":{},'
        '"query":{},"body":null,'
        '"expected_status":400}]}\n\n'
        f"Endpoint: {endpoint.method} {endpoint.path}\n"
        f"Summary: {endpoint.summary}\n"
        f"Description: {endpoint.description}\n"
        f"Parameters: {parameter_info}\n"
        f"Known requirements: {rules}\n"
        f"Valid path values: {json.dumps(path_params)}\n"
        f"Valid query values: {json.dumps(query)}\n"
        f"Valid body values: {json.dumps(body)}\n"
    )

    error = ""
    parsed = None

    for attempt in range(1, max_retries + 1):

        try:
            current_prompt = prompt

            if error:
                current_prompt += (
                    f"\nPrevious answer invalid: {error}\n"
                    "Return corrected JSON only."
                )

            raw = llm(current_prompt)

            parsed = LLMCases.model_validate(
                json.loads(raw)
            )

            break

        except Exception as exc:
            error = str(exc)[:300]

            print(
                f"  LLM retry {attempt}/{max_retries} "
                f"for {endpoint.method} {endpoint.path}: "
                f"{error[:100]}"
            )

    if parsed is None:
        return []

    output = []

    for case in parsed.cases[:3]:

        if _has_empty(case.path_params):
            continue

        if not set(case.body or {}) <= allowed_body:
            continue

        if not set(case.path_params) <= allowed_path:
            continue

        if not set(case.query) <= allowed_query:
            continue

        merged_body = (
            None
            if body is None
            else {**body, **(case.body or {})}
        )

        output.append(
            TestCase(
                endpoint=f"{endpoint.method} {endpoint.path}",
                method=endpoint.method,
                path=endpoint.path,
                name=case.name,
                category="llm_edge",
                auth=case.auth,
                path_params={
                    **path_params,
                    **case.path_params,
                },
                query={
                    **query,
                    **case.query,
                },
                body=merged_body,
                setup=SETUP_HINTS.get(
                    (endpoint.method, endpoint.path),
                    [],
                ),
                expected_status=case.expected_status,
                source="llm",
            )
        )

    return output


# --------------------------------------------------
# DEDUPLICATION
# --------------------------------------------------

def _dedupe(cases):

    seen = set()
    output = []

    for case in cases:

        key = json.dumps(
            [
                case.method,
                case.path,
                case.auth,
                case.path_params,
                case.query,
                case.body,
                case.setup,
            ],
            sort_keys=True,
            default=str,
        )

        if key not in seen:
            seen.add(key)
            output.append(case)

    return output


# --------------------------------------------------
# MAIN GENERATOR
# --------------------------------------------------

def generate_all(
    endpoints,
    requirements,
    llm=None,
) -> list[TestCase]:

    requirements_by_key = {
        (req.method, req.path): req
        for req in requirements
    }

    all_cases = []

    for endpoint in endpoints:

        req = requirements_by_key.get(
            (endpoint.method, endpoint.path)
        )

        if not req:
            continue

        rule_cases = rule_based(endpoint, req)

        llm_generated = []

        if llm:
            llm_generated = llm_cases(
                endpoint,
                req,
                llm,
            )

        print(
            f"{endpoint.method:6} {endpoint.path:30} "
            f"rule={len(rule_cases):2} "
            f"llm={len(llm_generated):2}"
        )

        all_cases.extend(rule_cases)
        all_cases.extend(llm_generated)

    all_cases = _dedupe(all_cases)

    for index, case in enumerate(all_cases, 1):
        case.id = f"T{index:03}"

    print(f"\nTotal generated test cases: {len(all_cases)}")

    return all_cases
