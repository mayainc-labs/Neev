#!/bin/sh
# Put the showcase database back to the saved copy (work/showcase-base.dump), so the scenes that
# change data (04, 07, 08) can be recorded again. It changes only the bricksprime_showcase database.
set -eu
cd "$(dirname "$0")/.."
docker compose exec -T db pg_restore -U bricksprime -d bricksprime_showcase --clean --if-exists --no-owner \
  < video/work/showcase-base.dump
echo "bricksprime_showcase restored"
