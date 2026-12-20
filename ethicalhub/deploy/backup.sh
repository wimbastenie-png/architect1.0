#!/bin/sh
# Logical PostgreSQL backup with retention and an integrity check.
# Connection via the standard PG* variables (PGHOST, PGDATABASE, PGUSER, PGPASSWORD).
# Usage (compose): docker compose --profile tools run --rm backup
set -eu

BACKUP_DIR="${BACKUP_DIR:-./backups}"
BACKUP_KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TARGET="$BACKUP_DIR/ethicalhub-$STAMP.dump"

umask 077  # Backups contain personal data: owner-only permissions.
mkdir -p "$BACKUP_DIR"

pg_dump --format=custom --compress=6 --no-owner --file="$TARGET.partial"
# A dump that pg_restore cannot list is useless: fail loudly instead of keeping it.
pg_restore --list "$TARGET.partial" > /dev/null
mv "$TARGET.partial" "$TARGET"
echo "backup ok: $TARGET ($(du -h "$TARGET" | cut -f1))"

# Retention: deleted personal data must also disappear from backups after this period.
find "$BACKUP_DIR" -name 'ethicalhub-*.dump' -type f -mtime "+$BACKUP_KEEP_DAYS" -print -delete | sed 's/^/removed: /'
