#!/usr/bin/env bash
# Nightly logical backup of the dev database to S3. The bucket keeps 30 days (lifecycle rule).
# Restore: aws s3 cp s3://<bucket>/<file> - | gunzip | docker exec -i neev-db-1 psql -U <user> <db>
set -euo pipefail
REGION=ap-southeast-2
BUCKET="$(aws ssm get-parameter --region "$REGION" --name /neev/infra/backup-bucket --query Parameter.Value --output text)"
set -a; . /srv/neev/.env; set +a
FILE="neev-dev-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
docker exec neev-db-1 pg_dump -U "$POSTGRES_USER" --no-owner "$POSTGRES_DB" | gzip |
  aws s3 cp - "s3://$BUCKET/dev/$FILE" --region "$REGION" --sse AES256
echo "Backup $FILE done"
