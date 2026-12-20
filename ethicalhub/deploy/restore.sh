#!/bin/sh
# Restore a backup made by backup.sh into the database named by PGDATABASE (overwrites it).
# Usage (compose): docker compose --profile tools run --rm -e CONFIRM_RESTORE=yes --entrypoint sh backup /restore.sh /backups/<file>.dump
# Stop the web service first: docker compose stop web
set -eu

DUMP="${1:?usage: restore.sh <file.dump>}"
[ -f "$DUMP" ] || { echo "not found: $DUMP" >&2; exit 1; }

if [ "${CONFIRM_RESTORE:-}" != "yes" ]; then
    echo "This overwrites database '${PGDATABASE:-?}' on '${PGHOST:-?}'. Re-run with CONFIRM_RESTORE=yes." >&2
    exit 2
fi

pg_restore --list "$DUMP" > /dev/null
pg_restore --clean --if-exists --no-owner --single-transaction --dbname="$PGDATABASE" "$DUMP"
echo "restore ok: $DUMP -> $PGDATABASE"
