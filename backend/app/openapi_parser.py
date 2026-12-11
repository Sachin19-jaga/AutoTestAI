
import json
import httpx
from app.models import Endpoint, Param

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}

CONSTRAINT_KEYS = [
    "minLength", "maxLength", "minimum", "maximum",
    "format", "enum", "default"
]


def load_spec(source: str) -> dict:
    if source.startswith("http"):
        response = httpx.get(source, timeout=10)
        response.raise_for_status()
        return response.json()

    with open(source, encoding="utf-8") as f:
        return json.load(f)


def resolve_ref(spec: dict, schema: dict) -> dict:
    if "$ref" in schema:
        node = spec
        for part in schema["$ref"].lstrip("#/").split("/"):
            node = node[part]
        return resolve_ref(spec, node)
    return schema


def _constraints(schema: dict) -> dict:
    return {
        key: schema[key]
        for key in CONSTRAINT_KEYS
        if key in schema
    }


def parse_spec(spec: dict) -> list[Endpoint]:
    endpoints = []

    for path, methods in spec.get("paths", {}).items():
        for method, op in methods.items():

            if method.lower() not in HTTP_METHODS:
                continue

            params = []

            # Path, query and header parameters
            for p in op.get("parameters", []):
                schema = resolve_ref(spec, p.get("schema", {}))

                params.append(Param(
                    name=p["name"],
                    location=p["in"],
                    type=schema.get("type", "string"),
                    required=p.get("required", False),
                    constraints=_constraints(schema)
                ))

            # JSON request body
            body = (
                op.get("requestBody", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema")
            )

            if body:
                body = resolve_ref(spec, body)
                required = set(body.get("required", []))

                for name, prop in body.get("properties", {}).items():
                    prop = resolve_ref(spec, prop)

                    params.append(Param(
                        name=name,
                        location="body",
                        type=prop.get("type", "string"),
                        required=name in required,
                        constraints=_constraints(prop)
                    ))

            endpoints.append(Endpoint(
                method=method.upper(),
                path=path,
                summary=op.get("summary", ""),
                description=op.get("description", ""),
                params=params,
                response_codes=list(op.get("responses", {}).keys())
            ))

    return endpoints
