"""ORM mappings for public first-instance e-SAJ rulings and their analysis."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from data_law.infra.database.base import SilverBase


class SilverEsajDecision(SilverBase):
    """A public TJSP first-instance ruling collected from e-SAJ."""

    __tablename__ = "decisao_esaj"
    __table_args__ = (
        Index("ix_decisao_esaj_numero", "numero_processo"),
        Index("ix_decisao_esaj_assunto", "assunto_nome"),
        {"schema": "silver"},
    )

    documento: Mapped[str] = mapped_column(Text, primary_key=True)
    numero_processo: Mapped[str] = mapped_column(Text, nullable=False)
    classe_nome: Mapped[str | None] = mapped_column(Text)
    assunto_nome: Mapped[str | None] = mapped_column(Text)
    magistrado: Mapped[str | None] = mapped_column(Text)
    comarca: Mapped[str | None] = mapped_column(Text)
    vara: Mapped[str | None] = mapped_column(Text)
    data_disponibilizacao: Mapped[date | None] = mapped_column(Date)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    coletado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SilverEsajDecisionAnalysis(SilverBase):
    """Structured interpretation of a collected e-SAJ ruling."""

    __tablename__ = "decisao_esaj_analise"
    __table_args__ = (
        CheckConstraint(
            "resultado IN ('procedente', 'improcedente', 'parcial', 'extinto', "
            "'homologado', 'indefinido')"
        ),
        CheckConstraint(
            "favorecido IN ('polo_ativo', 'polo_passivo', 'ambos', 'nenhum')"
        ),
        {"schema": "silver"},
    )

    documento: Mapped[str] = mapped_column(
        Text,
        ForeignKey("silver.decisao_esaj.documento", ondelete="CASCADE"),
        primary_key=True,
    )
    polo_ativo: Mapped[str | None] = mapped_column(Text)
    polo_passivo: Mapped[str | None] = mapped_column(Text)
    tese_polo_ativo: Mapped[str | None] = mapped_column(Text)
    tese_polo_passivo: Mapped[str | None] = mapped_column(Text)
    tese_julgador: Mapped[str | None] = mapped_column(Text)
    entendimento: Mapped[str | None] = mapped_column(Text)
    resultado: Mapped[str] = mapped_column(Text, nullable=False)
    favorecido: Mapped[str] = mapped_column(Text, nullable=False)
    trecho_dispositivo: Mapped[str | None] = mapped_column(Text)
    metodo: Mapped[str] = mapped_column(Text, nullable=False)
    analisado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SilverEsajDecisionFoundation(SilverBase):
    """Legal grounds extracted from a collected e-SAJ ruling."""

    __tablename__ = "decisao_esaj_fundamento"
    __table_args__ = (
        CheckConstraint(
            "categoria IN ('precedente', 'jurisprudencia', 'legislacao', 'doutrina')"
        ),
        Index(
            "ix_decisao_esaj_fundamento_identificador",
            "categoria",
            "identificador",
        ),
        {"schema": "silver"},
    )

    documento: Mapped[str] = mapped_column(
        Text,
        ForeignKey("silver.decisao_esaj.documento", ondelete="CASCADE"),
        primary_key=True,
    )
    categoria: Mapped[str] = mapped_column(Text, primary_key=True)
    identificador: Mapped[str] = mapped_column(Text, primary_key=True)
    trecho: Mapped[str] = mapped_column(Text, nullable=False)
