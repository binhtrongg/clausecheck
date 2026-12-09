"""Write the contract for the web app: uv run python -m contract.export"""

import json
from pathlib import Path

from pydantic import JsonValue, TypeAdapter

from contract.mock.app import create_mock_app
from events.schema import Event

OUTPUT_DIR = Path(__file__).resolve().parents[2] / "web/src/api"
REF_PREFIX = "#/components/schemas/"


def _object(value: JsonValue) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise TypeError("expected a JSON object in the generated schema")
    return value


def openapi_document() -> dict[str, JsonValue]:
    """FastAPI's document plus the SSE event union, which no route returns as JSON."""
    document: dict[str, JsonValue] = json.loads(json.dumps(create_mock_app().openapi()))
    schemas = _object(_object(document["components"])["schemas"])
    event = TypeAdapter(Event).json_schema(ref_template=REF_PREFIX + "{model}")
    schemas.update(event.pop("$defs"))
    schemas["Event"] = event
    return document


def _require_constants(node: JsonValue) -> JsonValue:
    """Constant fields (`type`, `v`) are always sent; TypeScript needs them to narrow."""
    if isinstance(node, list):
        return [_require_constants(item) for item in node]
    if isinstance(node, str):
        return node.replace(REF_PREFIX, "#/$defs/")
    if not isinstance(node, dict):
        return node
    result = {k: _require_constants(v) for k, v in node.items() if k != "discriminator"}
    properties = result.get("properties")
    if isinstance(properties, dict):
        for field in properties.values():
            # A titled field becomes its own TypeScript alias (RunId5, Type12, ...).
            if isinstance(field, dict):
                field.pop("title", None)
        listed = result.get("required")
        required = (
            [name for name in listed if isinstance(name, str)] if isinstance(listed, list) else []
        )
        constants = [k for k, v in properties.items() if isinstance(v, dict) and "const" in v]
        result["required"] = [*required, *(k for k in constants if k not in required)]
    return result


def type_schema(document: dict[str, JsonValue]) -> dict[str, JsonValue]:
    schemas = _object(_object(document["components"])["schemas"])
    skipped = ("HTTPValidationError", "ValidationError")
    return {
        "$defs": _require_constants({k: v for k, v in schemas.items() if k not in skipped}),
        "title": "ApiContract",
        "type": "object",
        "additionalProperties": False,
    }


def render(value: dict[str, JsonValue]) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> None:
    document = openapi_document()
    (OUTPUT_DIR / "openapi.json").write_text(render(document), encoding="utf-8")
    (OUTPUT_DIR / "schema.json").write_text(render(type_schema(document)), encoding="utf-8")


if __name__ == "__main__":
    main()
