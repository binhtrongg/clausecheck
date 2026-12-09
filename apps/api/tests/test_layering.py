"""Dependencies point one way: router -> service -> ports <- adapters (docs/BACKEND.md)."""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# glob of source files -> top-level modules they must not import
RULES = {
    "app/*/router.py": ("adapters", "sqlalchemy", "app.composition"),
    "app/*/service.py": ("adapters", "sqlalchemy", "fastapi", "sse_starlette", "app.composition"),
    "ports/**/*.py": ("adapters", "app", "sqlalchemy", "fastapi"),
    "adapters/**/*.py": ("app", "fastapi"),
    "agent/**/*.py": ("adapters", "app", "sqlalchemy", "fastapi"),
    "retrieval/**/*.py": ("adapters", "app", "sqlalchemy", "fastapi"),
}


def _imports(path: Path) -> Iterator[str]:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def _is_within(module: str, banned: str) -> bool:
    return module == banned or module.startswith(f"{banned}.")


@pytest.mark.parametrize("pattern", RULES)
def test_layer_does_not_import_outwards(pattern: str) -> None:
    files = list(ROOT.glob(pattern))
    assert files, f"no file matches {pattern}: the rule checks nothing"
    broken = [
        f"{path.relative_to(ROOT)} imports {module}"
        for path in files
        for module in _imports(path)
        if any(_is_within(module, banned) for banned in RULES[pattern])
    ]
    assert broken == []
