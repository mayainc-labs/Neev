"""A module can import another module only through its package (__init__.py).

Allowed:     from app.modules.inventory import get_stock
Not allowed: from app.modules.inventory.service import get_stock
"""

import ast
from pathlib import Path

MODULES = Path(__file__).resolve().parents[1] / "app" / "modules"


def _violations() -> list[str]:
    found: list[str] = []
    for path in MODULES.rglob("*.py"):
        own = path.relative_to(MODULES).parts[0]
        for node in ast.walk(ast.parse(path.read_text())):
            names: list[str] = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            for name in names:
                parts = name.split(".")
                if parts[:2] == ["app", "modules"] and len(parts) > 3 and parts[2] != own:
                    found.append(f"{path.relative_to(MODULES)}: {name}")
    return found


def test_modules_import_only_public_interfaces() -> None:
    assert _violations() == []
