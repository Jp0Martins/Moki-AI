"""Material sintético para o leitor editorial e os três adaptadores da V2, sem rede."""

import base64
import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from server import public_http
from server.capabilities import page
from server.capabilities.policy import Invalid
from server.discovery import analysis, feeds
from server.public_http import PublicError, Response

ARTICLE_URL = "https://example.org/publicacoes/boletim"
LEAD = (
    "Neste boletim fictício, a equipe acompanha a série mensal das amostras. "
    "Os resultados foram consolidados em um quadro com valores ilustrativos "
    "e critérios comuns para a conferência dos registros."
)
HIDDEN = "Conteúdo oculto da amostra que jamais deve entrar no recorte."
HEADLINE = "Boletim de educação e ciência"
MAX_SIZE = 2 * 1024 * 1024


def html(body="", head="", *, encoding="utf-8"):
    return (
        '<!doctype html><html lang="pt-BR"><head><title>Portal de ensaio</title>'
        + head
        + "</head><body><main><article>"
        + f"<h1>{HEADLINE}</h1><p>{LEAD}</p>"
        + body
        + "</article></main></body></html>"
    ).encode(encoding)


def read(data, mime="text/html", charset="utf-8"):
    return page.article(data, mime, charset)


def pdf(count=2, *, blank=False, locked=False):
    """PDF em memória com páginas e fonte simples, sem arquivos ou utilitários externos."""
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for n in range(1, count + 1):
        target = writer.add_blank_page(width=320, height=380)
        if blank:
            continue
        target[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        body = DecodedStreamObject()
        body.set_data(f"BT /F1 11 Tf 20 120 Td (Relatorio de teste {n}) Tj ET".encode())
        target[NameObject("/Contents")] = body
    if locked:
        writer.encrypt("pdf-ficticio")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Transporte ou serviço externo inesperado no teste de leitura.")

    for obj, names in [
        (public_http, ("fetch_article", "fetch_api", "_resolve")),
        (feeds, ("fetch_article", "fetch_api", "parse")),
    ]:
        for name in names:
            monkeypatch.setattr(obj, name, forbidden)


def test_article_preserves_editorial_content_and_discards_links_and_repeated_text():
    data = html(
        body=f"""
        <header><p>Texto de apresentação da edição anual.</p></header>
        <h2>Conferência das amostras</h2>
        <p>{LEAD}</p>
        <p>Consulte a <a href="https://example.org/destino">tabela</a> para conferir cada região.</p>
        <p><a href="https://example.org/indice">Links de navegação sem contexto editorial.</a></p>
        <ul><li><p>Item com parágrafo interno deve aparecer uma vez.</p></li></ul>
        <blockquote>Uma citação longa da série estatística.</blockquote>
        <dl><dt>Nome da região de teste</dt><dd>Descrição da região de teste</dd></dl>
        <table><tr><td>Produção ilustrativa de abril</td><td>11 unidades</td></tr></table>
        <!-- {HIDDEN} -->
        """,
        head='<meta property="article:published_time" content="2024-02-29T10:45:00-03:00">'
        '<meta property="article:modified_time" content="2025-02-15T12:00:00Z">',
    )
    output = read(data)
    assert set(output) == {"title", "text", "published", "kind"}
    assert output["title"] == HEADLINE and output["published"] == "2024-02-29"
    text = output["text"]
    assert output["kind"] == "artigo público" and text.count(LEAD) == 1
    assert text.count("Item com parágrafo") == 1 and "Links de navegação" not in text
    assert all(
        x in text
        for x in (
            "Conferência das amostras",
            "Consulte a tabela para conferir cada região.",
            "Uma citação longa",
            "Nome da região",
            "Descrição da região",
            "abril 11 unidades",
        )
    )
    assert all(x not in text for x in ("https://", "<", ">", HIDDEN))


@pytest.mark.parametrize("where", ["article", "main", 'div role="main"', "body"])
def test_region_selection_and_title_fallback(where):
    if where == "body":
        body = f"<p>{LEAD}</p>"
    else:
        body = f"<p>{HIDDEN}</p><{where}><p>{LEAD}</p></{where.split()[0]}>"
    data = f"<html><head><title>Portal</title></head><body>{body}</body></html>"
    output = read(data.encode())
    assert output["title"] == "Portal" and output["text"] == LEAD
    assert output["published"] == ""


@pytest.mark.parametrize(
    "tag",
    [
        "script",
        "style",
        "template",
        "iframe",
        "object",
        "noscript",
        "svg",
        "canvas",
        "form",
        "video",
        "audio",
        "aside",
        "nav",
        "footer",
        "menu",
        "dialog",
        "button",
        "select",
    ],
)
def test_discard_non_editorial_regions(tag):
    result = read(html(f"<{tag}><p>{HIDDEN}</p></{tag}>"))
    assert result["text"] == LEAD


@pytest.mark.parametrize(
    "attribute",
    [
        "hidden",
        'hidden="until-found"',
        'aria-hidden="true"',
        'aria-hidden="TRUE"',
        "inert",
        "data-nosnippet",
        'style=" DISPLAY: none !important "',
        'style="visibility: hidden"',
        'style="opacity: 0;"',
        'style="font-size: 0px;"',
    ],
)
def test_do_not_copy_hidden_text_including_nested_nodes(attribute):
    extra = f'<div {attribute}><section class="nested"><p>{HIDDEN}</p></section></div>'
    assert read(html(extra))["text"] == LEAD


@pytest.mark.parametrize("style", ["opacity: 0.8", "font-size: 0.95rem", "font-size: 0.9em"])
def test_positive_opacity_and_size_still_count_as_visible_text(style):
    text = "Este parágrafo tem um estilo discreto, mas continua visível."
    assert text in read(html(f'<p style="{style}">{text}</p>'))["text"]


@pytest.mark.parametrize("name", ["robots", "Moki", "Googlebot", "bingbot", "GPTBot"])
@pytest.mark.parametrize(
    "rule", ["noindex", "none", "NOARCHIVE", "nosnippet", "noai", "max-snippet: 15"]
)
def test_refuse_restricted_reproduction(name, rule):
    meta = f'<meta name="{name}" content="follow, {rule}">'
    with pytest.raises(Invalid):
        read(html(head=meta))


@pytest.mark.parametrize(
    "value", ["index, follow", "max-snippet: -1", "max-snippet:-1, follow"]
)
def test_permitted_snippet_policy(value):
    assert read(html(head=f'<meta name="robots" content="{value}">'))["text"] == LEAD


@pytest.mark.parametrize(
    "restricted",
    [
        '<script type="application/ld+json">{"isAccessibleForFree": false}</script>',
        '<script type="application/ld+json">{"isAccessibleForFree": "False"}</script>',
        '<meta itemprop="isAccessibleForFree" content="false">',
        '<form><label>Acesso</label><input type="PASSWORD"></form>',
    ],
)
def test_restricted_or_authenticated_pages_are_not_articles(restricted):
    with pytest.raises(Invalid):
        read(html(restricted))


@pytest.mark.parametrize(
    "name",
    [
        "datePublished",
        "article:published_time",
        "og:published_time",
        "citation_publication_date",
        "dc.date.issued",
    ],
)
def test_date_is_only_taken_from_valid_publication_metadata(name):
    good = f'<meta name="{name}" content="2024-07-15">'
    bad = f'<meta name="{name}" content="2023-02-29">'
    assert read(html(head=good))["published"] == "2024-07-15"
    assert read(html(head=bad))["published"] == ""


@pytest.mark.parametrize("charset", ["utf-8", "utf8", "windows-1252", "iso-8859-1"])
def test_supported_html_encodings(charset):
    output = read(html(encoding=charset), "application/xhtml+xml", charset)
    assert output["title"] == HEADLINE and output["text"] == LEAD


def test_plain_ascii_and_title_length():
    data = ("<body><h1>" + "A" * 400 + "</h1><p>" + "B" * 150 + "</p></body>").encode()
    output = read(data, charset="us-ascii")
    assert len(output["title"]) == 200 and output["title"].endswith("…")


@pytest.mark.parametrize(
    ("data", "mime", "charset"),
    [
        (b"", "text/html", "utf-8"),
        (b"\xff", "text/html", "utf-8"),
        (html(), "text/plain", "utf-8"),
        (html(), "text/html", "utf-16"),
        (b"\x00" + html(), "text/html", "utf-8"),
        (b"<" * 40_001, "text/html", "utf-8"),
        (b"<html><title>Sem corpo</title></html>", "text/html", "utf-8"),
        (f"<body><p>{LEAD}</p></body>".encode(), "text/html", "utf-8"),
        (b"<body><h1>Exemplo</h1><p>Curto</p></body>", "text/html", "utf-8"),
        (
            html("<p>Exemplo de controle com senha=valor-sintetico no documento.</p>"),
            "text/html",
            "utf-8",
        ),
    ],
)
def test_invalid_html_errors_omit_source_content(data, mime, charset):
    with pytest.raises(Invalid) as exc:
        read(data, mime, charset)
    assert "valor-sintetico" not in str(exc.value)


def test_editorial_size_boundaries():
    doc = html()
    ceiling = doc + b" " * (MAX_SIZE - len(doc))
    assert read(ceiling)["text"] == LEAD
    with pytest.raises(Invalid):
        read(ceiling + b" ")
    long = "<p>Ignorar esta linha " + "x" * 5100 + "</p>"
    paragraphs = "".join(f"<p>{i} " + "a" * 4500 + "</p>" for i in range(26))
    result = read(html(long + paragraphs))
    assert len(result["text"]) == 100_000 and "Ignorar esta linha" not in result["text"]


def test_pdf_keeps_page_references_and_first_text_line_for_title():
    output = read(pdf(), "application/pdf")
    assert output == {
        "kind": "PDF público",
        "title": "Relatorio de teste 1",
        "published": "",
        "text": "[Página 1]\nRelatorio de teste 1\n[Página 2]\nRelatorio de teste 2",
    }


@pytest.mark.parametrize(
    "data",
    [
        b"malformado",
        b"%PDF-1.4\nincompleto",
        b"%PDF-1.4\n%%EOF",
        pdf(blank=True),
        pdf(locked=True),
        pdf(count=81),
    ],
    ids=["signature", "truncated", "invalid", "blank", "protected", "too-many-pages"],
)
def test_reject_invalid_protected_unreadable_or_oversized_pdf(data):
    with pytest.raises(Invalid):
        read(data, "application/pdf")


@pytest.fixture
def transport(offline, monkeypatch):
    calls = []
    config = {"data": {}}

    def get(url, *, hosts, cancelled):
        calls.append((url, hosts))
        if cancelled():
            raise PublicError("Consulta interrompida.")
        if "error" in config:
            raise config["error"]
        raw = config["data"]
        if not isinstance(raw, bytes):
            raw = json.dumps(raw, ensure_ascii=False).encode()
        return Response(
            config.get("url", url), raw, config.get("mime", "application/json"), "utf-8"
        )

    monkeypatch.setattr(feeds, "fetch_api", get)
    return config, calls


def fetch(transport, key, data, query="energia solar"):
    transport[0]["data"] = data
    return feeds.fetch(key, query, lambda: False)


def sidra():
    return [
        {
            "id": "63",
            "variavel": "IPCA - Variação mensal",
            "unidade": "%",
            "resultados": [
                {
                    "classificacoes": [{"id": "315", "categoria": {"7169": "Índice geral"}}],
                    "series": [
                        {
                            "localidade": {"id": "1", "nivel": {"id": "N1"}, "nome": "Brasil"},
                            "serie": {"202412": "-0.04", "202501": "0.30", "202411": "0"},
                        }
                    ],
                }
            ],
        }
    ]


def gdelt(n=1, **change):
    return {
        "title": f"Energia solar &amp; economia no boletim {n}",
        "url": f"https://jornal{n}.example.org/boletim/{n}",
        "seendate": "20240229T174002Z",
        "domain": "ignorar.example.org",
        "socialimage": "https://nao-ler.example.org/foto",
        **change,
    }


def archive(n=1, stamp="20180901153047", scheme="https", **change):
    original = f"{scheme}://biblioteca.example.org/publicacoes/edicao-{n}"
    return {
        "title": f"Ciência &amp; energia solar · edição {n}",
        "tstamp": stamp,
        "snippet": "Nesta edição fictícia, <em>energia</em> solar &amp; políticas de incentivo.",
        "linkToArchive": f"https://arquivo.pt/wayback/{stamp}/" + original,
        "originalURL": "https://nao-ler.example.org/origem",
        **change,
    }


def test_public_catalog():
    assert set(feeds.SOURCES) == {"arquivo", "gdelt", "sidra"}
    for item in [*feeds.SOURCES.values(), feeds.ARTICLE]:
        assert set(item) == {"name", "language", "purpose", "license", "url", "limitations"}
        assert all(item.values()) and item["url"].startswith("https://")


def test_sidra_request_is_fixed_and_monthly_changes_preserve_precision(transport):
    (record,) = fetch(transport, "sidra", sidra(), "variação do IPCA")
    url = (
        "https://servicodados.ibge.gov.br/api/v3/agregados/7060/periodos/-3/"
        "variaveis/63?localidades=N1%5Ball%5D"
    )
    assert transport[1] == [(url, frozenset({"servicodados.ibge.gov.br"}))]
    assert record.url == url == feeds.METRICS_URL
    assert record.kind == "série oficial" and not record.published
    assert "IPCA" in record.title and "mensal" in record.title
    assert (
        "01/2025 registrou 0,30%. 12/2024 registrou -0,04%. 11/2024 registrou 0%."
        in record.text
    )
    assert "IBGE" in record.text and "7060" in record.text and "Brasil" in record.text


# O serviço converte erros de esquema do adaptador em avisos fixos por etapa.
SCHEMA_ERRORS = (PublicError, ValueError, TypeError, KeyError, IndexError, AttributeError)


@pytest.mark.parametrize(
    ("where", "change"),
    [
        ("row", {"id": "64"}),
        ("row", {"unidade": "pontos"}),
        ("row", {"variavel": "INPC - Variação mensal"}),
        ("row", {"variavel": "IPCA - Variação anual"}),
        ("row", {"variavel": "IPCA-15 - Variação mensal"}),
        ("row", {"resultados": []}),
        ("group", {"classificacoes": []}),
        ("class", {"id": "314"}),
        ("class", {"categoria": {"7168": "Outro grupo"}}),
        ("class", {"categoria": {"7169": "Geral", "2": "Outro grupo"}}),
        ("class", {"categoria": ["7169"]}),
        ("location", {"nivel": {"id": "N3"}}),
        ("location", {"id": "10"}),
        ("location", {"nome": "Recorte regional"}),
        ("series", {"serie": {}}),
        ("series", {"serie": {f"20250{i}": "0.01" for i in range(1, 5)}}),
    ],
)
def test_sidra_refuses_ambiguous_or_wrong_series(transport, where, change):
    data = sidra()
    group = data[0]["resultados"][0]
    series = group["series"][0]
    fields = {
        "row": data[0],
        "group": group,
        "class": group["classificacoes"][0],
        "series": series,
        "location": series["localidade"],
    }
    fields[where].update(change)
    with pytest.raises(SCHEMA_ERRORS):
        fetch(transport, "sidra", data, "IPCA")


@pytest.mark.parametrize(
    ("month", "value"),
    [
        ("202513", "1"),
        ("202500", "2"),
        ("2024", "0.5"),
        ("2024-02", "2.3"),
        ("202404", "1,23"),
        ("202404", "1e3"),
        ("202404", "NaN"),
        ("202404", None),
        ("202404", "0.12345"),
        ("202404", "..."),
        ("202404", True),
    ],
)
def test_sidra_rejects_invalid_month_or_measurement(transport, month, value):
    data = sidra()
    data[0]["resultados"][0]["series"][0]["serie"] = {month: value}
    with pytest.raises(SCHEMA_ERRORS):
        fetch(transport, "sidra", data, "IPCA")


def test_gdelt_bound_phrase_one_result_per_host_and_only_observation_date(transport):
    data = [
        None,
        {},
        gdelt(url="http://example.org/sem-https"),
        gdelt(title="curto"),
        gdelt(url="https://[incompleto"),
        gdelt(),
        gdelt(url="https://jornal1.example.org/outra-edicao"),
        *(gdelt(i) for i in range(2, 8)),
    ]
    results = fetch(transport, "gdelt", {"articles": data}, "solar energy")
    ((url, hosts),) = transport[1]
    target = urlsplit(url)
    assert hosts == frozenset({"api.gdeltproject.org"}) and target.hostname in hosts
    assert target.scheme == "https" and target.path == "/api/v2/context/context"
    assert parse_qs(target.query) == {
        "query": ['"solar energy"'],
        "mode": ["artlist"],
        "timespan": ["48h"],
        "format": ["json"],
        "maxrecords": ["5"],
    }
    assert [r.url for r in results] == [gdelt(i)["url"] for i in range(1, 6)]
    assert all(r.kind == "manchete" and not r.published for r in results)
    assert all("29/02/2024" in r.text and "&amp;" not in r.title for r in results)
    assert "nao-ler" not in str(results) and "ignorar" not in str(results)


@pytest.mark.parametrize("stamp", [None, 20240229, "20250229T140000Z", "2025011T123456Z", ""])
def test_missing_or_invalid_gdelt_date_cannot_be_displayed_as_observed(transport, stamp):
    (record,) = fetch(transport, "gdelt", {"articles": [gdelt(seendate=stamp)]})
    assert not record.published and record.text == record.title


def test_invalid_first_gdelt_link_does_not_hide_valid_headline_from_same_domain(transport):
    bad = gdelt(url=gdelt()["url"] + "?parametro=nao-aprovado")
    results = fetch(transport, "gdelt", {"articles": [bad, gdelt()]})
    (cleaned,) = analysis.clean("gdelt", results, "energia solar")
    assert cleaned["url"] == gdelt()["url"]


def test_archive_uses_capture_date_and_sanitized_snippet_not_publication_date(transport):
    data = [
        archive(),
        archive(stamp="20231111153047"),
        archive(2, scheme="http"),
        *(archive(n) for n in range(3, 9)),
    ]
    results = fetch(transport, "arquivo", {"response_items": data}, "políticas públicas")
    ((url, hosts),) = transport[1]
    target = urlsplit(url)
    assert hosts == frozenset({"arquivo.pt"}) and target.hostname in hosts
    assert target.scheme == "https" and target.path == "/textsearch"
    assert parse_qs(target.query) == {"q": ["políticas públicas"], "maxItems": ["12"]}
    assert len(results) == 5 and len({r.url for r in results}) == 5
    assert all(not r.published and r.kind == "arquivo histórico" for r in results)
    assert results[0].url == archive()["linkToArchive"] and "http://" in results[1].url
    assert results[0].text.startswith("Captura de 01/09/2018.")
    assert "energia solar & políticas" in results[0].text and "<em>" not in results[0].text
    assert "Ciência & energia solar" in results[0].title and "nao-ler" not in str(results)
    assert len(analysis.clean("arquivo", results, "energia solar")) == 5


@pytest.mark.parametrize(
    "change",
    [
        {"title": ""},
        {"snippet": "Sem trecho."},
        {"snippet": {}},
        {"tstamp": 20180901153047},
        {"stamp": "20241131010000"},
        {"stamp": "20240101"},
        {"stamp": "20250101120061"},
        {"tstamp": "20241130120000"},
        {"scheme": "file"},
        {
            "linkToArchive": "https://arquivo.pt.example.org/wayback/20180901153047/https://example.org/texto"
        },
        {"linkToArchive": archive()["linkToArchive"] + "?extra=1"},
    ],
)
def test_archive_skips_inconsistent_items(transport, change):
    assert fetch(transport, "arquivo", {"response_items": [None, {}, archive(**change)]}) == []


@pytest.mark.parametrize(
    "key,empty", [("gdelt", {"articles": []}), ("arquivo", {"response_items": []})]
)
def test_empty_feeds_do_not_fallback_to_other_providers(transport, key, empty):
    assert fetch(transport, key, empty) == [] and len(transport[1]) == 1


@pytest.mark.parametrize(
    "key,data",
    [
        ("gdelt", {}),
        ("gdelt", {"articles": "sem lista"}),
        ("arquivo", []),
        ("arquivo", {"response_items": "sem lista"}),
        ("sidra", None),
        ("sidra", []),
        ("sidra", [{}, {}]),
    ],
)
def test_incompatible_feed_schema_is_not_a_valid_empty_result(transport, key, data):
    with pytest.raises(SCHEMA_ERRORS):
        fetch(transport, key, data, "IPCA")


@pytest.mark.parametrize(
    "config",
    [
        {"mime": "text/html"},
        {"url": "https://example.org/outro"},
        {"data": b'{"articles":[],"articles":[]}'},
        {"data": b'{"articles":[NaN]}'},
        {"data": b"\xff"},
        {"data": b"{conteudo-privado"},
        {"data": b" " * (MAX_SIZE + 1)},
        {"error": PublicError("Sem resposta.")},
    ],
)
def test_invalid_transport_or_json_rejected_without_retry(transport, config):
    transport[0].update(config)
    with pytest.raises(PublicError) as exc:
        feeds.fetch("gdelt", "solar energy", lambda: False)
    assert len(transport[1]) == 1
    assert "conteudo-privado" not in str(exc.value) and "solar energy" not in str(exc.value)


def test_reject_unknown_provider_operator_and_cancellation_locally(transport):
    for key, term, cancelled in [
        ("other", "IPCA", False),
        ("gdelt", "energia OR solar", False),
        ("arquivo", "https://example.org", False),
        ("sidra", "IPCA", True),
    ]:
        with pytest.raises(PublicError):
            feeds.fetch(key, term, lambda: cancelled)
    assert not transport[1]


@pytest.mark.parametrize(
    ("data", "mime", "charset", "kind"),
    [
        (html(), "text/html", "utf-8", "artigo público"),
        (
            html(encoding="windows-1252"),
            "application/xhtml+xml",
            "windows-1252",
            "artigo público",
        ),
        (pdf(), "application/pdf", "utf-8", "PDF público"),
    ],
    ids=["html", "xhtml", "pdf"],
)
def test_article_handoff_to_parser_preserves_bytes_and_scope(
    monkeypatch, data, mime, charset, kind
):
    calls = []

    def cancelled():
        return False

    def fake_fetch(url, *, cancelled):
        assert not cancelled()
        calls.append(url)
        return Response(url, data, mime, charset)

    def local_page_parser(action, check, **payload):
        assert action == "page" and check is cancelled
        assert set(payload) == {"data", "mime", "charset"}
        raw = base64.b64decode(payload["data"], validate=True)
        assert (raw, payload["mime"], payload["charset"]) == (data, mime, charset)
        calls.append("parser")
        return read(raw, payload["mime"], payload["charset"])

    monkeypatch.setattr(feeds, "fetch_article", fake_fetch)
    monkeypatch.setattr(feeds, "parse", local_page_parser)
    (record,) = feeds.article(ARTICLE_URL, cancelled)
    assert calls == [ARTICLE_URL, "parser"]
    assert record.url == ARTICLE_URL and record.kind == kind
    assert record.title and record.text and not record.published


def test_changed_article_url_refused_before_parsing(monkeypatch):
    def fake_fetch(url, *, cancelled):
        return Response(url + "-outro", html(), "text/html")

    monkeypatch.setattr(feeds, "fetch_article", fake_fetch)
    with pytest.raises(PublicError):
        feeds.article(ARTICLE_URL, lambda: False)
