"""Extratores somente em memória. O worker também limita tempo e recursos."""

from __future__ import annotations

import csv
import logging
import re
import warnings
import zipfile
from datetime import datetime
from email.utils import parsedate_to_datetime
from io import BytesIO, StringIO

from .policy import (
    MAX_BYTES,
    MAX_CHARS,
    Invalid,
    decode_json,
    extension,
    normalize,
    reject_credentials,
)

_MAX_XML = 4 * 1024 * 1024
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def csv_records(text: str) -> list[list[str]]:
    """Aceita tabelas regulares com cabeçalho e 2 a 80 colunas."""
    # A primeira linha não precisa ter todos os mesmos delimitadores dos dados.
    # Testar dialetos delimitados evita a heurística custosa de Sniffer.
    for sep in (",", ";", "\t"):
        rows: list[list[str]] = []
        try:
            for row in csv.reader(StringIO(text, newline=""), delimiter=sep, strict=True):
                if not row:
                    continue
                if not 2 <= len(row) <= 80 or (rows and len(row) != len(rows[0])):
                    break
                if len(rows) > 5_000:
                    raise Invalid("O CSV excede 5.000 registros.")
                rows.append(row)
            else:
                if len(rows) < 2:
                    continue
                keys = [x.strip().casefold() for x in rows[0]]
                if "" in keys or len(keys) != len(set(keys)):
                    continue
                return rows
        except csv.Error:
            continue
    raise Invalid("Revise o CSV. Use cabeçalhos únicos, 2 a 80 colunas regulares e ao menos um registro.")


def _html(value: str) -> str:
    from bs4 import BeautifulSoup, NavigableString, Tag

    if value.count("<") > 20_000:
        raise Invalid("HTML complexo demais.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        soup = BeautifulSoup(value, "html.parser")
    # Percurso iterativo sem mutar a árvore. Um elemento por vez, inclusive em
    # páginas com milhares de irmãos. Scripts, comentários e atributos não saem.
    skip = {"script", "style", "noscript", "template", "svg", "iframe", "object", "form"}
    blocks = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "title"}
    stack = [(soup, 0)]
    parts = []
    while stack:
        node, depth = stack.pop()
        if depth > 100:
            raise Invalid("HTML com mais de 100 níveis.")
        if type(node) is NavigableString:
            parts.append(str(node))
        elif isinstance(node, Tag):
            if node.name in skip or node.has_attr("hidden") or node.get("aria-hidden") == "true":
                continue
            if node.name in blocks:
                parts.append("\n")
                stack.append((None, depth))
            stack.extend((child, depth + 1) for child in reversed(node.contents))
        elif node is None:
            parts.append("\n")
    lines = (" ".join(line.split()) for line in " ".join(parts).splitlines())
    return "\n".join(line for line in lines if line)


