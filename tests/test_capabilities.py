"""Materiais sintéticos em memória. Nenhum serviço de terceiros ou chamada de IA."""

from __future__ import annotations

import io
import json
import socket
import subprocess
import sys
import zipfile

import pytest

from server.capabilities import CATALOG, EXTENSIONS, analyze, extract
from server.capabilities.policy import Invalid

NOTE = """2026-11-02 — Instituto Aurora coordena Projeto Horizonte.
2026-11-07 — Fundação Lume financia Projeto Horizonte.
2026-11-09 — Projeto Horizonte publicou Boletim Farol.
Hipótese: O atraso pode afetar a segunda etapa.
Inferência: O calendário precisa de revisão.
Fato: A cobertura está completa.
"""
HEADERS = {
    "transport": "https",
    "headers": {
        "Content-Security-Policy": "default-src 'self'",
        "Strict-Transport-Security": "max-age=0",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    },
}
MANIFEST = {
    "name": "laboratorio",
    "private": True,
    "dependencies": {"alfa": "1.2.3", "beta": "^1.0.0", "@lab/gama": "1.0.0"},
    "devDependencies": {"delta": "workspace:*"},
    "scripts": {"prepare": "ROTINA_SINTETICA"},
}
RSS = b"""<rss version="2.0"><channel><title>Oficina</title>
<item><title>Boletim inicial</title><pubDate>Thu, 03 Dec 2026 07:00:00 GMT</pubDate>
<description><![CDATA[<p>Material autorizado</p><script>NAO_INCLUIR</script>]]></description>
<link>https://example.invalid/preliminar</link></item></channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<title>Boletim final</title><updated>2026-12-05T00:00:00Z</updated>
<summary>Publicacao encerrada.</summary></entry></feed>"""
CSV = "grupo;valor;data\nA;5,4;02/12/2026\nB;8,9;20/12/2026\nB;8,9;20/12/2026\nC;;21/12/2026"
HTML = b"""<!DOCTYPE html><html><head><title>Oficina</title><style>OCULTO</style></head>
<body><p>Documento <strong>de teste</strong></p><input type="password">
<script>OCULTO</script><div hidden>OCULTO</div><a href="https://example.invalid/">Site</a></body></html>"""


def _docx(extra=None, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"):
    result = io.BytesIO()
    xml = """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
    <w:body><w:p><w:r><w:t>Instituto Aurora </w:t><w:t>coordena Projeto Horizonte.</w:t></w:r></w:p>
    <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Publicado em 20/12/2026.</w:t></w:r></w:p>
    </w:tc></w:tr></w:tbl></w:body></w:document>"""
    with zipfile.ZipFile(result, "w", compression=zipfile.ZIP_DEFLATED) as files:
        files.writestr("[Content_Types].xml", f'<Types><Override PartName="/word/document.xml" ContentType="{content_type}"/></Types>')
        files.writestr("word/document.xml", xml)
        for name, data in (extra or {}).items():
            files.writestr(name, data)
    return result.getvalue()


def _pdf(pages=2, *, blank=False, encrypted=False):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    fonts = DictionaryObject({
        NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                           NameObject("/Subtype"): NameObject("/Type1"),
                                           NameObject("/BaseFont"): NameObject("/Helvetica")})
    })
    for index in range(pages):
        page = writer.add_blank_page(width=300, height=300)
        if not blank:
            page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 20 180 Td (Boletim numero {index + 1}) Tj ET".encode())
            page[NameObject("/Contents")] = stream
    if encrypted:
        writer.encrypt("sintetico")
    result = io.BytesIO()
    writer.write(result)
    return result.getvalue()


def _review(name, data):
    text = extract(name, json.dumps(data).encode())
    return analyze("security", name, text, "Conferir a amostra de laboratório")


def _verify(result):
    assert result["tool"] in {"research", "headers", "dependencies"}
    assert 1 <= len(result["summary"]) <= 520
    assert 1 <= len(result["findings"]) <= 12
    assert len(result["relations"]) <= 15
    for item in result["findings"]:
        assert 1 <= len(item["title"]) <= 90
        assert 1 <= len(item["detail"]) <= 420
        assert 1 <= len(item["source"]) <= 120
        assert item["classification"] in {"fact", "claim", "inference", "hypothesis"}
        assert item["severity"] in {"info", "low", "medium", "high"}
        assert item["confidence"] in {"low", "medium", "high"}
    for item in result["relations"]:
        assert 1 <= len(item["subject"]) <= 80
        assert 1 <= len(item["object"]) <= 80
        assert 1 <= len(item["predicate"]) <= 60


