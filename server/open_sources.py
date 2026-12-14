"""Consultas por tema em cinco catálogos públicos. Um único GET por provedor."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit

from server.public_http import PublicError, fetch_api

from .capabilities.policy import reject_credentials, short
from .capabilities.research import _fold, _minimize


@dataclass(frozen=True, slots=True)
class Hit:
    title: str
    url: str
    text: str
    published: str = ""
    kind: str = "resumo"


PROVIDERS: dict[str, dict[str, str]] = {
    "ibge": {
        "name": "Agência de Notícias do IBGE",
        "purpose": "Informes estatísticos brasileiros sobre população, economia e território.",
        "license": "Agência IBGE Notícias · reprodução com atribuição",
        "url": "https://servicodados.ibge.gov.br/api/docs/noticias?versao=3",
        "limitations": "Trechos de comunicados. Tabelas podem perder formatação. Prefira termos curtos, como IPCA.",
        "language": "Português",
    },
    "camara": {
        "name": "Câmara dos Deputados",
        "purpose": "Projetos de lei apresentados à Câmara com ementas relacionadas ao tema.",
        "license": "Dados Abertos da Câmara dos Deputados",
        "url": "https://dadosabertos.camara.leg.br/swagger/api.html",
        "limitations": "A ementa resume uma proposta. Confirme tramitação, votação e vigência na ficha oficial.",
        "language": "Português",
    },
    "bcb": {
        "name": "Banco Central do Brasil",
        "purpose": "Descrições de conjuntos oficiais de dados econômicos e financeiros.",
        "license": "Open Data Commons ODbL 1.0",
        "url": "https://dadosabertos.bcb.gov.br/dataset/",
        "limitations": "Lê o catálogo. Para valores, periodicidade e atualizações, consulte a série original.",
        "language": "Português",
    },
    "crossref": {
        "name": "Crossref",
        "purpose": "Identificar artigos científicos por título, periódico, data e DOI.",
        "license": "Metadados bibliográficos factuais · CC0",
        "url": "https://www.crossref.org/documentation/retrieve-metadata/rest-api/",
        "limitations": "Somente metadados. O registro bibliográfico não comprova resultados ou qualidade.",
        "language": "Multilíngue",
    },
    "europepmc": {
        "name": "Europe PMC",
        "purpose": "Trechos de resumos científicos abertos localizados por frase no título.",
        "license": "Termos EMBL-EBI e CC BY ou CC0 do artigo",
        "url": "https://europepmc.org/RestfulWebService",
        "limitations": "Use expressões curtas em inglês. Consulta títulos e seleciona resumos de acesso aberto.",
        "language": "Inglês",
    },
}

_BAD_QUERY = "Use de 2 a 100 caracteres de um tema público impessoal, sem operadores ou dados de contato."
_INVALID = "A fonte pública enviou uma resposta incompatível com a pesquisa."
_FORBIDDEN = re.compile(
    r"\b(?:cpf|cnpj|rg|whatsapp|celular|telefone|phone|email|e-mail|contato|endereco|residencia|"
    r"rastrear|rastreamento|localizar|dossie|linkedin|instagram|perfil|senha|password|credenciais|"
    r"cve|exploit|rdap|whois|scan|nmap|shodan|localhost|https?|www|dns|ip|login|token)\b"
    r"|\b(?:quem e|onde mora|onde vive|who is|api key)\b|[0-9]{5}",
    re.I,
)
_STOP = frozenset("de do da dos das a o na no os as em um uma para por e ou ao sobre the in of and for to".split())
_UNSAFE = re.compile(
    r"\b(?:javascript:|mailto:|data:\S|tel:|(?:contato|e-mail|telefone|fax|foto|imagem|credito|autor(?:es)?|"
    r"reportagem|correspondence|byline)\s*:|cpf\b|cnpj\b|whatsapp\b)|@"
)
_MARKUP = re.compile(r"[<>]|\]\s*\(|\x00|[\ud800-\udfff\u202a-\u202e\u2066-\u2069]")
# O catálogo CKAN usa Markdown com links relativos. Só o rótulo é material textual.
_LINK = re.compile(r"\[([^\[\]\r\n]{1,180})\]\([^\r\n()]{0,500}\)")
_REVIEW = re.compile(r"\b(?:retracted|retraction|erratum|corrigendum|retratacao|case report)\b")
_ID = re.compile(r"[1-9][0-9]{0,9}")
_NEWS = re.compile(
    r"/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/"
    r"([1-9][0-9]{0,8})-[a-z0-9-]{1,300}"
)
_DOI = re.compile(r"10\.[0-9]{4,9}/[a-zA-Z0-9][-._;()/:a-zA-Z0-9]{1,230}")
_MAX_RESULTS = 5


def _words(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", _fold(text))) - _STOP
    return {w.removesuffix("s") if len(w) > 5 else w for w in words}


def validate_terms(query: str) -> str:
    """Valida sem rede os mesmos termos exibidos ao proprietário na prévia."""
    if type(query) is not str or not 2 <= len(query) <= 100:
        raise PublicError(_BAD_QUERY)
    term = unicodedata.normalize("NFC", query).strip(" ")
    if (
        len(term) < 2
        or not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:[ -][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*", term)
        or re.search(r"\b(?:AND|OR|NOT)\b", term)
        or _FORBIDDEN.search(_fold(term))
        or not any(c.isalpha() for c in term)
        or not _words(term)
        or sum(c.isdigit() for c in term) > 8
    ):
        raise PublicError(_BAD_QUERY)
    try:
        reject_credentials(term)
    except ValueError:
        raise PublicError(_BAD_QUERY) from None
    return term


class _Plain(HTMLParser):
    """Extrai exclusivamente texto. Nenhum atributo ou destino é interpretado."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "form", "object", "svg", "iframe", "embed", "template", "noscript"}:
            raise ValueError

    def handle_data(self, data):
        self.parts.append(data)


