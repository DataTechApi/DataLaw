"""Store public TJSP first-instance rulings from e-SAJ and their structured analysis.

Revision ID: 20261203_09
Revises: 20261113_08
"""

from alembic import op

revision = "20261203_09"
down_revision = "20261113_08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE silver.decisao_esaj (
            documento text PRIMARY KEY,
            numero_processo text NOT NULL,
            classe_nome text,
            assunto_nome text,
            magistrado text,
            comarca text,
            vara text,
            data_disponibilizacao date,
            texto text NOT NULL,
            coletado_em timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_decisao_esaj_numero ON silver.decisao_esaj (numero_processo)")
    op.execute("CREATE INDEX ix_decisao_esaj_assunto ON silver.decisao_esaj (assunto_nome)")
    op.execute("""
        CREATE TABLE silver.decisao_esaj_analise (
            documento text PRIMARY KEY
                REFERENCES silver.decisao_esaj (documento) ON DELETE CASCADE,
            polo_ativo text,
            polo_passivo text,
            tese_polo_ativo text,
            tese_polo_passivo text,
            tese_julgador text,
            entendimento text,
            resultado text NOT NULL CHECK (resultado IN
                ('procedente', 'improcedente', 'parcial', 'extinto',
                 'homologado', 'indefinido')),
            favorecido text NOT NULL CHECK (favorecido IN
                ('polo_ativo', 'polo_passivo', 'ambos', 'nenhum')),
            trecho_dispositivo text,
            metodo text NOT NULL,
            analisado_em timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE silver.decisao_esaj_fundamento (
            documento text NOT NULL
                REFERENCES silver.decisao_esaj (documento) ON DELETE CASCADE,
            categoria text NOT NULL CHECK (categoria IN
                ('precedente', 'jurisprudencia', 'legislacao', 'doutrina')),
            identificador text NOT NULL,
            trecho text NOT NULL,
            PRIMARY KEY (documento, categoria, identificador)
        )
    """)
    op.execute("""
        CREATE INDEX ix_decisao_esaj_fundamento_identificador
            ON silver.decisao_esaj_fundamento (categoria, identificador)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE silver.decisao_esaj_fundamento")
    op.execute("DROP TABLE silver.decisao_esaj_analise")
    op.execute("DROP TABLE silver.decisao_esaj")
