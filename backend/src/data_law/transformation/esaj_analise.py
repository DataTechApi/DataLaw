"""Structured analysis of e-SAJ rulings: thesis, holding, result and legal grounds.

For each ruling in silver.decisao_esaj it extracts, from the text itself:
1. the thesis of each party (plaintiff side and defendant side) and of the judge;
2. the holding adopted in the decision;
3. the result and which side it favours;
4. the grounds cited: precedents, case law, legislation and legal doctrine.

The extraction is rule based (Portuguese ruling structure and citation patterns).
Every field keeps the sentence it came from, so a reviewer can check it.

    uv run python -m data_law.transformation.esaj_analise
"""

import re
from dataclasses import dataclass, field

from sqlalchemy import text

from data_law.infra.database.session import SessionFactory, create_session_factory

METODO = "regras-v1"
MAX_SENTENCE = 420

ACTIVE = ("Requerente", "Requerentes", "Autor", "Autora", "Autores", "Exequente", "Exequentes",
          "Embargante", "Embargantes", "Impetrante", "Reclamante", "Impugnante", "Promovente")
PASSIVE = ("Requerido", "Requerida", "Requeridos", "Requeridas", "Réu", "Ré", "Réus", "Executado",
           "Executada", "Executados", "Embargado", "Embargada", "Impetrado", "Reclamado", "Reclamada",
           "Impugnado", "Impugnada", "Promovido", "Promovida")
_HEADER = re.compile(r"^\s*(" + "|".join(ACTIVE + PASSIVE) + r")\s*:\s*(.+)$", re.M)
_ABBREV = re.compile(
    r"\b(fls?|arts?|Rel|Des|Min|Dr|Dra|Sr|Sra|n|nº|inc|p|pp|ed|v|cf|S\.A|Ltda|Exmo|Exma|Proc|Ap|Agr|Res|Resp|ss)\.",
    re.I)
_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ\"“(])|\n+")
_END_REPORT = re.compile(r"(É o (breve )?relat[óo]rio|Relatei|Dispensado o relat[óo]rio|FUNDAMENTO E DECIDO|"
                         r"Fundamento e decido|D\s?E\s?C\s?I\s?D\s?O|Decido\.|Passo a decidir|"
                         r"É o que (?:importa|cumpria) relatar)", re.I)
_DISPOSITIVE = re.compile(r"(Ante o exposto|Diante do exposto|Posto isso|Isto posto|Pelo exposto|Do exposto|"
                          r"Em face do exposto|Diante disso|Ante o quadro|Por todo o exposto|Por tais razões|"
                          r"Por essas razões|Pelo que)", re.I)

_ACTIVE_CLAIM = re.compile(r"\b(alega|alegou|alegam|sustenta|sustentou|aduz|aduziu|afirma|afirmou|argumenta|"
                           r"pretende|requer|requereu|requerem|pleiteia|pleiteou|postula|postulou|pede|pediu|"
                           r"insurg|narra|narrou|relata|relatou|Trata-se de|Cuida-se de|ajuizou|ajuizad|"
                           r"propôs|proposta por|opôs|opuseram|ingressou)", re.I)
_DEFENSE = re.compile(r"\b(contest|impugn|em (?:sua )?defesa|defendeu|arguiu|arguindo|refutou|resistiu|"
                      r"preliminar|manifestou-se|não se opôs|concordou|apresentou resposta)", re.I)
_HOLDING = [
    (3, re.compile(r"\b(com razão|sem razão|assiste razão|não assiste razão|razão assiste|"
                   r"merece (?:prosperar|acolhimento|guarida)|não merece|deve ser (?:acolhid|rejeitad|julgad))", re.I)),
    (3, re.compile(r"\b(de rigor|impõe-se|é procedente|é improcedente|procede o pedido|improcede)", re.I)),
    (2, re.compile(r"\b(restou (?:comprovad|demonstrad|evidenciad|caracterizad)|não restou|não (?:há|houve) "
                   r"(?:prova|comprovação)|não comprov|ficou (?:comprovad|demonstrad))", re.I)),
    (2, re.compile(r"\b(configur|caracteriz|dever de indenizar|responsabilidade|é devid|indevid|inexigív|"
                   r"abusiv|ilícit|nexo causal|dano moral)", re.I)),
    (1, re.compile(r"\b(entendo|conclui-se|verifica-se|resta claro|evidente|inequívoc|forçoso)", re.I)),
]
_ARGUMENT = re.compile(r"(sustent|aleg|aduz|argu|afirm|defend|refut|impugn|requer|pugn|negou|nega|"
                       r"inexist|ausência|não houve|não há|culpa exclusiva|ilegitimidade|prescri|decad)", re.I)
