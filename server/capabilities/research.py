"""Leitura extrativa reproduzível. O material continua sendo uma fonte, não uma ordem."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from datetime import date
from decimal import Decimal

from .extractors import csv_records
from .policy import MAX_FINDINGS, MAX_RELATIONS, decode_json, finding, short

_DATE = re.compile(r"(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})(?!\d)")
_DATE_PREFIX = re.compile(r"^(?:Em\s+)?(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\s*[-–—,:]?\s*", re.I)
_METRIC = re.compile(r"^([\w À-ÿ()-]{2,48})\s*[:=]\s*(-?\d{1,14}(?:[.,]\d{1,6})?)\s*(%|\w{1,18})?\.?$")
_WORD = re.compile(r"[^\W_]{3,}", re.UNICODE)
_IGNORE = frozenset("com como das dos para pelo pela por esta este que uma entre sob sobre fontes fonte arquivo analisar buscar extrair".split())
_NUMBER = re.compile(r"-?[0-9]{1,15}(?:[.,][0-9]{1,8})?")
_ENTITY = (
    r"(?:Instituto|Fundação|Organização|Empresa|Universidade|Agência|Projeto|Companhia|"
    r"Programa|Rede|Laboratório|Comissão|Grupo|Associação|Coletivo|Observatório|"
    r"Boletim|Relatório|Estudo|Consórcio|Prefeitura|Secretaria|Museu|Banco|Escola)"
    r"(?: (?:de |do |da |das |dos )?[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][\w-]{0,25}){1,4}"
)
_RELATION = re.compile(
    rf"^({_ENTITY}) (coordena|financia|publicou|apoia|criou|desenvolve|integra|gerencia|"
    rf"patrocina|organiza|publica|administra|produz|mantém) (?:[oa] )?({_ENTITY})[.!]?$"
)
_EXPLICIT = re.compile(r"^Relação:\s*([\w .&()'-]{1,80})\s*\|\s*([\w -]{1,60})\s*\|\s*([\w .&()'-]{1,80})$", re.I)
_PRIVATE = re.compile(
    r"https?://[^\s<>]+|\b[\w.%+-]{1,64}@[\w.-]{1,200}\.[a-z]{2,30}\b"
    r"|(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)"
    r"|(?<!\d)(?:\+?55[ -]?)?\(?\d{2}\)?[ -]?\d{4,5}[ -]?\d{4}(?!\d)",
    re.IGNORECASE,
)


def _minimize(text: str) -> str:
    # Aplicado antes de dividir cada trecho. O original continua local e íntegro.
    return _PRIVATE.sub("[dado omitido]", text)


def _fold(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold())
                   if not unicodedata.combining(c))


def _terms(value: str) -> set[str]:
    return set(_WORD.findall(_fold(value))) - _IGNORE


def _dates(value: str):
    for hit in _DATE.findall(value):
        try:
            if "/" in hit:
                day, month, year = hit.split("/")
                yield date(int(year), int(month), int(day)).isoformat()
            else:
                yield date.fromisoformat(hit).isoformat()
        except ValueError:
            continue


def _edge(value: str) -> tuple[str, str, str] | None:
    line = _DATE_PREFIX.sub("", value)
    match = _RELATION.fullmatch(line) or _EXPLICIT.fullmatch(line)
    if match:
        subject, predicate, obj = (x.strip() for x in match.groups())
        if (subject and predicate and obj and subject.casefold() != obj.casefold()
                and len(subject) <= 80 and len(obj) <= 80):
            return subject, predicate.lower(), obj
    return None


def _segments(ext: str, text: str, table: list[list[str]]):
    if table:
        for pos, row in enumerate(table[1:], 1):
            entry = " · ".join(_minimize(" ".join(x.split())) for x in row)
            for start in range(0, len(entry), 400):
                yield f"Registro {pos}", entry[start:start + 400]
        return
    page = 0
    row = 0
    for pos, line in enumerate(text.splitlines(), 1):
        value = _minimize(" ".join(line.split()))
        if not value:
            continue
        locator = f"Linha {pos}"
        if ext == ".pdf":
            marker = re.fullmatch(r"\[Página ([0-9]{1,2})\]", value)
            if marker:
                page, row = int(marker[1]), 0
                continue
            row += 1
            locator = f"Página {page} · linha {row}"
        elif ext in {".rss", ".xml", ".atom"}:
            locator = f"Item {pos}"
            value = re.sub(r"^\[Item [0-9]+\]\s*", "", value)
        elif ext == ".docx":
            locator = f"Parágrafo útil {pos}"
        # Linhas muito longas são divididas antes da procura por padrões.
        for start in range(0, len(value), 400):
            yield locator, value[start:start + 400]


def _table_facts(table: list[list[str]]) -> list[dict]:
    size = len(table) - 1
    count = len({tuple(row) for row in table[1:]})
    facts = [finding(
        "Estrutura da tabela",
        f"{size} registros, {len(table[0])} colunas e {size - count} "
        f"{'repetição exata' if size - count == 1 else 'repetições exatas'} de linha.",
        "CSV inteiro",
    )]
    for index, key in enumerate(table[0]):
        values = [_minimize(row[index].strip()) for row in table[1:] if row[index].strip()]
        if len(values) < 2 or not all(_NUMBER.fullmatch(x) for x in values):
            continue
        series = [Decimal(x.replace(",", ".")) for x in values]
        facts.append(finding(
            f"Intervalo numérico · {short(_minimize(key), 50)}",
            f"{len(values)} valores preenchidos entre {min(series)} e {max(series)}. "
            f"Ausências em {size - len(values)} registros. Ponto ou vírgula interpretado como decimal.",
            f"Coluna {index + 1}",
        ))
        if len(facts) == 4:
            break
    return facts


def _classify(value: str) -> str:
    key = _fold(value[:40]).lstrip("#* ")
    if key.startswith(("hipotese:", "hipotese ", "talvez ")):
        return "hypothesis"
    if key.startswith(("inferencia:", "deducao:")):
        return "inference"
    return "claim"


def _title(value: str, classification: str, location: str) -> str:
    if edge := _edge(value):
        prefix = next(_dates(value), "")
        return (f"{prefix} · " if prefix else "") + " ".join(edge)
    if classification in ("hypothesis", "inference"):
        kind = "Hipótese" if classification == "hypothesis" else "Inferência"
        return f"{kind} apresentada pela fonte"
    return f"Trecho em destaque · {location}"


def research(ext: str, text: str, goal: str) -> dict:
    import networkx as nx

    table = csv_records(text) if ext == ".csv" else []
    if ext == ".json":
        decode_json(text)
    requested = _terms(goal)
    graph = nx.MultiDiGraph()
    sources = {}
    seen = Counter()
    metrics = {}
    conflicts = []
    candidates = []

    for index, (location, value) in enumerate(_segments(ext, text, table)):
        if not value.strip():
            continue
        key = value.casefold()
        seen[key] += 1
        if seen[key] > 1:
            continue
        if hit := _METRIC.fullmatch(value):
            label, number, unit = hit.groups()
            metric = (_fold(label.strip()), _fold(unit or ""))
            previous = metrics.get(metric)
            parsed = Decimal(number.replace(",", "."))
            if previous and parsed != previous[0] and len(conflicts) < 2:
                conflicts.append(finding(
                    f"Valores a conciliar · {label.strip()}",
                    f"{previous[0]} e {parsed} aparecem sob o mesmo rótulo. "
                    "Verifique período, unidade e metodologia antes de combinar os dados.",
                    f"{previous[1]} e {location}", classification="hypothesis", confidence="low",
                ))
            metrics.setdefault(metric, (parsed, location))
        dates = list(_dates(value))
        for timestamp in dates:
            sources.setdefault(timestamp, location)
        edge = _edge(value)
        if edge and graph.number_of_edges() < MAX_RELATIONS:
            subject, predicate, obj = edge
            graph.add_edge(subject, obj, key=predicate)
        matching = len(requested & _terms(value))
        classification = _classify(value)
        score = matching * 4 + 2 * bool(edge) + bool(dates) + (classification != "claim")
        if score or len(value) >= 12:
            candidates.append((-score, index, location, value, classification))
    facts = _table_facts(table) if table else []
    if sources:
        lo, hi = min(sources), max(sources)
        detail = f"O texto contém a data {lo}." if lo == hi else (
            f"{len(sources)} datas distintas no conteúdo, de {lo} a {hi}. "
            "As menções podem se referir a períodos diferentes da publicação."
        )
        facts.append(finding(
            "Datas no material", detail,
            sources[lo] if sources[lo] == sources[hi] else f"{sources[lo]} e {sources[hi]}",
        ))
    facts.extend(conflicts)
    repeated = seen.total() - len(seen)
    if not facts or (repeated and not table):
        facts.append(finding(
            "Cobertura de leitura",
            f"{len(text)} caracteres no texto extraído. {len(seen)} segmentos distintos "
            f"e {repeated} repetições após normalizar espaços e caixa.",
            "Texto extraído",
        ))
    # Ordenação relevante para o objetivo, desempate por posição. A classificação
    # diz respeito ao trecho, sem endossar a alegação de uma única fonte.
    for _, _, location, value, classification in sorted(candidates)[:MAX_FINDINGS - len(facts)]:
        facts.append(finding(
            _title(value, classification, location), value, location,
            classification=classification, confidence="low" if classification == "hypothesis" else "medium",
        ))
    relations = [{"subject": src, "predicate": verb, "object": dst}
                 for src, dst, verb in graph.edges(keys=True)]
    components = nx.number_weakly_connected_components(graph)
    dates = "1 data" if len(sources) == 1 else f"{len(sources)} datas distintas"
    groups = "1 grupo" if components == 1 else f"{components} grupos"
    links = "1 relação" if len(relations) == 1 else f"{len(relations)} relações"
    records = "1 registro" if len(facts) == 1 else f"{len(facts)} registros"
    topology = (f"{graph.number_of_nodes()} entidades e {links} em {groups}. "
                "Relações declaradas pela fonte precisam de confirmação."
                if relations else "Nenhuma relação explícita no formato reconhecido.")
    summary = f"{records} de análise e {dates}. {topology} Trechos priorizados pelo objetivo."
    return {"tool": "research", "summary": summary, "findings": facts, "relations": relations}
