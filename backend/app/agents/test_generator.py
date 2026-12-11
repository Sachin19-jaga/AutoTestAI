
import json
import re

from app.models import Endpoint, EndpointRequirements, LLMCases, TestCase


# Sample data for the Demo Shop API
SEED = {
    "email": "user@test.com",
    "password": "pass1234",
    "product_id": 1,
    "quantity": 1,
    "limit": 5
}

PATH_SEEDS = {
    "product_id": [1, 2, 3],
    "order_id": ["{{order_id}}"]
}

SETUP_HINTS = {
    ("POST", "/orders"): ["fill_cart"],
    ("DELETE", "/cart/{product_id}"): ["fill_cart"],
    ("GET", "/orders/{order_id}"): ["create_order"]
}

TYPE_DEFAULTS = {
    "string": "test",
    "integer": 1,
    "number": 1.0,
    "boolean": True
}

BAD_ID = {
    "integer": 99999,
    "string": "nonexistent"
}


# Reject empty path parameter values
def _has_empty(d: dict) -> bool:
    return any(
        v is None or (isinstance(v, str) and not v.strip())
        for v in d.values()
    )


def _valid(p):
    return SEED.get(p.name, TYPE_DEFAULTS.get(p.type, "test"))


def _defaults(ep: Endpoint):
    path_params = {
        p.name: PATH_SEEDS.get(p.name, [_valid(p)])[0]
        for p in ep.params if p.location == "path"
    }

    query = {
        p.name: _valid(p)
        for p in ep.params
        if p.location == "query" and
        (p.required or p.name in SEED)
    }

    body_p = [p for p in ep.params if p.location == "body"]

    body = {p.name: _valid(p) for p in body_p} if body_p else None

    return path_params, query, body


# --------------------------------------------------
# RULE-BASED GENERATOR
# --------------------------------------------------

def rule_based(ep: Endpoint, req: EndpointRequirements) -> list[TestCase]:

    cases = []

    path_p = [p for p in ep.params if p.location == "path"]
    query_p = [p for p in ep.params if p.location == "query"]
    body_p = [p for p in ep.params if p.location == "body"]

    pp0, q0, b0 = _defaults(ep)

    auth0 = "valid" if req.requires_auth else "none"
    setup0 = SETUP_HINTS.get((ep.method, ep.path), [])

    ok = next(
        (int(c) for c in ep.response_codes if c.startswith("2")),
        200
    )

    statuses = {r.expected_status for r in req.rules}
    desc = ep.description

    def add(name, category, expected, **kw):
        cases.append(
            TestCase(
                endpoint=f"{ep.method} {ep.path}",
                method=ep.method,
                path=ep.path,
                name=name,
                category=category,
                expected_status=expected,
                auth=kw.get("auth", auth0),
                path_params=kw.get("path_params", pp0),
                query=kw.get("query", q0),
                body=kw.get("body", b0),
                setup=kw.get("setup", setup0)
            )
        )

    # Happy path
    if path_p:
        first = path_p[0].name

        for v in PATH_SEEDS.get(first, [pp0[first]]):
            add(
                f"valid request ({first}={v})",
                "happy",
                ok,
                path_params={**pp0, first: v}
            )
    else:
        add("valid request", "happy", ok)

    # Body field checks
    for p in body_p:

        if p.required:
            add(
                f"missing {p.name}",
                "missing_field",
                422,
                body={k: v for k, v in b0.items() if k != p.name}
            )

        bad = "abc" if p.type in ("integer", "number") else 12345

        add(
            f"{p.name} wrong type",
            "wrong_type",
            422,
            body={**b0, p.name: bad}
        )

        if p.type == "string":

            add(
                f"empty {p.name}",
                "empty",
                422,
                body={**b0, p.name: ""}
            )

            m = re.search(
                rf"{re.escape(p.name)}[^.]*at least (\d+) char",
                desc,
                re.I
            )

            if m:
                n = int(m.group(1))

                add(
                    f"{p.name} shorter than {n}",
                    "boundary",
                    422,
                    body={**b0, p.name: "a" * (n - 1)}
                )

            if p.name == "email" or p.constraints.get("format") == "email":
                add(
                    f"{p.name} invalid format",
                    "validation",
                    422,
                    body={**b0, p.name: "not-an-email"}
                )

    # Query type checks
    for p in query_p:

        if p.type in ("integer", "number"):
            add(
                f"{p.name} wrong type",
                "wrong_type",
                422,
                query={**q0, p.name: "abc"}
            )

    # Boundary checks
    if re.search(r"at least|positive|minimum|greater than", desc, re.I):

        for p in body_p + query_p:

            if p.type == "integer" and not p.name.endswith("_id"):

                for v in (0, -1):

                    kw = (
                        {"body": {**b0, p.name: v}}
                        if p.location == "body"
                        else {"query": {**q0, p.name: v}}
                    )

                    add(
                        f"{p.name}={v}",
                        "boundary",
                        422,
                        **kw
                    )

    # Authentication checks
    if req.requires_auth:

        add("no token", "auth", 401, auth="none")
        add("invalid token", "auth", 401, auth="invalid")

    # Not found checks
    if 404 in statuses or "404" in ep.response_codes:

        for p in path_p:
            add(
                f"nonexistent {p.name}",
                "not_found",
                404,
                path_params={
                    **pp0,
                    p.name: BAD_ID.get(p.type, 99999)
                }
            )

        for p in body_p:

            if p.name.endswith("_id"):
                add(
                    f"nonexistent {p.name}",
                    "not_found",
                    404,
                    body={
                        **b0,
                        p.name: BAD_ID.get(p.type, 99999)
                    }
                )

    # Business rules from API specification
    for r in req.rules:

        if r.source != "spec":
            continue

        t = r.rule.lower()

        if r.expected_status == 400 and "exceed" in t:

            for p in body_p:

                if p.type == "integer" and p.name in t:
                    add(
                        f"{p.name} above allowed maximum",
                        "business",
                        400,
                        body={**b0, p.name: 999999}
                    )

        elif r.expected_status == 400 and "empty" in t:

            add(
                "empty cart",
                "business",
                400,
                setup=["empty_cart"]
            )

        elif r.expected_status == 403:

            add(
                "other user's resource",
                "forbidden",
                403,
                auth="other_user"
            )

        elif r.expected_status == 401 and "credential" in t:

            for p in body_p:

                if p.name in ("password", "pwd", "pass"):
                    add(
                        f"wrong {p.name}",
                        "auth",
                        401,
                        body={**b0, p.name: "WrongPass999"}
                    )

                if p.name == "email":
                    add(
                        "unknown email",
                        "auth",
                        401,
                        body={**b0, "email": "nobody@test.com"}
                    )

    return cases


