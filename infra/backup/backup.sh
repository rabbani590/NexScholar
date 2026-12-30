#!/usr/bin/env bash
# Dump the database, check that the dump can be read, and copy it to S3.
# Needs: PGHOST PGUSER PGDATABASE PGPASSWORD (or PGPASSFILE) and BACKUP_BUCKET.
# S3 encrypts at rest; the bucket's lifecycle rule removes old copies.
set -euo pipefail
: "${PGHOST:?}" "${PGUSER:?}" "${PGDATABASE:?}" "${BACKUP_BUCKET:?}"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
umask 077
file="$work/nexscholar-$stamp.dump"
pg_dump --format=custom --no-owner --no-privileges --file "$file"
pg_restore --list "$file" | grep -q 'TABLE DATA public users' \
  || { echo "backup: the dump has no users table, not uploaded" >&2; exit 1; }
aws s3 cp --only-show-errors --sse aws:kms "$file" "s3://$BACKUP_BUCKET/postgres/$(basename "$file")"
echo "backup: $(basename "$file") $(stat -c %s "$file") bytes"
