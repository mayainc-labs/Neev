---
name: new-module
description: Add a new business module to the BricksPrime ERP in the backend and the frontend with the standard layout. Use when a scope area needs a module that does not exist yet.
---

# Add a module

1. Confirm the module name with the module list in `docs/analysis/01-erp-analysis.md` section 1.2. Use the same name in every layer.
2. Choose a 3- or 4-letter table prefix. Add it to the prefix table in `backend/CLAUDE.md`.
3. Copy `backend/app/modules/_template/` to `backend/app/modules/<module>/`. Change the names.
4. Register the router in `backend/app/api.py`.
5. Add the module to the `[tool.importlinter]` contract in `backend/pyproject.toml`.
6. Create `frontend/src/app/(erp)/<module>/page.tsx` and `frontend/src/features/<module>/`.
7. Add the module to the navigation in `frontend/src/features/shell/nav-items.ts`.
8. Run `make check`.
