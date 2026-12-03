"""Collect public TJSP first-instance rulings (e-SAJ cjpg) into silver.decisao_esaj.

Examples:
    uv run python -m data_law.ingestion.esaj --processo 1000044-91.2022.8.26.0014
    uv run python -m data_law.ingestion.esaj --assunto "Indenização por Dano Moral" --paginas 3
    uv run python -m data_law.ingestion.esaj --temas 8 --paginas 2

The collector only reads public pages, waits between requests, skips cases
marked as confidential in Silver and never stores a result without full text.
"""

import argparse
import html
import logging
import re
import time
from dataclasses import dataclass
from datetime import date, datetime

import requests
from sqlalchemy import text

from data_law.infra.database.session import SessionFactory, create_session_factory

logger = logging.getLogger(__name__)

BASE_URL = "https://esaj.tjsp.jus.br/cjpg/"
CNJ = re.compile(r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}")
PAUSE_SECONDS = 3.0
_FIELD = re.compile(r"<strong>\s*([^<:]+?)\s*:\s*</strong>\s*([^<]*)", re.S)
_HIDDEN = re.compile(r'<div align="justify" style="display:\s*none;?">', re.I)
_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<\s*(br|/p|p)\b[^>]*>", re.I)


@dataclass(frozen=True)
class Decisao:
    documento: str
    numero_processo: str
    classe_nome: str | None
    assunto_nome: str | None
    magistrado: str | None
    comarca: str | None
    vara: str | None
    data_disponibilizacao: date | None
    texto: str


def _clean(fragment: str) -> str:
    fragment = _BREAK.sub("\n", fragment)
    value = html.unescape(_TAG.sub(" ", fragment))
    lines = (" ".join(line.split()) for line in value.splitlines())
    return "\n".join(line for line in lines if line)


def parse_page(page: str) -> tuple[list[Decisao], bool]:
    """Return the rulings with full text on a results page and whether a next page exists."""
    decisions = []
    for row in page.split('<tr class="fundocinza1">')[1:]:
        hidden = _HIDDEN.search(row)
        number = CNJ.search(row)
        doc = re.search(r'title="Visualizar Inteiro Teor"\s+name="([^"]+)"', row)
        if not (hidden and number and doc):
            continue  # Short register without the ruling text: nothing to analyse.
        body = row[hidden.end():row.find("</div>", hidden.end())]
        fields = {k.strip(): " ".join(html.unescape(v).split()) for k, v in _FIELD.findall(row[: hidden.start()])}
        published = fields.get("Data de Disponibilização")
        texto = _clean(body)
        if len(texto) < 200:
            continue
        decisions.append(
            Decisao(
                documento=doc.group(1),
                numero_processo=number.group(0),
                classe_nome=fields.get("Classe") or None,
                assunto_nome=fields.get("Assunto") or None,
                magistrado=fields.get("Magistrado") or None,
                comarca=fields.get("Comarca") or None,
                vara=fields.get("Vara") or None,
                data_disponibilizacao=(
                    datetime.strptime(published, "%d/%m/%Y").date() if published else None
                ),
                texto=texto,
            )
        )
    return decisions, 'title="Próxima página"' in page


class EsajClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "DataLaw/1.0 (projeto academico Fatec)"
        self._last = 0.0

    def _get(self, path: str, params: dict) -> str:
        wait = PAUSE_SECONDS - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        try:
            response = self.session.get(BASE_URL + path, params=params, timeout=90)
        except requests.Timeout:
            time.sleep(10)
            response = self.session.get(BASE_URL + path, params=params, timeout=120)
        self._last = time.monotonic()
        response.raise_for_status()
        page = response.content.decode("utf-8", errors="replace")
        if "captcha" in page.lower() and "fundocinza1" not in page:
            raise RuntimeError("O e-SAJ pediu verificação (CAPTCHA). Coleta interrompida.")
        return page

    def search(self, params: dict, pages: int) -> list[Decisao]:
        base = {"conversationId": "", "dadosConsulta.pesquisaLivre": "", "tipoNumero": "UNIFICADO",
                "dadosConsulta.ordenacao": "DESC"}
        found, has_next = parse_page(self._get("pesquisar.do", {**base, **params}))
        page = 1
        while has_next and page < pages:
            page += 1
            more, has_next = parse_page(self._get("trocarDePagina.do", {"pagina": page}))
            found.extend(more)
        return found

    def by_number(self, number: str) -> list[Decisao]:
        return self.search(
            {"numeroDigitoAnoUnificado": number[:15], "foroNumeroUnificado": number[-4:],
             "dadosConsulta.nuProcesso": number},
            pages=3,
        )

    def by_subject(self, code: int, name: str, pages: int) -> list[Decisao]:
        return self.search(
            {"assuntoTreeSelection.values": str(code), "assuntoTreeSelection.text": name,
             "dadosConsulta.pesquisaLivre": '"Procedimento Comum Cível"'}, pages
        )


