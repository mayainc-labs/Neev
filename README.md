# BricksPrime ERP

The ERP for BricksPrime Khushi Pvt Ltd.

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

## Ownership

The source code and all project IP belong to Prashant Soni. BricksPrime Khushi Pvt Ltd uses the software under a licence. See section 10 of the scope.
