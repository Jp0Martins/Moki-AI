"""Conciliação conservadora entre documentos do escopo já autorizado pelo Core."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from unicodedata import combining
from uuid import UUID

from .extractors import csv_records
from .policy import MAX_CHARS, Invalid, decode_json, extension, normalize
from .research import _fold

# Somente palavras de vocabulário fechado chegam ao achado. Os qualificadores
# fazem parte da identidade do evento. Uma reunião não implica outra reunião.
_MONTHS = (
    "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
)
_MONTH_INDEX = {_fold(word): n for n, word in enumerate(_MONTHS, 1)}
_NOUNS = "coleta entrega reunião visita medição vistoria inspeção rodada etapa amostragem audiência oficina avaliação encontro teste ensaio envio treinamento".split()
_ORDINALS = "primeir segund terceir quart quint sext sétim oitav non décim".split()
_EVENTS = {}
for _noun in _NOUNS:
    _suffix = "o" if _noun in ("encontro", "teste", "ensaio", "envio", "treinamento") else "a"
    for _i, _root in enumerate(_ORDINALS, 1):
        _caption = f"{_root}{_suffix} {_noun}"
        _EVENTS[_fold(_caption)] = _EVENTS[f"{_i}{_suffix} {_fold(_noun)}"] = _caption
for _caption in (
    "entrega final",
    "reunião de abertura",
    "reunião de encerramento",
    "início das obras",
    "fim das obras",
):
    _EVENTS[_fold(_caption)] = _caption
_FIELDS = {
    _fold(key): key
    for key in (
        "vagas|vagas disponíveis|vagas previstas|total de vagas|amostras|total de amostras|amostras coletadas|"
        "participantes|total de participantes|inscritos|inscrições|equipes|sensores|sensores ativos|unidades|"
        "pontos de coleta|preço|preço unitário|preço total|orçamento|orçamento previsto|orçamento total|"
        "custo|custo total|investimento|valor total|valor estimado|receita|despesas|quantidade|meta|prazo|"
        "duração|distância|peso|área|capacidade|capacidade máxima|produção|volume|volume total|"
        "temperatura|vazão|turbidez|precipitação|cobertura|taxa|taxa de cobertura|progresso"
    ).split("|")
}
_UNITS = {
    _fold(u): u
    for u in (
        "% °C °F g kg t m km m² km² L mL mg/L dias horas minutos meses unidades vagas amostras pessoas "
        "participantes sensores R$ US$ €"
    ).split()
}
_UNITS.update({"brl": "R$", "usd": "US$", "eur": "€", "h": "horas", "min": "minutos", "un": "unidades"})
_CONTEXT = {
    "projeto",
    "periodo",
    "ano",
    "data",
    "fase",
    "turma",
    "edicao",
    "local",
    "regiao",
    "setor",
    "campanha",
    "municipio",
}
_IDENTIFIERS = {
    "ata",
    "boletim",
    "documento",
    "fonte",
    "registro",
    "dados",
    "notas",
    "nota",
    "anexo",
    "quadro",
    "plano",
    "agenda",
    "relatorio",
    "resumo",
    "tabela",
    "reuniao",
    "coleta",
    "arquivo",
    "oficio",
    "cronograma",
    "calendario",
    "aviso",
    "noticia",
    "amostra",
    "teste",
    "informe",
    "exemplo",
    "ficha",
    "metas",
    "comunicado",
    "planilha",
    "controle",
    "campo",
    "proposta",
    "revisao",
    "versao",
    "indicadores",
    "metricas",
    "eventos",
    "valores",
    "final",
    "parcial",
    "de",
    "do",
    "da",
}
_NUMBER = re.compile(
    r"(?:(r\$|us\$|€|brl|usd|eur) *)?(-?(?:0|[1-9][0-9]{0,6})(?:[.,][0-9]{1,2})?) *([a-z%°$€/2]{1,15})?"
)
_DATE = re.compile(
    r"(?<!\w)(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}|[0-9]{1,2} de [a-z]{4,9}(?: de [0-9]{4})?)(?!\w)"
)
_LEAD = re.compile(
    r"^(?:[oa] )?(?:ata|boletim|relatorio|documento|fonte|comunicado|equipe|cronograma|agenda|plano|edital|nota|aviso|calendario|oficio)"
    r" (?:preve|indica|informa|estabelece|agenda|confirma|define|marca|registra|aponta|programa|estima) (?:que )?"
)
_LINK = re.compile(
    r" (?:fica |esta |foi |sera )?(?:agendad[ao] |marcad[ao] |previst[ao] |programad[ao] |"
    r"confirmad[ao] |definid[ao] |ocorrera |acontecera |acontece )?(?:em|para|dia|no dia|para o dia)$"
)
_PAIR = re.compile(r"([\w -]{1,64}) *[:=] *(.+)")
_JSON_KEY = re.compile(r'(?<!\\)"([\w -]{1,64})"\s*:')


def _source_text(value: str) -> str:
    if not isinstance(value, str) or len(value) > MAX_CHARS:
        raise Invalid("Texto inválido ou excessivo para comparação.")
    # Limitar sequências combinantes antes da reordenação canônica.
    run = 0
    for ch in value:
        run = run + 1 if combining(ch) else 0
        if run > 30:
            raise Invalid("Texto com sequência de acentos extensa demais.")
    return normalize(value)


def _key(value: str) -> str:
    return " ".join(_fold(value).replace("_", " ").split())


def _event(value: str) -> str | None:
    return _EVENTS.get(re.sub(r"^(?:data d[ao] |[ao] )", "", value))


def _dated(event: str, raw: str):
    try:
        if "/" in raw:
            day, month, year = map(int, raw.split("/"))
        elif "-" in raw:
            year, month, day = map(int, raw.split("-"))
        else:
            parts = raw.split(" de ")
            day, month = int(parts[0]), _MONTH_INDEX[parts[1]]
            year = int(parts[2]) if len(parts) == 3 else None
        date(year if year is not None else 2000, month, day)
    except (ValueError, KeyError, IndexError):
        return None
    shown = f"{day} de {_MONTHS[month - 1]}" + (f" de {year}" if year else "")
    return ("date", event, str(year or "")), shown


def _statement(sentence: str):
    """Exige frase declarativa inteira e uma única data, em qualquer ordem."""
    body = _LEAD.sub("", sentence.strip().removesuffix("."))
    hit = _DATE.search(body)
    if not hit or _DATE.search(body, hit.end()):
        return None
    before, after = body[: hit.start()].strip(), body[hit.end() :].strip()
    if before and not after:
        label = _LINK.sub("", before).rstrip(" —–-:=")
        # Não inferir vínculo entre duas palavras apenas justapostas.
        if label == before:
            return None
    elif after and not before:
        label = re.sub(r"^(?:para |[-—–] )", "", after)
        if label == after:
            return None
    else:
        return None
    event = _event(label)
    return _dated(event, hit[0]) if event else None


def _field(key: str, raw: str):
    key, raw = _key(key), _key(raw).removesuffix(".")
    if event := _event(key):
        return _dated(event, raw) if _DATE.fullmatch(raw) else None
    if key not in _FIELDS or not (hit := _NUMBER.fullmatch(raw)):
        return None
    prefix, number, suffix = hit.groups()
    if prefix and suffix:
        return None
    unit = _UNITS.get(prefix or suffix) if prefix or suffix else ""
    if unit is None:
        return None
    value = Decimal(number.replace(",", "."))
    shown = format(value, "f") if value else "0"
    if "." in shown:
        shown = shown.rstrip("0").rstrip(".").replace(".", ",")
    return ("metric", _FIELDS[key], unit), f"{shown} {unit}".strip()


def _rows(ext: str, text: str):
    """Triplas linha, chave, valor. Chave vazia indica prosa."""
    if ext == ".json":
        data = decode_json(text)
        if (
            not isinstance(data, dict)
            or len(data) > 128
            or any(isinstance(v, (list, dict)) for v in data.values())
        ):
            return
        # Exigir correspondência unívoca com o objeto já validado, sem adivinhar
        # endereços de chaves escapadas ou de valores aninhados.
        hits = list(_JSON_KEY.finditer(text))
        if [h[1] for h in hits] != list(data):
            return
        line, previous = 1, 0
        for hit in hits:
            line += text.count("\n", previous, hit.start())
            previous = hit.start()
            yield line, hit[1], str(data[hit[1]])
    elif ext == ".csv":
        rows = csv_records(text)
        labels = tuple(_key(x) for x in rows[0])
        if labels not in {
            ("evento", "data"),
            ("indicador", "valor"),
            ("campo", "valor"),
            ("chave", "valor"),
            ("indicador", "valor", "unidade"),
        }:
            return
        positions = [n for n, s in enumerate(text.split("\n"), 1) if s]
        if len(positions) != len(rows):
            return
        for n, row in zip(positions[1:], rows[1:], strict=True):
            if labels[0] == "evento" and not _event(_key(row[0])):
                continue
            if labels[0] == "indicador" and _key(row[0]) not in _FIELDS:
                continue
            yield n, row[0], " ".join(row[1:])
    elif ext not in {".xml", ".rss", ".atom"}:
        for n, line in enumerate(text.split("\n"), 1):
            if not 5 <= len(line) <= 640:
                continue
            body = " ".join(line.split()).removeprefix("- ").replace("**", "")
            if hit := _PAIR.fullmatch(body):
                yield n, hit[1], hit[2]
            else:
                for sentence in re.split(r"(?<=\.) ", body):
                    yield n, "", sentence


def _observations(ext: str, text: str):
    observations = {}
    scope = {}
    for line, key, raw in _rows(ext, text):
        if len(key) > 64 or len(raw) > 640:
            continue
        if key and _key(key) in _CONTEXT:
            label, value = _key(key), " ".join(_fold(raw).split())
            if not value or scope.setdefault(label, value) != value:
                return {}
            continue
        match = _field(key, raw) if key else _statement(_fold(raw))
        if not match:
            continue
        signature, shown = match
        previous = observations.setdefault(signature, (shown, line))
        if previous and previous[0] != shown:
            # Duas leituras internas da mesma medida tornam o recorte ambíguo.
            observations[signature] = None
    context = tuple(sorted(scope.items()))
    return {(sig, context): pair for sig, pair in observations.items() if pair}


def _source_name(name: str, position: int) -> str:
    # O ID preserva o vínculo mesmo quando o nome livre pode identificar alguém.
    stem, ext = name.rsplit(".", 1)
    words = re.split(r"[ ._-]+", _fold(stem))
    if (
        len(name) <= 80
        and sum(c.isdigit() for c in stem) <= 4
        and all(w in _IDENTIFIERS or re.fullmatch(r"[a-z]|v?[0-9]{1,4}", w) for w in words)
    ):
        return name
    return f"Fonte {position} ({ext.lower()})"


def _evidence(signature, first, second):
    kind, label, unit_or_year = signature
    is_date = kind == "date"
    prefix = "Datas" if is_date else "Valores"
    review = (
        "Confira se houve mudança de calendário e se as menções tratam do mesmo evento."
        if is_date
        else "Confira se período, escopo e método de medição coincidem."
    )
    if is_date and not unit_or_year:
        review = "As menções omitem o ano. " + review
    return {
        "title": f"{prefix} a conciliar · {label}",
        "detail": (
            f"A primeira fonte indica {first[0]} e a segunda indica {second[0]}. "
            f"A diferença entre as alegações requer revisão. {review}"
        ),
        "source": f"{first[1]}, linha {first[2]} · {second[1]}, linha {second[2]}",
        "classification": "inference",
        "confidence": "medium" if is_date and unit_or_year else "low",
        "severity": "low",
        "document_ids": [first[3], second[3]],
    }


def compare(records: list[dict[str, str]]) -> list[dict]:
    """Até seis inferências localizadas, sempre entre dois IDs do escopo recebido."""
    if type(records) is not list or len(records) > 8:
        raise Invalid("Compare até oito documentos.")
    ids = set()
    grouped = {}
    for pos, record in enumerate(records, 1):
        if type(record) is not dict or record.keys() != {"id", "name", "text"}:
            raise Invalid("Registro de comparação inválido.")
        doc_id, name, value = record["id"], record["name"], record["text"]
        try:
            if (
                not isinstance(doc_id, str)
                or len(doc_id) != 36
                or str(UUID(doc_id)) != doc_id.lower()
                or doc_id.lower() in ids
            ):
                raise ValueError
        except ValueError:
            raise Invalid("Use identificadores UUID distintos.") from None
        ids.add(doc_id.lower())
        ext = extension(name)
        text = _source_text(value)
        display = _source_name(name, pos)
        if display == name and sum(type(r) is dict and r.get("name") == name for r in records) > 1:
            display += f" (fonte {pos})"
        for key, (shown, line) in _observations(ext, text).items():
            grouped.setdefault(key, []).append((shown, display, line, doc_id))

    # Uma única comparação por chave e recorte. A ordem recebida decide o primeiro par.
    result = []
    for (signature, _), matches in sorted(grouped.items(), key=lambda pair: pair[0][0]):
        first = matches[0]
        for other in matches[1:]:
            if other[0] != first[0]:
                result.append(_evidence(signature, first, other))
                break
        if len(result) == 6:
            break
    return result