def save(factory: SessionFactory, decisions: list[Decisao]) -> int:
    saved = 0
    with factory() as session, session.begin():
        for d in decisions:
            confidential = session.scalar(
                text("""
                    SELECT EXISTS (SELECT 1 FROM silver.processo
                    WHERE tribunal_sigla = 'TJSP' AND nivel_sigilo > 0
                      AND numero_processo IN (:n, translate(:n, '.-', '')))
                """),
                {"n": d.numero_processo},
            )
            if confidential:
                continue
            session.execute(
                text("""
                    INSERT INTO silver.decisao_esaj
                        (documento, numero_processo, classe_nome, assunto_nome, magistrado,
                         comarca, vara, data_disponibilizacao, texto, coletado_em)
                    VALUES (:documento, :numero_processo, :classe_nome, :assunto_nome, :magistrado,
                            :comarca, :vara, :data_disponibilizacao, :texto, now())
                    ON CONFLICT (documento) DO UPDATE SET
                        texto = excluded.texto, assunto_nome = excluded.assunto_nome,
                        classe_nome = excluded.classe_nome, coletado_em = now()
                """),
                d.__dict__,
            )
            saved += 1
    return saved


def _subjects(factory: SessionFactory, name: str | None, limit: int) -> list[tuple[int, str]]:
    with factory() as session:
        rows = session.execute(
            text("""
                SELECT a.codigo, a.nome
                FROM silver.processo_assunto a JOIN silver.processo p ON p.id = a.processo_id
                WHERE p.tribunal_sigla = 'TJSP' AND coalesce(p.nivel_sigilo, 0) = 0
                  AND a.codigo IS NOT NULL AND nullif(trim(a.nome), '') IS NOT NULL
                  AND (CAST(:name AS text) IS NULL OR a.nome ILIKE '%' || :name || '%')
                  AND p.classe_nome NOT ILIKE '%Fiscal%' AND p.classe_nome NOT ILIKE '%Criminal%'
                GROUP BY a.codigo, a.nome ORDER BY count(*) DESC LIMIT :limit
            """),
            {"name": name, "limit": limit},
        ).all()
    return [(int(code), subject) for code, subject in rows]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--processo", help="Número CNJ com máscara")
    target.add_argument("--assunto", help="Nome (ou parte) do assunto TPU já presente na Silver")
    target.add_argument("--temas", type=int, help="Coleta os N assuntos cíveis com mais processos")
    parser.add_argument("--paginas", type=int, default=1, help="Páginas de 10 resultados por assunto")
    args = parser.parse_args()

    factory = create_session_factory()
    client = EsajClient()
    total = 0
    if args.processo:
        total = save(factory, client.by_number(args.processo))
    else:
        subjects = _subjects(factory, args.assunto, 1 if args.assunto else args.temas)
        for code, name in subjects:
            try:
                decisions = client.by_subject(code, name, args.paginas)
            except RuntimeError:
                raise
            except requests.RequestException as exc:
                logger.warning("Falha ao consultar %s: %s", name, exc)
                continue
            count = save(factory, decisions)
            total += count
            logger.info("%s (%s): %s sentenças com texto", name, code, count)
    print(f"Sentenças gravadas: {total}")


if __name__ == "__main__":
    main()
