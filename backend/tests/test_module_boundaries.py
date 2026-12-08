"""A module can import another module only through its package (__init__.py).

Allowed:     from app.modules.inventory import get_stock
Not allowed: from app.modules.inventory.service import get_stock
"""

import ast
import re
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


def _imported_names(tree: ast.AST) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names += [node.module] + [f"{node.module}.{a.name}" for a in node.names]
        elif isinstance(node, ast.Import):
            names += [a.name for a in node.names]
    return names


LEDGER_WRITE = re.compile(r"\b(INSERT\s+INTO|UPDATE|DELETE\s+FROM|TRUNCATE)\s+led_", re.IGNORECASE)


def test_only_the_posting_engine_writes_the_ledger() -> None:
    """Outside app/posting: no import of the ledger models or writer, and no SQL that writes a led_ table."""
    app_dir = MODULES.parent
    found = []
    for path in app_dir.rglob("*.py"):
        if path.is_relative_to(app_dir / "posting"):
            continue
        source = path.read_text()
        for name in _imported_names(ast.parse(source)):
            if name.startswith(("app.posting.models", "app.posting.ledger")):
                found.append(f"{path.relative_to(app_dir)}: imports {name}")
        if LEDGER_WRITE.search(source) or ("metadata.tables" in source and "led_" in source):
            found.append(f"{path.relative_to(app_dir)}: writes a led_ table")
    assert found == []