_PROCEDURAL = re.compile(r"^(Sustent|Aleg|Aduz|Afirm|Argument|Requer|Pugn)|julgamento antecipado|produção de "
                         r"(?:outras )?provas|gratuidade|preliminar|competência|tempestiv|intime-se|cite-se|"
                         r"custas|honorários", re.I)
_JUDGE_THESIS = re.compile(r"\b(Nesse sentido|Neste sentido|Assim já decidiu|conforme (?:entendimento|"
                           r"jurisprudência|orientação)|é pacífic|entendimento (?:consolidado|firmado|pacificado|"
                           r"sedimentado)|jurisprudência|Súmula|Tema|precedente|firmou|consolidou|"
                           r"a teor do|nos termos d[oa] art)", re.I)

COURTS = {"superior tribunal de justiça": "STJ", "supremo tribunal federal": "STF",
          "tribunal de justiça": "TJSP", "c. stj": "STJ", "e. stj": "STJ"}
CODES = {"código de processo civil": "CPC", "código civil": "CC", "código de defesa do consumidor": "CDC",
         "constituição federal": "CF", "código tributário nacional": "CTN", "consolidação das leis do trabalho": "CLT",
         "estatuto da criança e do adolescente": "ECA"}
_NUM = r"(?:n[º°.o]*\s*)?"
_PRECEDENT = [
    (re.compile(r"Súmula\s+(Vinculante\s+)?" + _NUM + r"(\d+)(?:\s*(?:,\s*)?(?:do|da|/)\s*(?:C\.\s*|E\.\s*|Col\.\s*)?"
                r"(STJ|STF|TJSP|TST|Superior Tribunal de Justiça|Supremo Tribunal Federal|Tribunal de Justiça))?", re.I),
     lambda m: f"Súmula {'Vinculante ' if m[1] else ''}{m[2]}" + (f" {COURTS.get(m[3].lower(), m[3].upper())}" if m[3] else "")),
    (re.compile(r"Tema\s+(?:Repetitivo\s+|de Repercussão Geral\s+)?" + _NUM + r"(\d{1,4}(?:\.\d{3})?)\b"
                r"(?:\s*(?:,\s*)?(?:do|da|/)\s*(?:C\.\s*|E\.\s*)?(STJ|STF|Superior Tribunal de Justiça|Supremo Tribunal Federal))?", re.I),
     lambda m: f"Tema {m[1].replace('.', '')}" + (f" {COURTS.get(m[2].lower(), m[2].upper())}" if m[2] else "")),
    (re.compile(r"\b(IRDR|IAC|Incidente de Resolução de Demandas Repetitivas)\s+" + _NUM + r"([\d.\-/]{2,})", re.I),
     lambda m: f"IRDR {m[2]}" if "irdr" in m[1].lower() or "incidente" in m[1].lower() else f"IAC {m[2]}"),
    (re.compile(r"\b(ADI|ADC|ADPF|ADIn)\s+" + _NUM + r"(\d[\d.]*)"), lambda m: f"{m[1].replace('ADIn', 'ADI')} {m[2].replace('.', '')}"),
    (re.compile(r"Argui[çc][ãa]o de Inconstitucionalidade\s+" + _NUM + r"([\d.\-]+\d)", re.I),
     lambda m: f"Arguição de Inconstitucionalidade {m[1]}"),
]
_CASE_LAW = [
    (re.compile(r"\b((?:AgInt|AgRg|EDcl)\s+no\s+(?:REsp|AREsp|RE|ARE)|REsp|AREsp|RE|ARE|RHC|HC)\s+"
                + _NUM + r"(\d[\d.\-]*\d(?:\s*/\s*[A-Z]{2})?)"),
     lambda m: f"{m[1]} {re.sub(r'\s+', '', m[2])}"),
    (re.compile(r"\b(Apela[çc][ãa]o(?:\s+C[íi]vel)?|Agravo de Instrumento|Recurso Inominado(?:\s+C[íi]vel)?|"
                r"Embargos de Declara[çc][ãa]o(?:\s+C[íi]vel)?)\s*" + _NUM + r"(\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4})", re.I),
     lambda m: f"{m[1].split()[0].capitalize()} {m[2]}"),
]
_LAW = [
    (re.compile(r"\bLei(?:\s+(?:Federal|Estadual|Complementar|Municipal))?\s+" + _NUM + r"(\d[\d.]*/\d{2,4})", re.I),
     lambda m: f"Lei {m[1]}"),
    (re.compile(r"\bart(?:igo|igos|s?\.)\s*(\d+[A-Zº°]?)(?:[^.;]{0,80}?)\s+d[oa]\s+(Código de Processo Civil|Código Civil|"
                r"Código de Defesa do Consumidor|Constituição Federal|Código Tributário Nacional|"
                r"Consolidação das Leis do Trabalho|Estatuto da Criança e do Adolescente|CPC|CDC|CTN|CLT|ECA|CF|CC)\b", re.I),
     lambda m: f"art. {m[1].rstrip('º°')} {CODES.get(m[2].lower(), m[2].upper())}"),
]
_NAME = r"[A-ZÁÉÍÓÚÂÊÔÃÕ][a-záéíóúâêôãõç]+(?:\s+(?:de|da|do|dos|das|e)?\s*[A-ZÁÉÍÓÚÂÊÔÃÕ][a-záéíóúâêôãõç]+){1,4}"
_DOCTRINE = [
    (re.compile(r"\b(?:lição|ensina|ensinam|leciona|lecionam|ensinamento|magistério|escólio|preleciona|"
                r"doutrina|obra|observa|anota|explica)\s+(?:de\s+|do\s+|da\s+|o\s+|a\s+)?(?:(?:Professor[a]?|"
                r"jurista|doutrinador[a]?|mestre|Min\.|Ministro)\s+)?(" + _NAME + r")"), lambda m: m[1]),
    (re.compile(r"\b([A-ZÁÉÍÓÚÂÊÔÃÕÇ]{3,}(?:\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}){0,2}),\s+(" + _NAME.replace("{1,4}", "{0,3}")
                + r")\.\s+[^.]{3,160}\.\s+(?:\d+\.?\s*ed|São Paulo|Rio de Janeiro|Salvador|Belo Horizonte|Editora|"
                r"Revista dos Tribunais|Saraiva|Forense|Atlas|Malheiros|JusPodivm|Método)"),
     lambda m: f"{m[2]} {m[1].title()}"),
]
_NOT_AUTHOR = re.compile(r"^(Código|Lei|Superior|Supremo|Tribunal|Constituição|Súmula|Tema|Justiça|Estado|"
                         r"Fazenda|Município|Ministério|Poder|Banco|Câmara|Corte|Egrégio|Colendo|Turma|Vara|"
                         r"Direito|Primeira|Segunda|Terceira|Quarta|Quinta|Seção)")


