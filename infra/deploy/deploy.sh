#!/usr/bin/env bash
# Deploy one image tag on the dev server. GitHub Actions runs it through SSM Run Command:
#   /srv/neev/app/infra/deploy/deploy.sh <tag>
# 1. Write /srv/neev/.env from SSM Parameter Store (/neev/dev/*).
# 2. Pull the images, run the migrations, start the containers.
set -euo pipefail
TAG="${1:?usage: deploy.sh <image tag>}"
REGION=ap-southeast-2
HERE="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE=/srv/neev/.env

ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
REGISTRY="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"

umask 077
aws ssm get-parameters-by-path --region "$REGION" --path /neev/dev/ --with-decryption \
  --query 'Parameters[].[Name,Value]' --output text |
  awk -F'\t' '{ sub(".*/", "", $1); print $1 "=" $2 }' > "$ENV_FILE.new"
{
  echo "BACKEND_IMAGE=$REGISTRY/neev/backend:$TAG"
  echo "FRONTEND_IMAGE=$REGISTRY/neev/frontend:$TAG"
} >> "$ENV_FILE.new"
mv "$ENV_FILE.new" "$ENV_FILE"

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY" >/dev/null
compose() { docker compose --project-name neev --project-directory /srv/neev --env-file "$ENV_FILE" -f "$HERE/compose.dev.yml" "$@"; }

compose pull --quiet
compose up -d --wait db
compose run --rm --no-deps backend alembic upgrade head
compose up -d --remove-orphans
docker image prune -f >/dev/null

for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/api/v1/health >/dev/null && curl -fsS -o /dev/null http://127.0.0.1:3000/; then
    echo "Deployed $TAG"
    exit 0
  fi
  sleep 2
done
echo "The new containers did not become healthy" >&2
compose ps >&2
exit 1