def test_catalog_policy():
    assert len(EXTENSIONS) == len(set(EXTENSIONS))
    assert len(CATALOG) == len({item["id"] for item in CATALOG})
    assert {item["category"] for item in CATALOG} == set("ABCD")
    for entry in CATALOG:
        assert all(entry.values())
        assert entry["url"].startswith("https://")
        assert entry["status"] in {"available", "disabled"}
        if entry["category"] != "A" and entry["id"] != "nasa":
            assert entry["status"] == "disabled"
    assert {item["id"] for item in CATALOG if item["status"] == "available"} == {
        "research", "compare", "headers", "dependencies", "text", "docx", "pdf", "html", "feed", "nasa"
    }


@pytest.mark.parametrize(("ext", "data", "expected"), [
    (".txt", b"\xef\xbb\xbfTexto local\r\nData", "Texto local\nData"),
    (".md", NOTE.encode(), "Projeto Horizonte"),
    (".json", json.dumps(HEADERS).encode(), "nosniff"),
    (".csv", CSV.encode(), "grupo;valor"),
    (".htm", HTML, "Documento de teste"),
    (".html", HTML, "Documento de teste"),
    (".xml", RSS, "[Item 1] 2026-12-03"),
    (".rss", RSS, "Material autorizado"),
    (".atom", ATOM, "2026-12-05"),
    (".docx", _docx(), "Publicado em 20/12/2026."),
    (".pdf", _pdf(), "[Página 2]\nBoletim numero 2"),
])
def test_every_format_runs_without_browser_or_process(monkeypatch, ext, data, expected):
    def forbidden(*args, **kwargs):
        pytest.fail("Um extrator tentou abrir rede ou executar processo.")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    name = f"material{ext.upper()}"
    result = extract(name, data)
    assert expected in result
    assert "OCULTO" not in result and "example.invalid" not in result and "NAO_INCLUIR" not in result
    _verify(analyze("research", name, result, "O que está documentado?"))


@pytest.mark.parametrize(("name", "data"), [
    ("../material.txt", b"x"), ("pasta\\material.txt", b"x"), (".env", b"x"),
    ("outro.rar", b"x"), ("k" * 180 + ".md", b"x"), ("a\u202etxt.md", b"x"),
    ("teste.txt", b"\x00\xab"), ("vazio.txt", b"  "), ("corrompido.txt", b"\xff"),
    ("longo.txt", b"A" * 100_001), ("enorme.pdf", b"B" * 4_194_305),
    ("vazio.txt", b""), ("sem_ponto", b"texto"), ("a.md", b"texto\x01"),
    ("teste.html", b"<script>apenas codigos</script>"),
    ("dados.csv", b"sem separador"), ("dados.csv", b"a,a\n1,2"),
    ("dados.csv", b"a,b,c\n2,3"), ("dados.csv", b"a,b\n" + b"1,2\n" * 5001),
    ("form.json", b'{"a":1,"a":2}'), ("form.json", b'{"a":1e999}'), ("form.json", b"NaN"),
    ("form.json", b'{"sem_valor":'), ("form.json", b'{"x":"\\udfff"}'),
    ("form.json", b"[" * 50 + b"]" * 50), ("doc.xml", b"<comentario/>"),
    ("doc.rss", b"<!DOCTYPE rss><rss><channel><item><title>Texto</title></item></channel></rss>"),
    ("doc.atom", b"<feed/>"), ("doc.rss", b"<rss><channel><item/></channel></rss>"),
    ("doc.docx", b"nao-zip"), ("doc.docx", _docx({"word/vbaProject.bin": b"nada"})),
    ("doc.docx", _docx({"../fora.txt": b"nada"})), ("doc.docx", _docx(content_type="outro")),
    ("doc.pdf", b"nao-pdf"), ("doc.pdf", _pdf(blank=True)),
    ("doc.pdf", _pdf(pages=81, blank=True)), ("doc.pdf", _pdf(encrypted=True)),
])
def test_malformed_or_out_of_scope(name, data):
    with pytest.raises(Invalid):
        extract(name, data)


