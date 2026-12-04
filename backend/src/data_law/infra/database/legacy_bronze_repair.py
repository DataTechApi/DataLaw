"""Repair the Bronze schema of a database at Alembic revision 20260921_01."""

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy import Connection, text

from data_law.infra.database.session import create_engine
from data_law.infra.database.settings import DatabaseSettings

SOURCE_REVISION = "20260921_01"
TARGET_REVISION = "20260921_02"
LOCK_NAME = "datalaw:alembic"


class LegacyBronzeRepairError(RuntimeError):
    """Raised when a legacy database cannot be repaired without data loss."""


def canonical_payload_hash(payload: Mapping[str, Any]) -> str:
    """Return the payload digest used by the Bronze ingestion pipeline."""
    canonical_payload = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()


def backfill_values(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Validate legacy rows and prepare values for a lossless backfill."""
    values: list[dict[str, Any]] = []
    identities: set[tuple[str, str]] = set()

    for row in rows:
        payload = row["payload"]
        tribunal_sigla = row["tribunal_sigla"]
        if not isinstance(payload, Mapping):
            raise LegacyBronzeRepairError(
                f"Extract {row['id']} has a payload that is not a JSON object."
            )
        if not isinstance(tribunal_sigla, str) or not tribunal_sigla.strip():
            raise LegacyBronzeRepairError(
                f"Extract {row['id']} has an invalid tribunal_sigla."
            )

        datajud_id = payload.get("id")
        if not isinstance(datajud_id, str) or not datajud_id.strip():
            raise LegacyBronzeRepairError(
                f"Extract {row['id']} has no valid payload.id for the backfill."
            )

        identity = (tribunal_sigla, datajud_id)
        if identity in identities:
            raise LegacyBronzeRepairError(
                "Legacy data contains duplicate tribunal_sigla and payload.id: "
                f"{tribunal_sigla!r}, {datajud_id!r}."
            )
        identities.add(identity)
        values.append(
            {
                "id": row["id"],
                "datajud_id": datajud_id,
                "payload_hash": canonical_payload_hash(payload),
            }
        )

    return values


def _require_source_revision(connection: Connection) -> None:
    revisions = (
        connection.execute(text("SELECT version_num FROM alembic_version FOR UPDATE"))
        .scalars()
        .all()
    )
    if revisions != [SOURCE_REVISION]:
        raise LegacyBronzeRepairError(
            f"Expected only revision {SOURCE_REVISION}, found {revisions or 'none'}."
        )


def repair(connection: Connection) -> int:
    """Repair the exact legacy schema and atomically stamp its next revision."""
    connection.execute(text("SET LOCAL lock_timeout = '15s'"))
    connection.execute(text("SET LOCAL statement_timeout = '30min'"))
    connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_name))"),
        {"lock_name": LOCK_NAME},
    )
    _require_source_revision(connection)

    columns = set(
        connection.execute(
            text(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'bronze' AND table_name = 'datajud_extract'
                """
            )
        ).scalars()
    )
    if {"datajud_id", "payload_hash"} & columns:
        raise LegacyBronzeRepairError(
            "The Bronze schema is not the expected revision 20260921_01 state."
        )

    connection.execute(
        text("ALTER TABLE bronze.datajud_extract ADD COLUMN datajud_id TEXT")
    )
    connection.execute(
        text("ALTER TABLE bronze.datajud_extract ADD COLUMN payload_hash VARCHAR(64)")
    )
    rows = connection.execute(
        text(
            """
            SELECT id, tribunal_sigla, payload
            FROM bronze.datajud_extract
            ORDER BY id
            FOR UPDATE
            """
        )
    ).mappings()
    values = backfill_values(rows)
    if values:
        connection.execute(
            text(
                """
                UPDATE bronze.datajud_extract
                SET datajud_id = :datajud_id, payload_hash = :payload_hash
                WHERE id = :id
                """
            ),
            values,
        )

    connection.execute(
        text("ALTER TABLE bronze.datajud_extract ALTER COLUMN datajud_id SET NOT NULL")
    )
    connection.execute(
        text(
            "ALTER TABLE bronze.datajud_extract ALTER COLUMN payload_hash SET NOT NULL"
        )
    )
    connection.execute(
        text(
            """
            ALTER TABLE bronze.datajud_extract
            ADD CONSTRAINT uq_bronze_datajud_extract_tribunal_datajud_id
            UNIQUE (tribunal_sigla, datajud_id)
            """
        )
    )
    updated = connection.execute(
        text(
            """
            UPDATE alembic_version
            SET version_num = :target_revision
            WHERE version_num = :source_revision
            """
        ),
        {"source_revision": SOURCE_REVISION, "target_revision": TARGET_REVISION},
    )
    if updated.rowcount != 1:
        raise LegacyBronzeRepairError("Could not atomically stamp the repaired schema.")
    return len(values)


def main() -> None:
    engine = create_engine(DatabaseSettings().database_url)
    with engine.begin() as connection:
        repaired_rows = repair(connection)
    print(f"Repaired {repaired_rows} Bronze extract(s) and stamped {TARGET_REVISION}.")


if __name__ == "__main__":
    main()
