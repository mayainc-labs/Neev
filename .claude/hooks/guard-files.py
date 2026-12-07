#!/usr/bin/env python3
"""PreToolUse hook: block edits to protected files. Exit code 2 blocks the tool call."""
import json
import subprocess
import sys
from pathlib import Path

data = json.load(sys.stdin)
path = (data.get("tool_input") or {}).get("file_path") or ""
if not path:
    sys.exit(0)
p = Path(path)
name = p.name

def block(reason: str) -> None:
    print(f"BLOCKED: {reason}", file=sys.stderr)
    sys.exit(2)

if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
    block("Do not edit .env files. Update .env.example and tell the user.")

if "frontend/src/lib/api/generated" in path:
    block("Generated code. Run `make gen-client` instead.")

if "backend/alembic/versions" in path and p.exists():
    # A migration that git already tracks is treated as merged.
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", str(p)],
        cwd=p.parent, capture_output=True,
    ).returncode == 0
    if tracked:
        block("This migration is committed. Create a new migration with `make migration m=...`.")

sys.exit(0)