@pytest.mark.parametrize("text", [
    "password = valor-falso", "Authorization: Bearer token-sintetico",
    '{"api_\\u006bey":"valor-falso"}', '{"Set-Cookie":"valor-falso"}',
    "https://nome:valor-falso@example.invalid", "sk-" + "F" * 25,
    "-----BEGIN " + "PRIVATE KEY-----", "AP\u200bI_KEY = valor-falso",
])
def test_secrets_never_echoed(text):
    name = "form.json" if text.startswith("{") else "x.txt"
    with pytest.raises(Invalid) as caught:
        extract(name, text.encode())
    assert "credencial" in str(caught.value)
    assert text not in str(caught.value) and "valor-falso" not in str(caught.value)


def test_research_provenance_typing_graph_and_no_fake_facts():
    result = analyze("research", "referencia.md", NOTE, "Quem coordena o projeto?")
    assert result == analyze("research", "referencia.md", NOTE, "Quem coordena o projeto?")
    _verify(result)
    assert len(result["relations"]) == 3
    assert {"subject": "Fundação Lume", "predicate": "financia", "object": "Projeto Horizonte"} in result["relations"]
    findings = {x["source"]: x for x in result["findings"]}
    assert findings["Linha 4"]["classification"] == "hypothesis"
    assert findings["Linha 5"]["classification"] == "inference"
    assert findings["Linha 6"]["classification"] == "claim"
    assert findings["Linha 1 e Linha 3"]["classification"] == "fact"
    assert "2026-11-09" in findings["Linha 1 e Linha 3"]["detail"]


def test_explicit_relation_and_negation():
    text = ("Instituto Aurora não coordena Projeto Horizonte.\n"
            "Relação: Fundação Lume | apoia | Projeto Horizonte\n" * 3)
    result = analyze("research", "plano.txt", text, "Mapear fontes")
    assert result["relations"] == [{"subject": "Fundação Lume", "predicate": "apoia", "object": "Projeto Horizonte"}]


def test_calendar_and_metric_disagreement_are_cautious():
    data = "Vagas: 17\nVagas: 20\nDia impossível 31/02/2026\nAviso de 02/11/2026"
    result = analyze("research", "plano.txt", data, "Levantar quantidades")
    hypotheses = [x for x in result["findings"] if x["classification"] == "hypothesis"]
    assert hypotheses[0]["source"] == "Linha 1 e Linha 2"
    assert hypotheses[0]["confidence"] == "low"
    facts = [x["detail"] for x in result["findings"] if x["classification"] == "fact"]
    assert "2026-11-02" in facts[0] and "2026-02-31" not in facts[0]


def test_csv_descriptive_stats_and_duplicates():
    result = analyze("research", "tabela.csv", CSV, "valores e ausências")
    facts = [x for x in result["findings"] if x["classification"] == "fact"]
    assert "4 registros" in facts[0]["detail"] and "1 repeti" in facts[0]["detail"]
    assert facts[1]["source"] == "Coluna 2" and "5.4 e 8.9" in facts[1]["detail"]
    assert "2026-12-21" in facts[2]["detail"]


def test_goal_priority_and_output_caps():
    text = "\n".join(f"Relação: Grupo {i} | apoia | Projeto Horizonte" for i in range(90))
    text += "\nO financiamento foi aprovado na reunião final."
    result = analyze("research", "plano.txt", text, "financiamento reunião")
    _verify(result)
    assert len(result["findings"]) == 12
    assert len(result["relations"]) == 15
    assert "financiamento" in result["findings"][1]["detail"]


def test_tiny_input_still_has_factual_metadata():
    _verify(analyze("research", "x.txt", "A", "O que há?"))


def test_data_minimization_keeps_original_local():
    private = ["oficina@example.invalid", "000.000.000-00", "(11) 90000-0000", "https://example.invalid/nota"]
    text = "Revisar os contatos do teste " + " e ".join(private)
    assert extract("texto.txt", text.encode()) == text
    result = analyze("research", "texto.txt", text, "Revisar contatos")
    assert all(value not in str(result) for value in private)
    assert "[dado omitido]" in str(result)


