# Personal sample-data demo

This guide prepares a personal, non-commercial demo. Use sample data only.
Vercel Hobby does not permit commercial use. Do not use this environment for Neev business records.

## Services

| Service | Role |
| --- | --- |
| Vercel Hobby | Next.js frontend from `frontend/` |
| Railway Free API | FastAPI container from `backend/` |
| Railway Free PostgreSQL | Separate database service in the same Railway project |
| Clerk Development | Sign-in for invited demo users |

Railway Free services can sleep and can stop when the monthly credit ends.
The database has one node and a small volume. Export sample data if you need to keep it.

## Before deployment

1. Run `make check` and `make build-frontend`.
2. Commit the exact version that you want to show. Push that commit to the Neev GitHub repository.
3. Use a separate Clerk Development application for this demo. Set its access mode to invite-only.
4. Keep `DEV_AUTH_USER`, `NEXT_PUBLIC_DEV_AUTH_USER`, and `DESIGN_PREVIEW` unset.

## Railway

1. Create a Railway Free project. Add a PostgreSQL service named `Postgres`.
2. Add an API service from the Neev GitHub repository. Set its root directory to `/backend`.
3. Use `backend/Dockerfile` for the API build. Set the public API domain in Railway.
4. Set the API variables below. Enter the Clerk values from the demo Clerk application.

| Variable | Value |
| --- | --- |
| `APP_ENV` | `demo` |
| `PROVISIONAL_POSTING_ENABLED` | `true` |
| `DATABASE_HOST` | `${{Postgres.PGHOST}}` |
| `DATABASE_PORT` | `${{Postgres.PGPORT}}` |
| `DATABASE_USER` | `${{Postgres.PGUSER}}` |
| `DATABASE_PASSWORD` | `${{Postgres.PGPASSWORD}}` |
| `DATABASE_NAME` | `${{Postgres.PGDATABASE}}` |
| `CORS_ORIGINS` | The final Vercel HTTPS origin |
| `CLERK_JWKS_URL` | The demo Clerk JWKS URL |
| `CLERK_ISSUER` | The demo Clerk issuer |
| `CLERK_AUTHORIZED_PARTIES` | The final Vercel HTTPS origin |
| `CLERK_WEBHOOK_SIGNING_SECRET` | The demo Clerk webhook secret |

Do not set `DATABASE_URL` in the API. The five database fields make a Psycopg URL and keep the private Railway database host. Do not enable public access to PostgreSQL.

Set the API pre-deploy command to `alembic upgrade head`. Set its health path to `/api/v1/health`. The API container uses Railway's `PORT` value.

## Vercel and Clerk

1. Import the Neev GitHub repository into Vercel. Set the root directory to `frontend`.
2. Set `NEXT_PUBLIC_API_URL` to the Railway API HTTPS origin.
3. Set `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY` from the demo Clerk application.
4. Deploy the frontend. Copy its final HTTPS origin to the two Railway variables above.
5. In Clerk, add the frontend origin. Add a webhook for `user.created`, `user.updated`, and `user.deleted` at `https://<api-domain>/api/v1/webhooks/clerk`.
6. Invite the demo director. Sign in once so Clerk sends the `user.created` webhook.

## Add sample data

Check that the Clerk webhook created the director before you seed data. The seed runs only on an empty database. From a Railway CLI session linked to the API service, run:

```bash
railway ssh -- python -m app.cli make-director director@example.test
railway ssh -- python -m app.cli seed-showcase director@example.test
```

Use the actual email address of the invited director.
The showcase adds sample people, stock, purchase documents, and pending approvals.
Its other users have sample identities. Only the invited director can sign in.

Open the Vercel URL and check Stock on hand, Goods receipts, Supplier bills, and Approvals. Check the API health URL too.

## Limits

The `demo` environment permits provisional purchase and stock posting only when `PROVISIONAL_POSTING_ENABLED=true`. The `production` environment refuses those rules. Clerk handles sign-in in both environments. The local sign-in bypass works only on a local computer.

The CA must approve the draft posting rules before real business use. Add reliable backups and a tested restore before real data enters the database.
