
import json
import httpx

from app.models import Endpoint, Param


HTTP_METHODS = {
    "get", "post", "put", "patch", "delete",
    "options", "head"
}

CONSTRAINT_KEYS = [
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minItems",
    "maxItems",
    "minProperties",
    "maxProperties",
    "pattern",
    "format",
    "enum",
    "default",
    "multipleOf",
    "uniqueItems"
]


def load_spec(source: str) -> dict:
    """Load an OpenAPI specification from a URL or local JSON file."""

    if source.startswith(("http://", "https://")):
        response = httpx.get(source, timeout=20)
        response.raise_for_status()
        return response.json()

    with open(source, encoding="utf-8") as f:
        return json.load(f)


def resolve_ref(spec: dict, schema: dict, seen=None) -> dict:
    """Resolve local OpenAPI references."""

    if not isinstance(schema, dict):
        return {}

    if seen is None:
        seen = set()

    ref = schema.get("$ref")

    if ref:
        if not ref.startswith("#/"):
            raise ValueError(
                f"External OpenAPI reference is not supported: {ref}"
            )

        if ref in seen:
            return {}

        seen.add(ref)

        node = spec

        for part in ref[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")

            if not isinstance(node, dict) or part not in node:
                raise ValueError(f"Invalid OpenAPI reference: {ref}")

            node = node[part]

        resolved = resolve_ref(spec, node, seen.copy())

        # Reference siblings can add properties in OpenAPI 3.1.
        return {**resolved, **{
            k: v for k, v in schema.items() if k != "$ref"
        }}

    return schema


def _constraints(schema: dict) -> dict:
    return {
        key: schema[key]
        for key in CONSTRAINT_KEYS
        if key in schema
    }


def _schema_properties(spec: dict, schema: dict) -> dict:
    """Extract object properties, including simple allOf schemas."""

    schema = resolve_ref(spec, schema)

    properties = dict(schema.get("properties", {}))

    for item in schema.get("allOf", []):
        item = resolve_ref(spec, item)
        properties.update(item.get("properties", {}))

    return properties


def _schema_required(spec: dict, schema: dict) -> set:
    """Collect required fields from an object schema."""

    schema = resolve_ref(spec, schema)

    required = set(schema.get("required", []))

    for item in schema.get("allOf", []):
        item = resolve_ref(spec, item)
        required.update(item.get("required", []))

    return required


def _get_json_schema(spec: dict, request_body: dict):
    """Find the request body's JSON schema."""

    request_body = resolve_ref(spec, request_body)

    content = request_body.get("content", {})

    # Prefer application/json.
    if "application/json" in content:
        return content["application/json"].get("schema")

    # Support other JSON-compatible media types.
    for media_type, media in content.items():
        if media_type.endswith("+json"):
            return media.get("schema")

    return None


def _parse_parameters(spec: dict, parameters: list) -> list:
    """Convert OpenAPI parameters into Param models."""

    output = []

    for parameter in parameters:
        parameter = resolve_ref(spec, parameter)

        name = parameter.get("name")
        location = parameter.get("in")

        if not name or location not in (
            "path", "query", "header", "cookie"
        ):
            continue

        schema = resolve_ref(
            spec,
            parameter.get("schema", {})
        )

        output.append(
            Param(
                name=name,
                location=location,
                type=schema.get("type", "string"),
                required=(
                    parameter.get("required", False)
                    or location == "path"
                ),
                constraints=_constraints(schema)
            )
        )

    return output


def parse_spec(spec: dict) -> list[Endpoint]:
    """Parse OpenAPI endpoints and their input parameters."""

    endpoints = []

    paths = spec.get("paths", {})

    for path, path_item in paths.items():

        # Parameters defined at path level apply to each operation.
        path_parameters = path_item.get("parameters", [])

        for method, operation in path_item.items():

            if method.lower() not in HTTP_METHODS:
                continue

            # Operation-level parameters override path-level ones.
            combined = {}

            for parameter in path_parameters + operation.get(
                "parameters", []
            ):
                parameter = resolve_ref(spec, parameter)

                key = (
                    parameter.get("name"),
                    parameter.get("in")
                )

                combined[key] = parameter

            params = _parse_parameters(
                spec,
                list(combined.values())
            )

            # Parse request body.
            request_body = operation.get("requestBody")

            if request_body:
                request_body = resolve_ref(spec, request_body)

                body_schema = _get_json_schema(
                    spec,
                    request_body
                )

                if body_schema:
                    body_schema = resolve_ref(spec, body_schema)

                    properties = _schema_properties(
                        spec,
                        body_schema
                    )

                    required_fields = _schema_required(
                        spec,
                        body_schema
                    )

                    body_required = request_body.get(
                        "required", False
                    )

                    for name, prop in properties.items():

                        prop = resolve_ref(spec, prop)

                        params.append(
                            Param(
                                name=name,
                                location="body",
                                type=prop.get("type", "string"),
                                required=(
                                    body_required
                                    and name in required_fields
                                ),
                                constraints=_constraints(prop)
                            )
                        )

            endpoints.append(
                Endpoint(
                    method=method.upper(),
                    path=path,
                    summary=operation.get("summary", ""),
                    description=operation.get("description", ""),
                    params=params,
                    response_codes=list(
                        operation.get("responses", {}).keys()
                    )
                )
            )

    return endpoints