@pytest.mark.parametrize("name,raw", [
    ("HTML.html", b"<div>" * 110 + b"teste" + b"</div>" * 110),
    ("teste.xml", b"<rss>" + b"<x>" * 70 + b"</x>" * 70 + b"</rss>"),
    ("texto.md", b"%PDF-1.7"),
    ("teste.atom", b"<feed>" + b"<entry><title>x</title></entry>" * 501 + b"</feed>"),
])
def test_nested_limits_and_signature(name, raw):
    with pytest.raises(Invalid):
        extract(name, raw)


def test_page_and_item_locators():
    pdf = analyze("research", "material.pdf", extract("material.pdf", _pdf()), "Boletim")
    assert "Página 2 · linha 1" in {x["source"] for x in pdf["findings"]}
    feed = analyze("research", "material.rss", extract("material.rss", RSS), "Boletim")
    assert "Item 1" in {x["source"] for x in feed["findings"]}


def test_header_profile_mixed_and_all_controls():
    check = _review("headers.json", HEADERS)
    _verify(check)
    assert check["tool"] == "headers"
    assert len(check["findings"]) == 4
    assert [x["source"] for x in check["findings"] if x["severity"] != "info"] == ["$.headers.Strict-Transport-Security"]
    assert "3 de 4" in check["summary"]
    adjusted = {"transport": "https", "headers": {**HEADERS["headers"], "Strict-Transport-Security": "max-age=31536000"}}
    assert "4 de 4" in _review("headers.json", adjusted)["summary"]
    assert "0 de 4" in _review("headers.json", {"transport": "https", "headers": {}})["summary"]


def test_manifest_review_does_not_echo_or_launch_scripts(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Um manifesto não pode iniciar processos.")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    result = _review("package.json", MANIFEST)
    _verify(result)
    assert result["tool"] == "dependencies"
    assert len(result["relations"]) == 4
    assert "2 com versão numérica exata" in result["summary"]
    assert "ROTINA_SINTETICA" not in str(result)
    assert "prepare" in str(result)


@pytest.mark.parametrize(("name", "data"), [
    ("headers.json", {"headers": {}}),
    ("headers.json", {"headers": [], "transport": "https"}),
    ("headers.json", {"headers": {"x": "extra"}, "transport": "https"}),
    ("headers.json", {"headers": {"Referrer-Policy": "a", "referrer-policy": "b"}, "transport": "https"}),
    ("headers.json", {**HEADERS, "url": "https://example.invalid"}),
    ("headers.json", MANIFEST), ("package.json", HEADERS), ("lib.json", MANIFEST),
    ("package.json", {"dependencies": []}), ("package.json", {"dependencies": {"lib": 42}}),
    ("package.json", {"dependencies": {"../lib": "1"}}), ("package.json", {"dependencies": {}, "private": "true"}),
    ("package.json", {"dependencies": {}, "scripts": ["a"]}), ("headers.json", ["a"]),
])
def test_security_inputs_closed(name, data):
    with pytest.raises(Invalid):
        _review(name, data)


def test_invalid_kind_and_goal():
    with pytest.raises(Invalid):
        analyze("other", "x.md", "X", "objetivo")
    with pytest.raises(Invalid):
        analyze("research", "x.md", "X", "x" * 501)


@pytest.mark.skipif(sys.platform != "darwin", reason="O perfil de isolamento é do macOS")
def test_sandbox_parsers_and_lab():
    from server.isolation import extract as isolated_extract
    from server.isolation import parse

    for name, data in [("material.pdf", _pdf()), ("folha.docx", _docx()), ("aviso.html", HTML), ("noticias.rss", RSS)]:
        assert isolated_extract(name, data) == extract(name, data)
    local = isolated_extract("headers.json", json.dumps(HEADERS).encode())
    assert parse("analyze", name="headers.json", text=local, kind="security", goal="Checar amostra") == _review("headers.json", HEADERS)
    assert parse("analyze", name="projeto.md", text=NOTE, kind="research", goal="Checar amostra") == analyze("research", "projeto.md", NOTE, "Checar amostra")
