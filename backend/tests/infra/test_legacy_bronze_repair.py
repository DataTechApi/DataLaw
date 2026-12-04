import hashlib

import pytest

from data_law.infra.database.legacy_bronze_repair import (
    LegacyBronzeRepairError,
    backfill_values,
    canonical_payload_hash,
)


def test_canonical_payload_hash_matches_bronze_ingestion() -> None:
    payload = {"id": "TJSP_1", "movimentos": [{"codigo": 26}]}

    assert (
        canonical_payload_hash(payload)
        == hashlib.sha256(b'{"id":"TJSP_1","movimentos":[{"codigo":26}]}').hexdigest()
    )


def test_backfill_values_uses_payload_id_and_canonical_hash() -> None:
    rows = [
        {
            "id": "extract-1",
            "tribunal_sigla": "TJSP",
            "payload": {"movimentos": [], "id": "TJSP_1"},
        }
    ]

    assert backfill_values(rows) == [
        {
            "id": "extract-1",
            "datajud_id": "TJSP_1",
            "payload_hash": canonical_payload_hash({"id": "TJSP_1", "movimentos": []}),
        }
    ]


@pytest.mark.parametrize(
    "rows",
    [
        [{"id": "extract-1", "tribunal_sigla": "TJSP", "payload": {}}],
        [
            {"id": "extract-1", "tribunal_sigla": "TJSP", "payload": {"id": "1"}},
            {"id": "extract-2", "tribunal_sigla": "TJSP", "payload": {"id": "1"}},
        ],
    ],
)
def test_backfill_values_rejects_data_that_would_be_unsafe(rows: list[dict]) -> None:
    with pytest.raises(LegacyBronzeRepairError):
        backfill_values(rows)
