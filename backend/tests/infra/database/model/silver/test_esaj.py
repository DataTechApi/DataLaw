from data_law.infra.database.model.silver.esaj import (
    SilverEsajDecision,
    SilverEsajDecisionAnalysis,
    SilverEsajDecisionFoundation,
)


def test_esaj_decision_mapping_matches_silver_schema() -> None:
    table = SilverEsajDecision.__table__

    assert table.schema == "silver"
    assert table.primary_key.columns.keys() == ["documento"]
    assert {index.name for index in table.indexes} == {
        "ix_decisao_esaj_numero",
        "ix_decisao_esaj_assunto",
    }
    assert table.c.coletado_em.server_default is not None


def test_esaj_analysis_mapping_has_cascading_parent_reference() -> None:
    table = SilverEsajDecisionAnalysis.__table__
    foreign_key = next(iter(table.foreign_keys))

    assert table.schema == "silver"
    assert table.primary_key.columns.keys() == ["documento"]
    assert foreign_key.target_fullname == "silver.decisao_esaj.documento"
    assert foreign_key.ondelete == "CASCADE"
    assert table.c.analisado_em.server_default is not None


def test_esaj_foundation_mapping_has_composite_primary_key_and_index() -> None:
    table = SilverEsajDecisionFoundation.__table__
    foreign_key = next(iter(table.foreign_keys))

    assert table.schema == "silver"
    assert table.primary_key.columns.keys() == [
        "documento",
        "categoria",
        "identificador",
    ]
    assert foreign_key.ondelete == "CASCADE"
    assert {index.name for index in table.indexes} == {
        "ix_decisao_esaj_fundamento_identificador"
    }