def _plain(value: str, *, limit: int = 16_000) -> str:
    if type(value) is not str or not value.strip() or len(value) > limit:
        raise ValueError
    reject_credentials(value)
    value = _LINK.sub(r"\1", unescape(value))
    if re.search(r"<[/!a-z?]", value, re.I):
        if value.count("<") > 300:
            raise ValueError
        reader = _Plain()
        reader.feed(value)
        reader.close()
        value = " ".join(reader.parts)
    value = " ".join(value.split())
    if not value or not value.isprintable() or _MARKUP.search(value) or _UNSAFE.search(_fold(value)):
        raise ValueError
    reject_credentials(value)
    return _minimize(value)


def _excerpt(body: str, terms: set[str], size: int = 820) -> str:
    """Seleção contígua. Mantém a ordem da fonte e sinaliza os cortes."""
    if len(body) <= size or terms <= _words(body[:size]):
        return short(body, size)
    # Começar por uma frase relacionada quando o catálogo traz preâmbulo longo.
    starts = [0, *(m.end() for m in re.finditer(r"[.!?]\s+", body))]
    best_start = 0
    best_count = len(terms & _words(body[:size]))
    for start, end in zip(starts, starts[1:] + [len(body)], strict=True):
        count = len(terms & _words(body[start:min(start + size - 2, end)]))
        if count > best_count:
            best_count, best_start = count, start
    if best_start:
        return "… " + short(body[best_start:], size - 2)
    return short(body, size)


def _id(value: object) -> str:
    if type(value) not in (str, int) or not _ID.fullmatch(str(value)):
        raise ValueError
    return str(value)


def _date(value: str, pattern: str = "%Y-%m-%d") -> str:
    try:
        return datetime.strptime(value, pattern).date().isoformat()
    except (ValueError, TypeError):
        return ""


def _ibge(row: dict, terms: set[str]) -> Hit:
    if row.get("tipo") != "Release":
        raise ValueError
    link = urlsplit(row["link"])
    path = link.path.removesuffix(".html")
    match = _NEWS.fullmatch(path)
    if (
        link.scheme not in {"https", "http"}
        or link.netloc != "agenciadenoticias.ibge.gov.br"
        or link.query or link.fragment or not match or match[1] != _id(row["id"])
    ):
        raise ValueError
    title = _plain(row["titulo"], limit=500)
    body = _plain(row["introducao"])
    return Hit(
        short(title, 180), "https://agenciadenoticias.ibge.gov.br" + path,
        "Trecho do comunicado do IBGE. " + _excerpt(body, terms),
        _date(row.get("data_publicacao"), "%d/%m/%Y %H:%M:%S"), "comunicado",
    )