_UPPER_NAME = re.compile(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}(?:\s+(?:D[AEO]S?|E)?\s*[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}){2,7}\b")
_LEGAL_WORDS = {"JULGO", "PROCEDENTE", "PROCEDENTES", "IMPROCEDENTE", "IMPROCEDENTES", "PARCIALMENTE", "EMBARGOS",
                "EXECUÇÃO", "FISCAL", "ACOLHO", "REJEITO", "IMPUGNAÇÃO", "CUMPRIMENTO", "SENTENÇA", "FAZENDA",
                "ESTADO", "PAULO", "MUNICÍPIO", "INCIDENTE", "INCONSTITUCIONALIDADE", "PEDIDO", "PEDIDOS", "AÇÃO",
                "TERCEIRO", "EXTINTO", "EXTINTA", "PROCESSO", "BANCO", "LTDA", "S.A", "SA", "EIRELI", "ME", "EPP",
                "COMÉRCIO", "SERVIÇOS", "SEGUROS", "IRMANDADE", "SANTA", "CASA", "UNIÃO", "INSS", "INSTITUTO",
                "COMPANHIA", "CIA", "EMPRESA", "PREFEITURA", "HOMOLOGO", "MÉRITO", "RESOLUÇÃO", "DOCUMENTO",
                "ASSINADO", "DIGITALMENTE", "LEI", "TERMOS", "CONFORME", "IMPRESSÃO", "MARGEM", "DIREITA"}


