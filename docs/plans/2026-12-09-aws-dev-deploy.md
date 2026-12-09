# Plan: deploy the dev environment on AWS

Status: approved by the user on 2026-12-09 ("let's implement this plan", dev only).

## Goal

Run Neev at `https://dev.neev.mayainc.org` for test users. Use the AWS credits. Send an alert as soon as real money is used.

Production (`neev.mayainc.org`) is out of scope now. It will be a separate environment with its own server, its own database (RDS), and its own Clerk production instance. Nothing in this plan is shared with it.

## Architecture

```
Test users ──HTTPS──> Route 53 (dev.neev.mayainc.org) ──> Elastic IP
                                                          │
EC2 t4g.medium (Amazon Linux 2023, arm64, Sydney)         ▼
  Nginx (Let's Encrypt certificate)
    /api/*  ──> backend container  (FastAPI, port 8000, local only)
    /*      ──> frontend container (Next.js, port 3000, local only)
  postgres container (PostgreSQL 17, no published port)
  Encrypted 30 GB gp3 disk ──> daily EBS snapshots (keep 7)
  Nightly pg_dump ──> S3 bucket (encrypted, versioned, 30 days)
  Container logs ──> CloudWatch Logs (14 days)

GitHub Actions ──OIDC──> ECR (arm64 images) ──SSM Run Command──> EC2
Secrets: SSM Parameter Store, /neev/dev/* (SecureString)
Clerk development instance ──webhook──> /api/v1/platform/webhooks/clerk
```

## Decisions

0. **Address.** The company does not own `mayainc.org`. Dev uses the free address `<ip with dashes>.sslip.io` (it points to the server's fixed IP). A real domain can replace it later: set DomainName and HostedZoneId in the stack, run bootstrap again, and add the address in Clerk.
0. **Region: Sydney (ap-southeast-2).** The AWS account (credits project) allows only this region. The response time from India is higher (about 150 ms), which is acceptable for dev. Before production, check the data-residency rules for accounting data with the CA.

1. **One origin.** Nginx sends `/api/` to FastAPI and all other paths to Next.js. The frontend is built with an empty `NEXT_PUBLIC_API_URL`, so the browser calls `/api/v1/...` on the same host. No CORS setting is necessary.
2. **No SSH.** The security group opens ports 80 and 443 only. Access and deployment use Systems Manager.
3. **Images.** GitHub Actions builds arm64 images on an arm64 runner, pushes them to ECR, and runs `infra/deploy/deploy.sh` on the server through SSM. GitHub uses an OIDC role. There are no stored AWS keys.
4. **Migrations.** `deploy.sh` runs `alembic upgrade head` in the new backend image before it starts the new containers.
5. **Database.** A PostgreSQL container is sufficient for dev. Backups: EBS snapshots (Data Lifecycle Manager) and a nightly `pg_dump` to S3. The dump is the backup that restores cleanly.
6. **App settings.** `APP_ENV=demo` and `PROVISIONAL_POSTING_ENABLED=true`, so test users can see the sample-data posting rules. `DEV_AUTH_USER` and `DESIGN_PREVIEW` are not set. Sign-in is Clerk (development instance).
7. **Infrastructure as code.** One CloudFormation stack, `infra/aws/dev.yaml`, makes all AWS resources. It can be deleted as one unit.

## Cost alerts

- Budget "neev-net-cost": cost after credits. Email at $1 actual, $5 actual, and $5 forecast. While credits pay, this cost stays at $0, so any alert means real money.
- Budget "neev-gross-usage": cost before credits, monthly, $100, to show how fast the credits go down.
- Cost Anomaly Detection on all services, daily email.
- A budget only sends an alert. AWS updates cost data a few times each day. It is not a hard limit.

Estimated gross cost: EC2 t4g.medium about $25/month, disk and snapshots about $4, public IPv4 about $4, Route 53 zone $0.50, logs and S3 less than $2. Total about $35/month from credits.

## Steps

1. Repository: `frontend/Dockerfile`, `infra/deploy/*` (compose, Nginx, deploy and bootstrap scripts, backup), `infra/aws/dev.yaml`, `.github/workflows/deploy-dev.yml`.
2. AWS: deploy the stack. Put the secrets in Parameter Store. Add the DNS record.
3. Server: run `bootstrap.sh` through SSM (Docker, Nginx, certificate, backup timer).
4. GitHub: set the role ARN as a repository variable. Run the workflow.
5. Clerk: add the webhook URL in the Clerk dashboard (the user does this).
6. Test: sign in, open the screens, check `/api/v1/health`, run a backup and a restore check.

## Needs from the user

- `aws login` for the AWS CLI.
- The email address for budget alerts.
- Clerk development keys go into Parameter Store. The user can enter them, or approve that I copy them from `backend/.env` without showing them.
- Confirm that the DNS for `mayainc.org` is in Route 53 in this account.