def _camara(row: dict, terms: set[str]) -> Hit:
    if row.get("siglaTipo") != "PL":
        raise ValueError
    number, year, item = (_id(row[k]) for k in ("numero", "ano", "id"))
    statement = _plain(row["ementa"])
    if len(year) != 4 or re.match(r"(?:denomina|confere o titulo|presta homenagem)\b", _fold(statement)):
        raise ValueError
    reference = f"PL {number}/{year}"
    timestamp = str(row.get("dataApresentacao", ""))
    valid_format = re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?)?", timestamp)
    presented = _date(timestamp[:10]) if valid_format else ""
    when = f" em {presented}" if presented else ""
    # A data de apresentação não prova uma publicação no diário oficial.
    return Hit(
        f"{reference} · {short(statement, 115)}",
        f"https://www.camara.leg.br/proposicoesWeb/fichadetramitacao?idProposicao={item}",
        f"Ementa do {reference}, apresentado à Câmara dos Deputados{when}. {_excerpt(statement, terms, 900)}",
        kind="ementa",
    )


def _bcb(row: dict, terms: set[str]) -> Hit:
    slug = row["name"]
    if (
        not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,150}", slug)
        or row.get("license_id") != "odc-odbl"
        or row.get("private") is not False
        or row.get("state") != "active"
    ):
        raise ValueError
    notes = _plain(row["notes"])
    return Hit(
        short(_plain(row["title"], limit=500), 180),
        f"https://dadosabertos.bcb.gov.br/dataset/{slug}",
        f"Descrição do conjunto no Banco Central do Brasil (ODbL). {_excerpt(notes, terms)}",
        kind="descrição de dados",
    )


def _crossref(row: dict, _terms: set[str]) -> Hit:
    doi = row["DOI"]
    if not _DOI.fullmatch(doi) or ".." in doi or "//" in doi:
        raise ValueError
    if not isinstance(row["title"], list) or not isinstance(row["container-title"], list):
        raise ValueError
    title = _plain(row["title"][0], limit=600)
    journal = _plain(row["container-title"][0], limit=200)
    if _REVIEW.search(_fold(title)):
        raise ValueError
    parts = row.get("published", {}).get("date-parts", [[]])[0]
    if not isinstance(parts, list) or len(parts) > 3 or any(type(n) is not int for n in parts):
        raise ValueError
    # Uma data com precisão anual não deve ganhar dia/mês artificiais.
    published = date(*parts).isoformat() if len(parts) == 3 else ""
    if (parts and not 1000 <= parts[0] <= 9999) or (len(parts) > 1 and not 1 <= parts[1] <= 12):
        raise ValueError
    when = f" Publicação indicada em {'-'.join(f'{n:02d}' for n in parts)}." if parts else ""
    return Hit(
        short(title, 180), f"https://doi.org/{doi}",
        f"Artigo de periódico indexado na Crossref. {short(title, 300).rstrip('.')}. Periódico {journal.rstrip('.')}.{when} DOI {doi}.",
        published, "metadados",
    )


def _europepmc(row: dict, terms: set[str]) -> Hit:
    if row.get("source") != "MED" or row.get("isOpenAccess") != "Y":
        raise ValueError
    license_id = str(row.get("license", "")).strip().lower()
    if license_id not in {"cc by", "cc0"} or row.get("isRetracted") in {"Y", True}:
        raise ValueError
    title = _plain(row["title"], limit=600)
    classes = row.get("pubTypeList", {}).get("pubType", [])
    if not isinstance(classes, list) or _REVIEW.search(_fold(" ".join([title, *classes]))):
        raise ValueError
    abstract = _plain(row["abstractText"])
    if len(abstract) < 90:
        raise ValueError
    return Hit(
        short(title, 180), "https://europepmc.org/article/MED/" + _id(row["id"]),
        f"Trecho do resumo via Europe PMC ({license_id.upper()}). {_excerpt(abstract, terms)}",
        _date(row.get("firstPublicationDate")), "resumo",
    )


