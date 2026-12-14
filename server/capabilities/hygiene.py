"""Higiene de metadados de documentos próprios. Roda no processo isolado, sem rede nem banco.

Aponta o que um arquivo revelaria se fosse publicado: autoria, empresa, histórico de revisão,
comentários, alterações controladas, texto oculto, modelos externos, scripts em PDF, contatos,
endereços internos e caminhos locais. Nada é alterado no arquivo.
"""

from __future__ import annotations

import io
import re
import zipfile

from defusedxml import ElementTree

from .policy import Invalid, extension

_EMAIL = re.compile(r"\b[\w.%+-]{1,64}@[\w.-]{1,200}\.[a-z]{2,30}\b", re.I)
_PHONE = re.compile(r"(?<!\d)(?:\+?55[ -]?)?\(?\d{2}\)?[ -]?\d{4,5}[ -]?\d{4}(?!\d)")
_CPF = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_INTERNAL_IP = re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
_PATH = re.compile(r"(?:[A-Z]:\\Users\\[^\\\s]{1,40}|/(?:Users|home)/[\w.-]{1,40})")
_INTERNAL_HOST = re.compile(r"\b[\w-]{1,40}\.(?:local|lan|intranet|corp|internal)\b", re.I)
_NS = {
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "ep": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
}
MAX_FINDINGS = 20


def _finding(severity, title, detail):
    return dict(severity=severity, title=title[:120], detail=" ".join(str(detail).split())[:400])


def _text_checks(text, out):
    emails = set(_EMAIL.findall(text))
    if emails:
        out.append(_finding("medium", "Endereços de e-mail no conteúdo", f"{len(emails)} endereços distintos. Confirme se podem ser publicados."))
    phones = _PHONE.findall(text)
    if phones:
        out.append(_finding("medium", "Telefones no conteúdo", f"{len(phones)} ocorrências com formato de telefone."))
    if _CPF.search(text):
        out.append(_finding("high", "Possíveis CPFs no conteúdo", f"{len(_CPF.findall(text))} ocorrências com formato de CPF."))
    ips = set(_INTERNAL_IP.findall(text))
    if ips:
        out.append(_finding("medium", "Endereços IP internos", f"{len(ips)} endereços de redes privadas revelam a topologia interna."))
    hosts = set(h.lower() for h in _INTERNAL_HOST.findall(text))
    if hosts:
        out.append(_finding("medium", "Nomes de máquinas internas", ", ".join(sorted(hosts)[:5])))
    paths = set(_PATH.findall(text))
    if paths:
        out.append(_finding("low", "Caminhos locais com nome de usuário", f"{len(paths)} caminhos como {sorted(paths)[0][:40]}."))


def _xml(archive, name):
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > 8 * 1024 * 1024:
        raise Invalid("Parte interna grande demais para conferência.")
    return ElementTree.fromstring(archive.read(name), forbid_dtd=True)


def _docx(data, out):
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Invalid("DOCX inválido.") from None
    with archive:
        if len(archive.infolist()) > 400:
            raise Invalid("Pacote com partes demais.")
        core = _xml(archive, "docProps/core.xml")
        if core is not None:
            fields = {
                "autor": core.findtext("dc:creator", "", _NS),
                "última edição por": core.findtext("cp:lastModifiedBy", "", _NS),
                "revisão": core.findtext("cp:revision", "", _NS),
                "palavras-chave": core.findtext("cp:keywords", "", _NS),
            }
            names = {k: v.strip() for k, v in fields.items() if v and v.strip()}
            if names.get("autor") or names.get("última edição por"):
                out.append(_finding("medium", "Autoria nas propriedades do arquivo",
                                    "; ".join(f"{k}: {names[k][:60]}" for k in ("autor", "última edição por") if k in names)))
            if names.get("revisão") and names["revisão"].isdigit() and int(names["revisão"]) > 1:
                out.append(_finding("low", "Histórico de revisões", f"O arquivo registra {names['revisão']} revisões."))
        app = _xml(archive, "docProps/app.xml")
        if app is not None:
            company = app.findtext("ep:Company", "", _NS).strip()
            manager = app.findtext("ep:Manager", "", _NS).strip()
            template = app.findtext("ep:Template", "", _NS).strip()
            if company or manager:
                out.append(_finding("low", "Empresa ou gestor nas propriedades", "; ".join(x[:60] for x in (company, manager) if x)))
            if template and template.lower() not in ("normal.dotm", "normal"):
                out.append(_finding("low", "Modelo de origem identificado", template[:80]))
        if "docProps/custom.xml" in archive.namelist():
            out.append(_finding("low", "Propriedades personalizadas", "O pacote traz propriedades personalizadas. Revise antes de publicar."))
        comments = _xml(archive, "word/comments.xml")
        if comments is not None:
            count = len(comments.findall("w:comment", _NS))
            if count:
                out.append(_finding("high", "Comentários de revisão", f"{count} comentários permanecem no arquivo."))
        document = _xml(archive, "word/document.xml")
        if document is not None:
            inserted = len(document.findall(".//w:ins", _NS))
            deleted = len(document.findall(".//w:del", _NS))
            hidden = len(document.findall(".//w:vanish", _NS))
            if inserted or deleted:
                out.append(_finding("high", "Alterações controladas não aceitas",
                                    f"{inserted} inserções e {deleted} exclusões podem revelar versões anteriores."))
            if hidden:
                out.append(_finding("high", "Texto oculto", f"{hidden} trechos marcados como ocultos."))
            body = " ".join(t.text or "" for t in document.iter("{%s}t" % _NS["w"]))
            _text_checks(body, out)
        rels = archive.read("word/_rels/document.xml.rels") if "word/_rels/document.xml.rels" in archive.namelist() else b""
        if b'TargetMode="External"' in rels:
            out.append(_finding("medium", "Relações externas", "O documento aponta para recursos externos, como modelos ou imagens remotas."))
        settings = archive.read("word/_rels/settings.xml.rels") if "word/_rels/settings.xml.rels" in archive.namelist() else b""
        if b"attachedTemplate" in settings:
            out.append(_finding("medium", "Modelo anexado externo", "O documento referencia um modelo fora do arquivo."))
        embedded = [n for n in archive.namelist() if n.startswith("word/embeddings/")]
        if embedded:
            out.append(_finding("medium", "Objetos incorporados", f"{len(embedded)} arquivos incorporados podem trazer metadados próprios."))