def _xml(value: bytes | str):
    from defusedxml import ElementTree

    if len(value) > _MAX_XML or value.count(b"<" if isinstance(value, bytes) else "<") > 80_000:
        raise Invalid("O XML excede os limites de tamanho ou complexidade.")
    root = ElementTree.fromstring(value, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    stack = [(root, 1)]
    count = 0
    while stack:
        node, depth = stack.pop()
        count += 1
        if depth > 64 or count > 40_000:
            raise Invalid("Estrutura XML complexa demais.")
        stack.extend((child, depth + 1) for child in node)
    return root


def _date(value: str) -> str:
    if not value or len(value) > 100:
        return ""
    for parse in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            return parse(value).date().isoformat()
        except (ValueError, TypeError, OverflowError):
            pass
    return ""


def _field(entry, *tags: str) -> str:
    for name in tags:
        element = entry.find("{*}" + name)
        if element is not None:
            return " ".join(" ".join(element.itertext()).split())
    return ""


def _feed(text: str) -> str:
    root = _xml(text)
    if root.tag == "rss":
        entries = root.findall("./channel/item")
    elif root.tag in ("{http://www.w3.org/2005/Atom}feed", "feed"):
        entries = root.findall("./{*}entry")
    else:
        raise Invalid("Somente XML de feeds RSS 2.0 ou Atom.")
    if not 1 <= len(entries) <= 500:
        raise Invalid("O feed precisa conter de 1 a 500 itens.")
    rows = []
    for pos, entry in enumerate(entries, 1):
        title = _field(entry, "title")
        desc = _field(entry, "description", "summary", "content")
        date = _date(_field(entry, "pubDate", "published", "updated"))
        parts = [_html(t) if "<" in t else t for t in (title, desc)]
        if not any(parts):
            raise Invalid("Item do feed sem título nem descrição.")
        line = " — ".join(" ".join(p.split()) for p in [date, *parts] if p)
        rows.append(f"[Item {pos}] {line}")
    return "\n".join(rows)


def _docx(data: bytes) -> str:
    if not data.startswith(b"PK\x03\x04"):
        raise Invalid("Assinatura DOCX inválida.")
    with zipfile.ZipFile(BytesIO(data)) as archive:
        files = archive.infolist()
        if not 2 <= len(files) <= 500 or sum(x.file_size for x in files) > 24 * 1024 * 1024:
            raise Invalid("Pacote DOCX excede os limites de expansão.")
        names = set()
        for info in files:
            key = info.filename.casefold()
            if (key in names or info.flag_bits & 1 or key.startswith(("/", "\\"))
                    or "\\" in key or ".." in key.split("/") or key.endswith((".bin", ".exe"))
                    or "/embeddings/" in key or info.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)):
                raise Invalid("DOCX ambíguo, protegido ou com componentes não aceitos.")
            names.add(key)
        # Nenhum caminho do pacote é usado no sistema de arquivos.
        def part(path: str):
            info = archive.getinfo(path)
            if info.file_size > _MAX_XML or info.file_size > 200 * max(1, info.compress_size):
                raise Invalid("Expansão XML do DOCX acima do limite.")
            return _xml(archive.read(info))
        types = part("[Content_Types].xml")
        main_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
        if not any(x.get("PartName") == "/word/document.xml" and x.get("ContentType") == main_type
                   for x in types):
            raise Invalid("O pacote não declara um documento DOCX comum.")
        root = part("word/document.xml")
    body = root.find(_W + "body")
    if root.tag != _W + "document" or body is None:
        raise Invalid("Estrutura DOCX inválida.")
    lines, size = [], 0
    for paragraph in body.iter(_W + "p"):
        pieces = []
        for el in paragraph.iter():
            if el.tag == _W + "t" and el.text:
                pieces.append(el.text)
            elif el.tag in (_W + "tab", _W + "br", _W + "cr"):
                pieces.append(" ")
        line = " ".join("".join(pieces).split())
        if line:
            size += len(line)
            if size > MAX_CHARS:
                raise Invalid("DOCX excede 100.000 caracteres. Divida o material.")
            lines.append(line)
    return "\n".join(lines)


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader, apply_configuration

    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        raise Invalid("Assinatura PDF inválida ou arquivo incompleto.")
    lines, size = [], 0
    # Algumas mensagens do parser incluem trechos do documento. A execução ocorre
    # em processo dedicado, sem enviar os avisos de decodificação ao log.
    logger = logging.getLogger("pypdf")
    previous = logger.level
    try:
        logger.setLevel(logging.CRITICAL + 1)
        with warnings.catch_warnings(), apply_configuration(
            jbig2dec_binary=None, maximum_declared_stream_length=MAX_BYTES,
            array_based_stream_maximum_output_length=MAX_BYTES, array_maximum_element_count=20_000,
            dictionary_maximum_element_count=20_000, zlib_maximum_output_length=MAX_BYTES,
            lzw_maximum_output_length=MAX_BYTES, run_length_maximum_output_length=MAX_BYTES,
            jbig2_maximum_output_length=MAX_BYTES, brotli_maximum_output_length=MAX_BYTES,
            stream_filters_maximum_length=4, stream_decoding_work_maximum_length=MAX_BYTES * 4,
            stream_parsing_work_maximum_count=200_000, page_tree_maximum_entries=1000,
            page_tree_maximum_page_entries=1000, xform_maximum_invocations_per_extraction=250,
        ):
            warnings.simplefilter("ignore")
            reader = PdfReader(BytesIO(data), strict=True, xref_stream_maximum_entries=100_000)
            if reader.is_encrypted:
                raise Invalid("Remova a proteção do PDF antes de importar.")
            if not 1 <= len(reader.pages) <= 80:
                raise Invalid("O PDF precisa ter de 1 a 80 páginas.")
            for number, page in enumerate(reader.pages, 1):
                value = page.extract_text().replace("\f", "\n").strip()
                size += len(value)
                if size > MAX_CHARS:
                    raise Invalid("PDF excede 100.000 caracteres. Divida o material.")
                if value:
                    # Apenas o extrator pode introduzir uma marca de página.
                    body = normalize(value)
                    body = re.sub(r"(?m)^\s*\[\s*Página\s+([0-9]{1,2})\s*\]\s*$", r"〔Página \1〕", body)
                    lines.append(f"[Página {number}]\n{body}")
            reader.close()
    finally:
        logger.setLevel(previous)
    if not lines:
        raise Invalid("O PDF não tem texto extraível. Faça OCR local antes de importar.")
    return "\n".join(lines)


def extract(name: str, data: bytes) -> str:
    """Devolve texto não confiável. Nunca cria arquivos nem interpreta instruções."""
    ext = extension(name)
    if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_BYTES:
        raise Invalid("Use um arquivo não vazio de até 4 MiB.")
    try:
        if ext == ".pdf":
            return normalize(_pdf(data))
        if ext == ".docx":
            return normalize(_docx(data))
        if b"\x00" in data or data.startswith((b"PK\x03\x04", b"%PDF-", b"GIF87a", b"GIF89a")):
            raise Invalid("Conteúdo binário não permitido neste formato.")
        text = data.decode("utf-8-sig")
        if ext in (".rss", ".atom", ".xml", ".html", ".htm"):
            reject_credentials(text)
            return normalize(_html(text) if ext in (".html", ".htm") else _feed(text))
        text = normalize(text)
        if ext == ".json":
            decode_json(text)
        elif ext == ".csv":
            csv_records(text)
        return text
    except Invalid:
        raise
    except UnicodeError:
        raise Invalid("Texto inválido. Salve o material em UTF-8.") from None
    except Exception:
        raise Invalid("Não foi possível ler o arquivo. Confira formato, integridade e limites.") from None