# --------------------------------------------------
# LLM GENERATOR
# --------------------------------------------------

LLM_EXAMPLE = """
Example endpoint: POST /cart
Body: product_id integer, quantity integer

Example output:
{
    "cases": [
        {
            "name": "very large quantity",
            "auth": "valid",
            "body": {
                "product_id": 1,
                "quantity": 2147483647
            },
            "expected_status": 400
        },
        {
            "name": "float quantity",
            "auth": "valid",
            "body": {
                "product_id": 1,
                "quantity": 1.5
            },
            "expected_status": 422
        }
    ]
}
"""


def llm_cases(
    ep: Endpoint,
    req: EndpointRequirements,
    llm,
    max_retries: int = 3
) -> list[TestCase]:

    pp0, q0, b0 = _defaults(ep)

    allowed_body = set(b0 or {})
    allowed_path = set(pp0)

    allowed_query = {
        p.name for p in ep.params if p.location == "query"
    }

    rules = "; ".join(
        f"{r.rule} -> {r.expected_status}"
        for r in req.rules[:6]
    ) or "none"

    params = "; ".join(
        f"{p.name} ({p.location}, {p.type})"
        for p in ep.params
    ) or "none"

    prompt = (
        "You are an API tester. Suggest up to 3 extra EDGE test cases "
        "for the endpoint. Do not repeat simple missing/empty/wrong-type "
        "tests. Return ONLY JSON: "
        "{\"cases\": [...]} where each case has 'name', 'auth' "
        "(valid|none|invalid|other_user), optional 'path_params', "
        "'query', 'body', and 'expected_status' (integer). "
        "Use only the listed parameter names.\n\n"
        f"{LLM_EXAMPLE}\n\n"
        f"Now this endpoint:\n{ep.method} {ep.path}\n"
        f"Description: {ep.description}\n"
        f"Parameters: {params}\n"
        f"Known rules: {rules}\n\nOutput:"
    )

    err = ""

    for attempt in range(1, max_retries + 1):

        try:
            p = prompt if not err else (
                prompt +
                f"\n\nPrevious answer invalid: {err}\n"
                "Return corrected JSON only."
            )

            raw = llm(p)
            parsed = LLMCases.model_validate(json.loads(raw))
            break

        except Exception as e:
            err = str(e)[:300]

            print(
                f"  retry {attempt}/{max_retries} "
                f"for {ep.method} {ep.path}: {err[:70]}"
            )

    else:
        return []

    out = []

    for c in parsed.cases[:3]:

        # Reject empty path values such as product_id=""
        if _has_empty(c.path_params):
            print(f"  Skipping LLM case with empty path parameter: {c.name}")
            continue

        if c.body and not set(c.body) <= allowed_body:
            continue

        if not set(c.path_params) <= allowed_path:
            continue

        if not set(c.query) <= allowed_query:
            continue

        out.append(
            TestCase(
                endpoint=f"{ep.method} {ep.path}",
                method=ep.method,
                path=ep.path,
                name=c.name,
                category="llm_edge",
                auth=c.auth,
                path_params={**pp0, **c.path_params},
                query={**q0, **c.query},
                body=(
                    None if b0 is None
                    else {**b0, **(c.body or {})}
                ),
                setup=SETUP_HINTS.get((ep.method, ep.path), []),
                expected_status=c.expected_status,
                source="llm"
            )
        )

    return out


# --------------------------------------------------
# DEDUPLICATION AND MAIN GENERATOR
# --------------------------------------------------

def _dedupe(cases):

    seen = set()
    out = []

    for c in cases:

        key = json.dumps(
            [
                c.method,
                c.path,
                c.auth,
                c.path_params,
                c.query,
                c.body,
                c.setup
            ],
            sort_keys=True,
            default=str
        )

        if key not in seen:
            seen.add(key)
            out.append(c)

    return out


def generate_all(endpoints, requirements, llm=None) -> list[TestCase]:

    req_by_key = {
        (r.method, r.path): r for r in requirements
    }

    all_cases = []

    for ep in endpoints:

        req = req_by_key.get((ep.method, ep.path))

        if not req:
            continue

        cases = rule_based(ep, req)

        n_rule = len(cases)

        if llm:
            cases += llm_cases(ep, req, llm)

        print(
            f"{ep.method:6} {ep.path:25} "
            f"rule={n_rule:2} llm={len(cases) - n_rule}"
        )

        all_cases += cases

    all_cases = _dedupe(all_cases)

    for i, c in enumerate(all_cases, 1):
        c.id = f"T{i:03}"

    return all_cases
