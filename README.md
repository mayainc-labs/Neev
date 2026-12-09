# Neev ERP

The ERP for Neev Khushi Pvt Ltd.

- Scope: [docs/requirements/mvp-scope-v0.3.md](docs/requirements/mvp-scope-v0.3.md)
- Architecture: [docs/analysis/01-erp-analysis.md](docs/analysis/01-erp-analysis.md)

## Requirements

- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- Node.js 22 or later and npm
- Docker (for PostgreSQL)

## First start

1. Copy `.env.example` to `.env`. Fill in the Clerk keys.
2. Copy `.env.example` to `frontend/.env.local` and keep only the frontend values.
3. Run these commands:

```bash
make install
make db-up
make migrate
make dev-backend     # http://localhost:8000/docs
make dev-frontend    # http://localhost:3000
```

Run `make help` to see all commands. Run `make check` before each commit.

## BricksPrime sample data

The sample script uses the database in `backend/.env`. It keeps the current director user and adds fictional business records. It refuses a database that has company data.

```bash
cd backend
PROVISIONAL_POSTING_ENABLED=true uv run python -m app.cli seed-bricksprime <director-email> --date 2026-12-09
```

Use `APP_ENV=local` for this sample. The local sample posting rules need `PROVISIONAL_POSTING_ENABLED=true` in the backend environment while you use the sample approval flow.

## Ownership

The source code and all project IP belong to Prashant Soni. Neev Khushi Pvt Ltd uses the software under a licence. See section 10 of the scope.