@dataclass(frozen=True, slots=True)
class _Route:
    host: str
    path: str
    field: str
    params: dict
    rows: tuple[str, ...]
    parser: Callable[[dict, set[str]], Hit]


_ROUTES = {
    "ibge": _Route(
        "servicodados.ibge.gov.br", "/api/v3/noticias/", "busca",
        {"tipo": "release", "qtd": 12, "introsize": 1000}, ("items",), _ibge,
    ),
    "camara": _Route(
        "dadosabertos.camara.leg.br", "/api/v2/proposicoes", "keywords",
        {"siglaTipo": "PL", "itens": 12, "ordem": "DESC", "ordenarPor": "id"}, ("dados",), _camara,
    ),
    "bcb": _Route(
        "dadosabertos.bcb.gov.br", "/api/3/action/package_search", "q",
        {"rows": 6}, ("result", "results"), _bcb,
    ),
    "crossref": _Route(
        "api.crossref.org", "/works", "query.title",
        {"filter": "type:journal-article", "rows": 8, "select": "DOI,title,container-title,published"},
        ("message", "items"), _crossref,
    ),
    "europepmc": _Route(
        "www.ebi.ac.uk", "/europepmc/webservices/rest/search", "query",
        {"format": "json", "pageSize": 4, "resultType": "core"}, ("resultList", "result"), _europepmc,
    ),
}


def _cancel(cancelled: Callable[[], bool]) -> None:
    try:
        if not cancelled():
            return
    except Exception:
        pass
    raise PublicError("Pesquisa interrompida.")


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _invalid_number(_):
    raise ValueError


def _rows(key: str, query: str, cancelled: Callable[[], bool]) -> list:
    route = _ROUTES[key]
    value = f'TITLE:"{query}" AND OPEN_ACCESS:y' if key == "europepmc" else query
    params = urlencode({route.field: value, **route.params})
    url = f"https://{route.host}{route.path}?{params}"
    response = fetch_api(url, hosts=frozenset({route.host}), cancelled=cancelled)
    _cancel(cancelled)
    if (
        response.url != url
        or response.charset not in {"utf8", "utf-8", "us-ascii"}
        or response.mime != "application/json"
        or len(response.body) > 1024 * 1024
    ):
        raise PublicError(_INVALID)
    data = json.loads(
        response.body.decode("utf-8-sig"),
        object_pairs_hook=_object,
        parse_constant=_invalid_number,
    )
    if (key == "bcb" and data.get("success") is not True) or (
        key == "crossref" and data.get("status") != "ok"
    ):
        raise PublicError(_INVALID)
    for field in route.rows:
        data = data[field]
    if not isinstance(data, list) or len(data) > 20:
        raise PublicError(_INVALID)
    return data


def search(key: str, query: str, *, cancelled: Callable[[], bool]) -> list[Hit]:
    """Um provedor e uma expressão temática aprovada, sem tentativas automáticas."""
    if type(key) is not str or key not in _ROUTES:
        raise PublicError("Fonte de pesquisa desconhecida.")
    term = validate_terms(query)
    _cancel(cancelled)
    try:
        rows = _rows(key, term, cancelled)
        terms = _words(term)
        ranked = []
        used = set()
        for row in rows:
            _cancel(cancelled)
            if not isinstance(row, dict):
                continue
            try:
                hit = _ROUTES[key].parser(row, terms)
            except (AttributeError, KeyError, IndexError, TypeError, ValueError, OverflowError):
                continue
            if hit.url.casefold() in used or len(hit.text) < 70:
                continue
            title = _words(hit.title)
            # A primeira frase identifica a origem, sem contar como evidência do tema.
            available = title | _words(hit.text.partition(". ")[2] + " " + hit.published)
            matches = len(terms & available)
            if matches * 3 < len(terms) * 2:
                continue
            used.add(hit.url.casefold())
            ranked.append((matches, len(terms & title), hit))
        ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
        _cancel(cancelled)
        return [hit for _, _, hit in ranked[:_MAX_RESULTS]]
    except PublicError:
        raise
    except Exception:
        raise PublicError(_INVALID) from None