def _pdf(data, out):
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        info = reader.metadata or {}
    except Exception:
        raise Invalid("PDF inválido.") from None
    author = str(info.get("/Author", "") or "").strip()
    creator = str(info.get("/Creator", "") or "").strip()
    producer = str(info.get("/Producer", "") or "").strip()
    if author:
        out.append(_finding("medium", "Autoria nos metadados do PDF", author[:80]))
    if creator or producer:
        out.append(_finding("low", "Software de criação identificado", "; ".join(x[:60] for x in (creator, producer) if x)))
    try:
        root = reader.trailer["/Root"]
        names = root.get("/Names", {}) if hasattr(root, "get") else {}
        if "/JavaScript" in names or "/OpenAction" in root:
            out.append(_finding("high", "Ações automáticas no PDF", "O arquivo declara JavaScript ou ação de abertura."))
        if "/EmbeddedFiles" in names:
            out.append(_finding("medium", "Arquivos anexados ao PDF", "Há arquivos incorporados ao documento."))
        if "/Metadata" in root:
            out.append(_finding("info", "Metadados XMP", "O PDF traz um bloco XMP que pode repetir autoria e histórico."))
    except Exception:
        pass
    annotations = 0
    text = []
    for page in reader.pages[:80]:
        try:
            annotations += len(page.get("/Annots") or [])
            text.append(page.extract_text() or "")
        except Exception:
            continue
    if annotations:
        out.append(_finding("medium", "Anotações no PDF", f"{annotations} anotações ou comentários nas páginas."))
    _text_checks("\n".join(text), out)


def _html(raw, out):
    text = raw.decode("utf-8", "replace")
    comments = re.findall(r"<!--(.*?)-->", text, re.S)
    if comments:
        out.append(_finding("medium", "Comentários no HTML", f"{len(comments)} comentários aparecem para qualquer visitante."))
    generator = re.search(r"<meta[^>]+name=[\"']generator[\"'][^>]+content=[\"']([^\"']{1,80})", text, re.I)
    if generator:
        out.append(_finding("low", "Gerador declarado", generator[1]))
    author = re.search(r"<meta[^>]+name=[\"']author[\"'][^>]+content=[\"']([^\"']{1,80})", text, re.I)
    if author:
        out.append(_finding("low", "Autor declarado no HTML", author[1]))
    _text_checks(re.sub(r"<[^>]{0,2000}>", " ", text), out)


def hygiene(name: str, data: bytes) -> list[dict]:
    ext = extension(name)
    out: list[dict] = []
    if ext == ".docx":
        _docx(data, out)
    elif ext == ".pdf":
        _pdf(data, out)
    elif ext in (".html", ".htm"):
        _html(data, out)
    else:
        _text_checks(data.decode("utf-8", "replace"), out)
    order = dict(high=0, medium=1, low=2, info=3)
    out.sort(key=lambda f: order[f["severity"]])
    return out[:MAX_FINDINGS]
