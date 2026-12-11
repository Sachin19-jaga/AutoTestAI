
import json
from collections import defaultdict

from jsonschema import Draft202012Validator

from app.models import Bug, TestCase, TestResult

SLOW_MS = 1500

CATALOG = {
    "1": 55000.0,
    "2": 20000.0,
    "3": 1500.0
}

SEVERITY = {
    "auth_bypass": "critical",
    "access_control_bypass": "critical",
    "invariant_violation": "high",
    "missing_business_rule": "high",
    "missing_validation": "medium",
    "unhandled_error": "medium",
    "missing_existence_check": "medium",
    "schema_mismatch": "medium",
    "slow_response": "medium",
    "wrong_status_code": "low"
}

SEV_ORDER = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3
}

GROUND_TYPE = {
    "auth_bypass": "auth",
    "access_control_bypass": "security",
    "missing_validation": "validation",
    "wrong_status_code": "validation",
    "missing_business_rule": "business_logic",
    "invariant_violation": "business_logic",
    "missing_existence_check": "error_handling",
    "unhandled_error": "error_handling",
    "schema_mismatch": "schema",
    "slow_response": "performance"
}

TITLES = {
    "auth_bypass":
        "Authentication not enforced when {fields} varies "
        "(expected {exp}, got {act})",

    "access_control_bypass":
        "Access control not enforced when {fields} varies "
        "(expected {exp}, got {act})",

    "missing_validation":
        "Invalid input accepted for {fields} "
        "(expected {exp}, got {act})",

    "missing_business_rule":
        "Business rule not enforced for {fields} "
        "(expected {exp}, got {act})",

    "missing_existence_check":
        "Missing existence check for {fields} "
        "(expected {exp}, got {act})",

    "unhandled_error":
        "Server error {act} instead of {exp} "
        "when {fields} varies",

    "wrong_status_code":
        "Wrong status code for {fields}: "
        "expected {exp}, got {act}",

    "schema_mismatch":
        "Response does not match the documented schema: {detail}",

    "invariant_violation":
        "Inconsistent response data: {detail}",

    "slow_response":
        "Intermittent slow responses: {detail}"
}

VALUE_KINDS = {
    "slow_response",
    "schema_mismatch",
    "invariant_violation"
}


# ---------------- STATUS CHECK ----------------

def classify_status(expected, actual):

    if actual is None or expected == actual:
        return None

    if actual >= 500:
        return "unhandled_error"

    ok = 200 <= actual < 300

    if ok and expected == 401:
        return "auth_bypass"

    if ok and expected == 403:
        return "access_control_bypass"

    if ok and expected == 404:
        return "missing_existence_check"

    if ok and expected == 422:
        return "missing_validation"

    if ok and expected == 400:
        return "missing_business_rule"

    return "wrong_status_code"


# ---------------- SCHEMA CHECK ----------------

def deref(spec, node):

    if isinstance(node, dict):

        if "$ref" in node:
            target = spec

            for part in node["$ref"].lstrip("#/").split("/"):
                target = target[part]

            return deref(spec, target)

        return {
            k: deref(spec, v)
            for k, v in node.items()
        }

    if isinstance(node, list):
        return [deref(spec, v) for v in node]

    return node


def response_schema(spec, method, path, status):

    op = (
        spec.get("paths", {})
        .get(path, {})
        .get(method.lower(), {})
    )

    content = (
        op.get("responses", {})
        .get(str(status), {})
        .get("content", {})
    )

    schema = (
        content.get("application/json", {})
        .get("schema")
    )

    return deref(spec, schema) if schema else None


def schema_problem(spec, result):

    method, path = result.endpoint.split(" ", 1)

    schema = response_schema(
        spec,
        method,
        path,
        result.actual_status
    )

    if not schema or result.response_body is None:
        return None

    validator = Draft202012Validator(schema)

    error = next(
        iter(validator.iter_errors(result.response_body)),
        None
    )

    if error is None:
        return None

    where = ".".join(
        str(p) for p in error.absolute_path
    ) or "body"

    return f"{where}: {error.message}"


# ---------------- INVARIANT CHECK ----------------

def invariant_problem(result):

    if (
        result.endpoint != "POST /orders"
        or not isinstance(result.response_body, dict)
    ):
        return None

    items = result.response_body.get("items")
    total = result.response_body.get("total")

    if not isinstance(items, dict) or total is None:
        return None

    expected = sum(
        CATALOG.get(str(pid), 0.0) * qty
        for pid, qty in items.items()
    )

    if abs(total - expected) > 0.01:
        return (
            f"order total is {total} "
            f"but the items are worth {expected}"
        )

    return None


