#!/usr/bin/env python3
"""PostToolUse hook: format the edited file. Never blocks."""
import json
import subprocess
import sys
from pathlib import Path

data = json.load(sys.stdin)
path = (data.get("tool_input") or {}).get("file_path") or ""
p = Path(path)
if not p.is_file():
    sys.exit(0)
root = Path(__file__).resolve().parents[2]
try:
    if p.suffix == ".py" and "backend" in p.parts:
        subprocess.run(["uv", "run", "ruff", "format", str(p)], cwd=root / "backend", capture_output=True, timeout=60)
        subprocess.run(["uv", "run", "ruff", "check", "--fix", "--quiet", str(p)], cwd=root / "backend", capture_output=True, timeout=60)
    elif p.suffix in {".ts", ".tsx", ".js", ".mjs", ".css", ".json"} and "frontend" in p.parts and "generated" not in p.parts:
        subprocess.run(["npx", "--no-install", "prettier", "--write", str(p)], cwd=root / "frontend", capture_output=True, timeout=60)
except Exception:
    pass
sys.exit(0)
