import os
import subprocess
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_DIRECTORY = Path(__file__).resolve().parents[2]
HEAD_REVISION = "20261203_09"


@pytest.mark.integration
def test_legacy_repair_upgrades_a_populated_revision_one_database() -> None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL não configurada para teste de integração")

    target_database = f"datalaw_legacy_repair_{uuid.uuid4().hex}"
    parsed_url = make_url(database_url)
    target_url = parsed_url.set(database=target_database).render_as_string(
        hide_password=False
    )
    admin_url = parsed_url.set(database="postgres").render_as_string(
        hide_password=False
    )
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    target_engine = None

    with admin_engine.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{target_database}"'))

    command_environment = {**os.environ, "DATABASE_URL": target_url}
    try:
        subprocess.run(
            ["uv", "run", "alembic", "upgrade", "20260921_01"],
            check=True,
            cwd=BACKEND_DIRECTORY,
            env=command_environment,
        )
        target_engine = create_engine(target_url)
        with target_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO bronze.datajud_extract
                        (id, tribunal_alias, tribunal_sigla, source_file,
                         extracted_at, payload)
                    VALUES
                        ('00000000-0000-0000-0000-000000000001', 'api_publica_tjsp',
                         'TJSP', 'raw/tjsp/legacy.json', now(), CAST(:payload AS jsonb))
                    """
                ),
                {"payload": '{"id":"TJSP_LEGACY_1","movimentos":[]}'},
            )

        subprocess.run(
            ["./infra/repair_legacy_bronze_v1.sh"],
            check=True,
            cwd=BACKEND_DIRECTORY,
            env=command_environment,
        )
        with target_engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
            repaired = connection.execute(
                text(
                    """
                    SELECT datajud_id, payload_hash
                    FROM bronze.datajud_extract
                    """
                )
            ).one()

        assert revision == HEAD_REVISION
        assert repaired.datajud_id == "TJSP_LEGACY_1"
        assert len(repaired.payload_hash) == 64
    finally:
        if target_engine is not None:
            target_engine.dispose()
        with admin_engine.connect() as connection:
            connection.execute(
                text(
                    """
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = :database_name AND pid <> pg_backend_pid()
                    """
                ),
                {"database_name": target_database},
            )
            connection.execute(text(f'DROP DATABASE IF EXISTS "{target_database}"'))
        admin_engine.dispose()