# ---------------- VARIED FIELDS ----------------

def varied_fields(case, base):

    if base is None:
        return []

    out = []

    if case.auth != base.auth:
        out.append("auth")

    if case.setup != base.setup:
        out.append("setup")

    for label, a, b in (
        ("body", case.body, base.body),
        ("query", case.query, base.query),
        ("path", case.path_params, base.path_params)
    ):

        a = a or {}
        b = b or {}

        for key in sorted(set(a) | set(b)):

            if a.get(key, "<missing>") != b.get(
                key, "<missing>"
            ):
                out.append(f"{label}.{key}")

    return out


# ---------------- DETECTION AND GROUPING ----------------

def detect(
    results: list[TestResult],
    cases: list[TestCase],
    spec: dict
) -> list[Bug]:

    case_by_id = {
        case.id: case for case in cases
    }

    baseline = {}

    for case in cases:

        if case.category == "happy":
            baseline.setdefault(case.endpoint, case)

    raw = []

    for result in results:

        if result.error or result.actual_status is None:
            continue

        # 1. Status check
        kind = classify_status(
            result.expected_status,
            result.actual_status
        )

        if kind:
            raw.append((
                result,
                kind,
                f"expected {result.expected_status}, "
                f"got {result.actual_status}"
            ))

        # 2. Schema and invariant checks
        if 200 <= result.actual_status < 300:

            problem = schema_problem(spec, result)

            if problem:
                raw.append((
                    result,
                    "schema_mismatch",
                    problem
                ))

            problem = invariant_problem(result)

            if problem:
                raw.append((
                    result,
                    "invariant_violation",
                    problem
                ))

        # 3. Timing check
        if any(t > SLOW_MS for t in result.timings_ms):
            raw.append((
                result,
                "slow_response",
                "slow"
            ))

    # Group related findings
    groups = defaultdict(list)

    for result, kind, detail in raw:

        case = case_by_id.get(result.test_id)

        varied = (
            varied_fields(
                case,
                baseline.get(result.endpoint)
            )
            if case else []
        )

        if kind in VALUE_KINDS:
            key = (result.endpoint, kind)

        else:
            key = (
                result.endpoint,
                kind,
                tuple(varied),
                result.expected_status,
                result.actual_status
            )

        groups[key].append((
            result,
            case,
            varied,
            detail
        ))

    bugs = []

    for key, items in groups.items():

        endpoint = key[0]
        kind = key[1]

        items.sort(
            key=lambda x: (
                x[0].source != "rule",
                x[0].test_id
            )
        )

        result, case, varied, detail = items[0]

        if kind == "slow_response":

            samples = [
                timing
                for item in results
                if item.endpoint == endpoint
                for timing in item.timings_ms
            ]

            slow = [
                timing
                for timing in samples
                if timing > SLOW_MS
            ]

            detail = (
                f"{len(slow)} of {len(samples)} samples "
                f"took over {SLOW_MS} ms "
                f"(max {max(slow):.0f} ms)"
            )

        title = TITLES[kind].format(
            fields=", ".join(varied) or "request",
            exp=result.expected_status,
            act=result.actual_status,
            detail=detail
        )

        bug = Bug(
            endpoint=endpoint,
            kind=kind,
            severity=SEVERITY[kind],
            title=title,
            varied=varied,

            test_ids=sorted({
                item[0].test_id
                for item in items
            }),

            sources=sorted({
                item[0].source
                for item in items
            }),

            evidence={
                "test_id": result.test_id,
                "test_name": result.name,
                "auth": result.auth,
                "request_body": result.request_body,
                "query": case.query if case else {},
                "path_params": (
                    case.path_params if case else {}
                ),
                "setup": case.setup if case else [],
                "expected_status": result.expected_status,
                "actual_status": result.actual_status,
                "response_snippet": json.dumps(
                    result.response_body,
                    default=str
                )[:300],
                "detail": detail
            }
        )

        bugs.append(bug)

    bugs.sort(
        key=lambda bug: (
            SEV_ORDER[bug.severity],
            bug.endpoint,
            bug.kind
        )
    )

    for i, bug in enumerate(bugs, 1):
        bug.bug_id = f"D{i:02d}"

    return bugs
