"""Indicador nacional de população do Banco Mundial. A consulta remota só leva códigos."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from .capabilities.research import _fold
from .open_sources import Hit, _cancel, _invalid_number, _object, validate_terms
from .public_http import PublicError, fetch_api

_HOST = "api.worldbank.org"
_INDICATOR = "SP.POP.TOTL"
_PARAMS = "format=json&source=2&mrnev=3&per_page=3"
_INVALID = "O Banco Mundial não retornou uma série de população válida para o país indicado."
_SCOPE = (
    "Informe a população total de um país do catálogo, como “população de Portugal”. "
    "Para cidades, anos específicos ou projeções, retire esta fonte."
)

PROVIDERS: dict[str, dict[str, str]] = {
    "worldbank": {
        "name": "Banco Mundial · População",
        "purpose": "Consultar até três estimativas anuais de população total de um país.",
        "language": "Português",
        "license": "CC BY 4.0 e termos do Banco Mundial · dados selecionados e formatados em português",
        "url": "https://databank.worldbank.org/metadataglossary/world-development-indicators/series/SP.POP.TOTL",
        "limitations": "Um dos 40 países por consulta. Estimativas de meados de anos encerrados, sujeitas a revisão.",
    },
}


@dataclass(frozen=True, slots=True)
class _Country:
    code: str
    iso2: str
    preposition: str
    name: str

    @property
    def url(self) -> str:
        return f"https://{_HOST}/v2/country/{self.code}/indicator/{_INDICATOR}?{_PARAMS}"


_COUNTRIES = (
    _Country("AGO", "AO", "de", "Angola"),
    _Country("BRA", "BR", "do", "Brasil"),
    _Country("CPV", "CV", "de", "Cabo Verde"),
    _Country("GNB", "GW", "da", "Guiné-Bissau"),
    _Country("GNQ", "GQ", "da", "Guiné Equatorial"),
    _Country("MOZ", "MZ", "de", "Moçambique"),
    _Country("PRT", "PT", "de", "Portugal"),
    _Country("STP", "ST", "de", "São Tomé e Príncipe"),
    _Country("TLS", "TL", "de", "Timor-Leste"),
    _Country("ARG", "AR", "da", "Argentina"),
    _Country("BOL", "BO", "da", "Bolívia"),
    _Country("CHL", "CL", "do", "Chile"),
    _Country("COL", "CO", "da", "Colômbia"),
    _Country("ECU", "EC", "do", "Equador"),
    _Country("GUY", "GY", "da", "Guiana"),
    _Country("PRY", "PY", "do", "Paraguai"),
    _Country("PER", "PE", "do", "Peru"),
    _Country("SUR", "SR", "do", "Suriname"),
    _Country("URY", "UY", "do", "Uruguai"),
    _Country("VEN", "VE", "da", "Venezuela"),
    _Country("CAN", "CA", "do", "Canadá"),
    _Country("USA", "US", "dos", "Estados Unidos"),
    _Country("MEX", "MX", "do", "México"),
    _Country("DEU", "DE", "da", "Alemanha"),
    _Country("ESP", "ES", "da", "Espanha"),
    _Country("FRA", "FR", "da", "França"),
    _Country("ITA", "IT", "da", "Itália"),
    _Country("GBR", "GB", "do", "Reino Unido"),
    _Country("RUS", "RU", "da", "Rússia"),
    _Country("CHN", "CN", "da", "China"),
    _Country("IND", "IN", "da", "Índia"),
    _Country("JPN", "JP", "do", "Japão"),
    _Country("AUS", "AU", "da", "Austrália"),
    _Country("ZAF", "ZA", "da", "África do Sul"),
    _Country("IDN", "ID", "da", "Indonésia"),
    _Country("PAK", "PK", "do", "Paquistão"),
    _Country("BGD", "BD", "de", "Bangladesh"),
    _Country("NGA", "NG", "da", "Nigéria"),
    _Country("EGY", "EG", "do", "Egito"),
    _Country("ETH", "ET", "da", "Etiópia"),
)

_NAMES = {_fold(c.name).replace("-", " "): c for c in _COUNTRIES}
_NAMES["eua"] = _NAMES["estados unidos da america"] = _NAMES["estados unidos"]
_URLS = frozenset(c.url for c in _COUNTRIES)

# Exigir um único país explícito e o indicador total. Não converter cidades,
# faixas etárias, períodos de interesse ou comparações em um total nacional.
_PLACE = r"(?:(?:de|da|do|dos|no|nos|na|em|o|a|os) )?"
_TOPICS = (
    re.compile(
        r"(?:(?:qual (?:e )?|informe |mostre |quanto e |quero saber )?(?:a )?(?:atual )?"
        r"populacao(?: total)?(?: atual| estimada| mais recente)?|"
        r"(?:qual (?:e )?o )?(?:numero|total) de habitantes|"
        r"(?:quantos )?habitantes(?: ha| tem| vivem| moram| existem)?|"
        r"quantas pessoas (?:vivem|moram|ha|existem)) "
        + _PLACE + r"(.+?)(?: hoje| atualmente| atual| mais recente)?"
    ),
    re.compile(_PLACE + r"(.+?) (?:populacao(?: total)?|habitantes|tem quantos habitantes)"),
    re.compile(r"quantos habitantes " + _PLACE + r"(.+?) tem(?: hoje| atualmente)?"),
)


def _country(terms: str) -> _Country:
    try:
        topic = _fold(validate_terms(terms)).replace("-", " ")
    except PublicError:
        raise PublicError(_SCOPE) from None
    for pattern in _TOPICS:
        if (match := pattern.fullmatch(topic)) and match[1] in _NAMES:
            return _NAMES[match[1]]
    raise PublicError(_SCOPE)


def suggest(question: str) -> str:
    """Sugestão local conservadora para perguntas completas ou termos breves."""
    if type(question) is not str or len(question) > 500:
        return ""
    try:
        country = _country(question.strip(" ").removesuffix("?"))
    except PublicError:
        return ""
    return "população " + country.name


def plan(terms: str) -> str:
    """Descreve o único pedido autorizado sem consultar a rede."""
    country = _country(terms)
    return (
        f"Banco Mundial · {country.name} ({country.code}), população total. "
        "A fonte recebe os códigos e parâmetros fixos para até três anos, sem a pergunta "
        f"ou os termos. GET {country.url}"
    )


def validate_url(url: str) -> str:
    """Somente o endereço exato do registro consultado pode ser exibido como fonte."""
    if type(url) is not str or url not in _URLS:
        raise PublicError("Endereço fora do catálogo de população do Banco Mundial.")
    return url


def _read(raw: bytes, country: _Country) -> list[Hit]:
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_object, parse_constant=_invalid_number)
    if not isinstance(data, list) or len(data) != 2:
        raise PublicError(_INVALID)
    info, rows = data
    total = info["total"]
    source = info["sourceid"]
    if (
        type(total) is not int or not 0 <= total <= 3
        or type(info["page"]) is not int or info["page"] != 1
        or str(info["per_page"]) != "3"
        or (source is not None and str(source) != "2")
    ):
        raise PublicError(_INVALID)
    if not total and rows in (None, []):
        return []
    if (
        type(info["pages"]) is not int or info["pages"] != 1
        or not isinstance(rows, list) or len(rows) != total
    ):
        raise PublicError(_INVALID)
    today = datetime.now(UTC).date()
    updated = date.fromisoformat(info["lastupdated"])
    if updated > today or updated.isoformat() != info["lastupdated"]:
        raise PublicError(_INVALID)
    years = set()
    observations = []
    for row in rows:
        if (
            row["indicator"]["id"] != _INDICATOR or row["countryiso3code"] != country.code
            or row["country"]["id"] != country.iso2 or type(row["decimal"]) is not int
            or row["decimal"] != 0 or not re.fullmatch(r"[0-9]{4}", row["date"])
        ):
            raise PublicError(_INVALID)
        year, value = int(row["date"]), row["value"]
        if year in years or year < 1960:
            raise PublicError(_INVALID)
        years.add(year)
        # A série inclui estimativas. Não aceitar anos abertos ou observações marcadas.
        if year >= today.year or year > updated.year or row["obs_status"] != "" or value is None:
            continue
        if type(value) is not int or not 0 < value < 3_000_000_000:
            raise PublicError(_INVALID)
        observations.append((year, f"{value:,}".replace(",", ".")))
    if not observations:
        return []
    observations.sort(reverse=True)
    year, population = observations[0]
    previous = " ".join(f"Em {y}, {n} habitantes." for y, n in observations[1:])
    text = (
        f"A população total {country.preposition} {country.name} em meados de {year} "
        f"foi estimada em {population} habitantes. "
        + (previous + " " if previous else "")
        + f"Base atualizada em {updated.isoformat()}. "
        "The World Bank: World Development Indicators: UN Population Division, "
        "National Statistical Offices, Eurostat, UN Statistics Division. "
        "CC BY 4.0. Seleção e formatação em português."
    )
    # A atualização da base e o ano de referência não datam a publicação individual.
    return [Hit(
        f"{country.name} · População total em {year}",
        validate_url(country.url), text, kind="série estatística",
    )]


def search(key: str, query: str, *, cancelled: Callable[[], bool]) -> list[Hit]:
    if type(key) is not str or key != "worldbank":
        raise PublicError("Fonte de pesquisa desconhecida.")
    country = _country(query)
    _cancel(cancelled)
    try:
        response = fetch_api(country.url, hosts=frozenset({_HOST}), cancelled=cancelled)
        _cancel(cancelled)
        if (
            response.url != country.url or response.mime != "application/json"
            or response.charset not in {"utf-8", "utf8", "us-ascii"}
            or len(response.body) > 16_384
        ):
            raise PublicError(_INVALID)
        result = _read(response.body, country)
        _cancel(cancelled)
        return result
    except PublicError:
        raise
    except Exception:
        raise PublicError(_INVALID) from None