@dataclass
class Analise:
    polo_ativo: str | None = None
    polo_passivo: str | None = None
    tese_polo_ativo: str | None = None
    tese_polo_passivo: str | None = None
    tese_julgador: str | None = None
    entendimento: str | None = None
    resultado: str = "indefinido"
    favorecido: str = "nenhum"
    trecho_dispositivo: str | None = None
    fundamentos: list[tuple[str, str, str]] = field(default_factory=list)


def _sentences(block: str) -> list[str]:
    protected = _ABBREV.sub(lambda m: m.group(0).replace(".", "§"), block)
    parts = (" ".join(p.split()).replace("§", ".") for p in _SPLIT.split(protected))
    return [p for p in parts if len(p) > 25]


def _short(sentence: str | None) -> str | None:
    if not sentence:
        return None
    return sentence if len(sentence) <= MAX_SENTENCE else sentence[:MAX_SENTENCE].rsplit(" ", 1)[0] + "…"


def _mask(value: str | None, names: list[str]) -> str | None:
    """Replace party names (taken from the header) with their procedural role."""
    if not value:
        return value
    for name, role in names:
        value = re.sub(re.escape(name), role.lower(), value, flags=re.I)
    def upper(m: re.Match) -> str:
        words = set(re.findall(r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ]+", m.group(0)))
        return m.group(0) if words & _LEGAL_WORDS else "[parte]"

    def person(m: re.Match) -> str:
        name = m.group(0)
        if _NOT_PERSON.match(name) or set(name.upper().split()) & _LEGAL_WORDS:
            return name
        return "[parte]"

    value = _UPPER_NAME.sub(upper, value)
    return _PERSON_NAME.sub(person, value)


_PERSON_NAME = re.compile(r"(?<![\wÀ-ú])[A-ZÁÉÍÓÚÂÊÔ][a-záéíóúâêôãõç]+(?:\s+(?:de|da|do|dos|das|e)?\s*"
                          r"[A-ZÁÉÍÓÚÂÊÔ][a-záéíóúâêôãõç]+){2,5}")
_NOT_PERSON = re.compile(r"^(Código|Lei|Superior|Supremo|Tribunal|Constituição|Súmula|Tema|Justiça|Estado|Fazenda|"
                         r"Município|Ministério|Poder|Banco|Caixa|Câmara|Corte|Egrégio|Colendo|Turma|Vara|Direito|"
                         r"Primeira|Segunda|Terceira|Quarta|Quinta|Seção|Juizado|Colégio|Termo|Conselho|Instituto|"
                         r"Companhia|Cia|Empresa|Universidade|Fundo|Fundação|Associação|Cooperativa|Agência|"
                         r"Departamento|Secretaria|Prefeitura|Governo|União|Defensoria|Procuradoria|Serasa|Boa|"
                         r"Santa|São|Rio|Belo|Porto|Campo|Mato|Espírito|Minas|Distrito|Recurso|Apelação|Agravo|"
                         r"Embargos|Ação|Processo|Classe|Assunto|Nesse|Neste|Assim|Ante|Diante|Posto|Isto|Pelo|"
                         r"Com|Sem|No|Na|Em|De|Da|Do|Por|Para|Conforme|Segundo|Tal|Essa|Esse|Este|Esta|Não|Sim)\b")


def _sections(body: str) -> tuple[str, str, str]:
    end = _END_REPORT.search(body)
    disp = None
    for disp in _DISPOSITIVE.finditer(body):
        pass
    report_end = end.end() if end else 0
    disp_start = disp.start() if disp and disp.start() > report_end else int(len(body) * 0.75)
    return body[:report_end], body[report_end:disp_start], body[disp_start:]


def _result(disp: str) -> tuple[str, str]:
    low = disp.lower()
    found = set()
    for m in re.finditer(r"\b(?:julgo|julgar|julgou)\s+(parcialmente\s+)?(procedentes?|improcedentes?)", low):
        found.add("parcial" if m[1] else ("improcedente" if m[2].startswith("im") else "procedente"))
    if re.search(r"\bacolho\s+(?:em parte|parcialmente)|\bacolho\s+parcialmente", low):
        found.add("parcial")
    impugnation = "impugna" in low
    if re.search(r"\bacolho\b", low) and "parcial" not in found:
        found.add("acolho")
    if re.search(r"\brejeito\b", low):
        found.add("rejeito")
    if "parcial" in found or {"procedente", "improcedente"} <= found:
        return "parcial", "ambos"
    if "procedente" in found:
        return "procedente", "polo_ativo"
    if "improcedente" in found:
        return "improcedente", "polo_passivo"
    if "acolho" in found:
        return "procedente", "polo_passivo" if impugnation else "polo_ativo"
    if "rejeito" in found:
        return "improcedente", "polo_ativo" if impugnation else "polo_passivo"
    if re.search(r"homolog\w*[^.]{0,80}acordo|acordo[^.]{0,80}homolog", low):
        return "homologado", "nenhum"
    if re.search(r"\bextint|\bextingo|\bjulgo extinta", low):
        return "extinto", "nenhum"
    return "indefinido", "nenhum"


def _grounds(body: str) -> list[tuple[str, str, str]]:
    found: dict[tuple[str, str], str] = {}

    def context(start: int, end: int) -> str:
        left = max(body.rfind(".", 0, max(start - 1, 0)), body.rfind("\n", 0, start)) + 1
        right_dot = body.find(".", end)
        right = min(x for x in (right_dot if right_dot != -1 else len(body), end + 220, len(body)))
        return _short(" ".join(body[left:right + 1].split())) or ""

    for category, rules in (("precedente", _PRECEDENT), ("jurisprudencia", _CASE_LAW),
                            ("legislacao", _LAW), ("doutrina", _DOCTRINE)):
        for pattern, build in rules:
            for m in pattern.finditer(body):
                ident = " ".join(build(m).split())
                if category == "doutrina" and _NOT_AUTHOR.match(ident):
                    continue
                if category == "legislacao" and ident.startswith("Lei 11.419/2006"):
                    continue  # Digital signature footer, not a ground of the decision.
                found.setdefault((category, ident[:200]), context(m.start(), m.end()))
    return [(c, i, t) for (c, i), t in found.items()]


def analyse(texto: str) -> Analise:
    result = Analise()
    names = []
    for m in _HEADER.finditer(texto):
        role, party = m[1], m[2].strip(" '\"")
        if role in ACTIVE and not result.polo_ativo:
            result.polo_ativo = role
        elif role in PASSIVE and not result.polo_passivo:
            result.polo_passivo = role
        for single in re.split(r"\s+e\s+outr[oa]s?$", party)[:1]:
            if len(single) > 4:
                names.append((single, role))
    body = texto
    vistos = re.search(r"\bV\s?I\s?S\s?T\s?O\s?S\b\.?", texto, re.I)
    if vistos:
        body = texto[vistos.end():]
    footer = body.find("DOCUMENTO ASSINADO DIGITALMENTE")
    if footer > 0:
        body = body[:footer]

    report, reasons, disp = _sections(body)
    report_sentences = _sentences(report) if report.strip() else []
    reason_sentences = _sentences(reasons)

    defense_at = next((i for i, s in enumerate(report_sentences) if _DEFENSE.search(s)), None)
    active_pool = report_sentences[:defense_at] if defense_at is not None else report_sentences
    result.tese_polo_ativo = next((s for s in active_pool if _ACTIVE_CLAIM.search(s)), None)
    if defense_at is not None:
        window = report_sentences[defense_at:defense_at + 4]
        argued = [s for s in window if _ARGUMENT.search(s) and len(s) > 70]
        result.tese_polo_passivo = argued[0] if argued else " ".join(window[:2])
    if not result.tese_polo_ativo:  # Report dispensed (small claims): look in the reasoning.
        result.tese_polo_ativo = next((s for s in reason_sentences[:8] if _ACTIVE_CLAIM.search(s)), None)
    if not result.tese_polo_passivo:
        result.tese_polo_passivo = next((s for s in reason_sentences if _DEFENSE.search(s)), None)

    scored = sorted(((sum(w for w, p in _HOLDING if p.search(s)) - (4 if _PROCEDURAL.search(s) else 0), -i, s)
                     for i, s in enumerate(reason_sentences) if len(s) > 60 and not s.endswith(":")),
                    reverse=True)
    if scored and scored[0][0] > 0:
        result.entendimento = scored[0][2]
    result.tese_julgador = next((s for s in reason_sentences
                                 if _JUDGE_THESIS.search(s) and s != result.entendimento and len(s) > 60
                                 and not s.rstrip().endswith(":") and not _PROCEDURAL.search(s)), None)
    if not result.tese_julgador and len(scored) > 1 and scored[1][0] > 0:
        result.tese_julgador = scored[1][2]

    result.resultado, result.favorecido = _result(disp)
    if result.resultado == "indefinido":  # Verdict outside the expected closing section.
        disp = body
        result.resultado, result.favorecido = _result(body)
    verdicts = [s for s in _sentences(disp)
                if re.search(r"\b(julgo|acolho|rejeito|homologo|extingo|julgar)\b", s, re.I)]
    result.trecho_dispositivo = verdicts[0] if verdicts else None
    result.fundamentos = _grounds(body)

    for attr in ("tese_polo_ativo", "tese_polo_passivo", "tese_julgador", "entendimento", "trecho_dispositivo"):
        setattr(result, attr, _mask(_short(getattr(result, attr)), names))
    result.fundamentos = [(c, i, _mask(t, names) or "") for c, i, t in result.fundamentos]
    return result


def analisar_todas(factory: SessionFactory, apenas_novas: bool = False) -> int:
    with factory() as session:
        rows = session.execute(text("""
            SELECT d.documento, d.texto FROM silver.decisao_esaj d
            LEFT JOIN silver.decisao_esaj_analise a ON a.documento = d.documento
            WHERE NOT :novas OR a.documento IS NULL
        """), {"novas": apenas_novas}).all()
    with factory() as session, session.begin():
        for documento, texto in rows:
            a = analyse(texto)
            session.execute(text("DELETE FROM silver.decisao_esaj_fundamento WHERE documento = :d"), {"d": documento})
            session.execute(text("""
                INSERT INTO silver.decisao_esaj_analise
                    (documento, polo_ativo, polo_passivo, tese_polo_ativo, tese_polo_passivo, tese_julgador,
                     entendimento, resultado, favorecido, trecho_dispositivo, metodo, analisado_em)
                VALUES (:documento, :polo_ativo, :polo_passivo, :tese_polo_ativo, :tese_polo_passivo,
                        :tese_julgador, :entendimento, :resultado, :favorecido, :trecho_dispositivo, :metodo, now())
                ON CONFLICT (documento) DO UPDATE SET
                    polo_ativo = excluded.polo_ativo, polo_passivo = excluded.polo_passivo,
                    tese_polo_ativo = excluded.tese_polo_ativo, tese_polo_passivo = excluded.tese_polo_passivo,
                    tese_julgador = excluded.tese_julgador, entendimento = excluded.entendimento,
                    resultado = excluded.resultado, favorecido = excluded.favorecido,
                    trecho_dispositivo = excluded.trecho_dispositivo, metodo = excluded.metodo,
                    analisado_em = now()
            """), {"documento": documento, "metodo": METODO,
                   **{k: v for k, v in a.__dict__.items() if k != "fundamentos"}})
            for categoria, identificador, trecho in a.fundamentos:
                session.execute(text("""
                    INSERT INTO silver.decisao_esaj_fundamento (documento, categoria, identificador, trecho)
                    VALUES (:d, :c, :i, :t) ON CONFLICT DO NOTHING
                """), {"d": documento, "c": categoria, "i": identificador, "t": trecho})
    return len(rows)


def main() -> None:
    total = analisar_todas(create_session_factory())
    print(f"Decisões analisadas: {total}")


if __name__ == "__main__":
    main()
