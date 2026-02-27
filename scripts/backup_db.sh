#!/usr/bin/env bash
# ================================================================
# Database Backup Script — Encrypted PostgreSQL backup
# ================================================================

set -e

BACKUP_DIR="./backups"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/dental_agent_${TIMESTAMP}.sql.gz.enc"

DB_USER="${POSTGRES_USER:-dental}"
DB_NAME="${POSTGRES_DB:-dental_agent}"
DB_CONTAINER="${DB_CONTAINER:-dental-db}"

# Encryption password (set via env or prompt)
BACKUP_PASSWORD="${BACKUP_ENCRYPTION_PASSWORD:-}"

mkdir -p "$BACKUP_DIR"

echo "=== Database Backup ==="
echo "Database: $DB_NAME"
echo "Container: $DB_CONTAINER"
echo "Output: $BACKUP_FILE"
echo ""

if [ -z "$BACKUP_PASSWORD" ]; then
    read -sp "Encryption password: " BACKUP_PASSWORD
    echo ""
fi

# Dump, compress, and encrypt
docker exec "$DB_CONTAINER" pg_dump -U "$DB_USER" "$DB_NAME" \
    | gzip \
    | openssl enc -aes-256-cbc -salt -pbkdf2 -pass "pass:${BACKUP_PASSWORD}" \
    > "$BACKUP_FILE"

FILE_SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
echo ""
echo "Backup complete: $BACKUP_FILE ($FILE_SIZE)"
echo ""
echo "To restore:"
echo "  openssl enc -aes-256-cbc -d -salt -pbkdf2 -pass 'pass:PASSWORD' -in $BACKUP_FILE | gunzip | docker exec -i $DB_CONTAINER psql -U $DB_USER $DB_NAME"

# Cleanup old backups (keep last 30)
ls -t "${BACKUP_DIR}"/dental_agent_*.sql.gz.enc 2>/dev/null | tail -n +31 | xargs -r rm
echo "Old backups cleaned (keeping last 30)."
