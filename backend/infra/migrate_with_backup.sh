#!/usr/bin/env bash
# Create, validate and retain a local PostgreSQL backup before running Alembic.
set -Eeuo pipefail

readonly BACKUP_DIRECTORY="${MIGRATION_BACKUP_DIR:-/home/azureuser/backups/datalaw/postgres}"
readonly RETENTION_COUNT="${MIGRATION_BACKUP_RETENTION:-7}"
readonly RESTORE_IMAGE="${MIGRATION_RESTORE_IMAGE:-postgres:18}"

verify_only=false
case "${1:-}" in
    "") ;;
    --verify-only) verify_only=true ;;
    *) echo "Usage: $0 [--verify-only]" >&2; exit 2 ;;
esac

if ! [[ "$RETENTION_COUNT" =~ ^[1-9][0-9]*$ ]]; then
    echo "MIGRATION_BACKUP_RETENTION must be a positive integer." >&2
    exit 2
fi

for command in docker uv; do
    command -v "$command" >/dev/null || {
        echo "Required command not found: $command" >&2
        exit 1
    }
done

umask 077
install -d -m 700 "$BACKUP_DIRECTORY"

database_url() {
    uv run python -c '
from sqlalchemy.engine import make_url
from data_law.infra.database.settings import DatabaseSettings

url = make_url(DatabaseSettings().database_url)
print(url.set(drivername="postgresql").render_as_string(hide_password=False))
'
}

database_revision() {
    uv run python -c '
from sqlalchemy import create_engine, text
from data_law.infra.database.settings import DatabaseSettings

engine = create_engine(DatabaseSettings().database_url)
with engine.connect() as connection:
    revisions = connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
if len(revisions) != 1:
    raise SystemExit(f"Expected exactly one Alembic revision, found {len(revisions)}")
print(revisions[0])
'
}

head_revision() {
    mapfile -t revisions < <(uv run alembic heads | awk '{print $1}')
    if [[ "${#revisions[@]}" -ne 1 ]]; then
        echo "Expected exactly one Alembic head, found ${#revisions[@]}." >&2
        exit 1
    fi
    printf '%s\n' "${revisions[0]}"
}

initial_revision="$(database_revision)"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_name="datalaw-pre-migration-${timestamp}-from-${initial_revision}.dump"
backup_path="${BACKUP_DIRECTORY}/${backup_name}"
postgres_url="$(database_url)"

echo "Creating pre-migration backup for revision ${initial_revision}."
docker run --rm --network host \
    --user "$(id -u):$(id -g)" \
    --volume "${BACKUP_DIRECTORY}:/backup" \
    "$RESTORE_IMAGE" \
    pg_dump --dbname="$postgres_url" --format=custom --no-owner \
    --file="/backup/${backup_name}"
chmod 600 "$backup_path"

restore_container="datalaw-migration-restore-${timestamp,,}-${RANDOM}"
cleanup_restore_container() {
    docker rm --force "$restore_container" >/dev/null 2>&1 || true
}
trap cleanup_restore_container EXIT

echo "Validating backup in isolated PostgreSQL."
docker run --detach --rm --name "$restore_container" \
    --env POSTGRES_USER=restore \
    --env POSTGRES_PASSWORD=restore \
    --env POSTGRES_DB=restore_db \
    --volume "${BACKUP_DIRECTORY}:/backup:ro" \
    "$RESTORE_IMAGE" >/dev/null

for _ in $(seq 1 30); do
    if docker exec "$restore_container" pg_isready -U restore -d restore_db >/dev/null; then
        break
    fi
    sleep 1
done
docker exec "$restore_container" pg_isready -U restore -d restore_db >/dev/null
docker exec "$restore_container" pg_restore \
    -U restore -d restore_db --clean --if-exists --no-owner --no-privileges \
    "/backup/${backup_name}"
restored_revision="$(docker exec "$restore_container" psql -U restore -d restore_db -Atqc 'SELECT version_num FROM alembic_version')"
if [[ "$restored_revision" != "$initial_revision" ]]; then
    echo "Restored revision ${restored_revision:-<empty>} does not match ${initial_revision}." >&2
    exit 1
fi
cleanup_restore_container
trap - EXIT

if "$verify_only"; then
    echo "Backup validation completed successfully."
    exit 0
fi

echo "Applying Alembic migrations."
uv run alembic upgrade head
final_revision="$(database_revision)"
expected_head="$(head_revision)"
if [[ "$final_revision" != "$expected_head" ]]; then
    echo "Database revision ${final_revision} does not match head ${expected_head}." >&2
    exit 1
fi

mapfile -t backups < <(find "$BACKUP_DIRECTORY" -maxdepth 1 -type f -name 'datalaw-pre-migration-*.dump' -printf '%f\n' | sort -r)
for ((index = RETENTION_COUNT; index < ${#backups[@]}; index++)); do
    rm -- "${BACKUP_DIRECTORY}/${backups[index]}"
done

echo "Migration completed at revision ${final_revision}; retained ${RETENTION_COUNT} backup(s)."
