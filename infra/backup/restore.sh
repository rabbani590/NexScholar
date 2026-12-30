#!/usr/bin/env bash
# Restore a dump into an EMPTY database. It refuses when tables already exist.
# Usage: restore.sh s3://bucket/postgres/<file>.dump   or   restore.sh ./local.dump
set -euo pipefail
: "${PGHOST:?}" "${PGUSER:?}" "${PGDATABASE:?}"
src=${1:?give the dump to restore}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
if [[ $src == s3://* ]]; then aws s3 cp --only-show-errors "$src" "$work/restore.dump"; src="$work/restore.dump"; fi
n=$(psql -Atc "select count(*) from information_schema.tables where table_schema='public'")
[[ $n == 0 ]] || { echo "restore: $PGDATABASE already has $n tables; use an empty database" >&2; exit 1; }
pg_restore --no-owner --no-privileges --exit-on-error --single-transaction --dbname "$PGDATABASE" "$src"
echo "restore: done, $(psql -Atc 'select count(*) from users') users"
