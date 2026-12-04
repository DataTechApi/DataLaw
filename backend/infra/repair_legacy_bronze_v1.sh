#!/usr/bin/env bash
# Recover a legacy database at revision 20260921_01, then finish its upgrade.
set -Eeuo pipefail

uv run python -m data_law.infra.database.legacy_bronze_repair
uv run alembic upgrade head
