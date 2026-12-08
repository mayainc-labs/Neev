#!/bin/sh
# Put the showcase database back to the saved copy (work/showcase-base.dump), so the scenes that
# change data (04, 07, 08) can be recorded again. It changes only the neev_showcase database.
set -eu
cd "$(dirname "$0")/.."
docker compose exec -T db pg_restore -U neev -d neev_showcase --clean --if-exists --no-owner \
  < video/work/showcase-base.dump
echo "neev_showcase restored"
