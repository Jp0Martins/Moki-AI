"""Extração editorial dentro do parser isolado. Sem rede ou leitura de links embutidos."""

from datetime import date
import re

from bs4 import BeautifulSoup

from .extractors import extract
from .policy import Invalid, normalize, short


def article(data, mime, charset):
    if not data or len(data) > 2 * 1024 * 1024:
        raise Invalid("O arquivo da página está vazio ou excede o limite de leitura.")
    if mime == "application/pdf":
        text = extract("publicacao.pdf", data)
        parts = [
            line
            for line in text.splitlines()
            if line.strip() and not line.startswith("[Página ")
        ]
        return dict(
            title=short(parts[0] if parts else "Documento PDF", 150),
            text=text,
            published="",
            kind="PDF público",
        )
    if mime not in ("text/html", "application/xhtml+xml") or charset not in (
        "utf-8",
        "utf8",
        "windows-1252",
        "iso-8859-1",
        "us-ascii",
    ):
        raise Invalid("A página usa um formato indisponível para este leitor.")
    if data.count(b"<") > 40_000 or b"\0" in data:
        raise Invalid("Página complexa demais. Indique um artigo mais curto.")
    try:
        decoded = data.decode(charset)
    except UnicodeError:
        raise Invalid(
            "A codificação da página não corresponde à informada pelo site."
        ) from None
    soup = BeautifulSoup(decoded, "html.parser")
    published = ""
    for meta in soup.find_all("meta"):
        name = str(meta.get("name") or meta.get("property") or meta.get("itemprop") or "").lower().strip()
        value = str(meta.get("content") or "").strip()
        if (
            name == "isaccessibleforfree" or "isaccessibleforfree" in str(meta.get("itemprop", "")).casefold().split()
        ) and value.casefold() in ("false", "0"):
            raise Invalid("O editor sinaliza acesso restrito. Use uma fonte aberta.")
        if name in ("robots", "moki", "googlebot", "bingbot", "gptbot") and re.search(
            r"\b(noai|none|noindex|noarchive|nosnippet|max-snippet(?!\s*:\s*-1(?:\s*[,;]|\s*$)))\b",
            value,
            re.I,
        ):
            raise Invalid(
                "A fonte restringe a leitura ou o registro de trechos. Consulte o editor."
            )
        if name in {
            "datepublished",
            "article:published_time",
            "og:published_time",
            "citation_publication_date",
            "dc.date.issued",
        }:
            try:
                published = date.fromisoformat(value[:10]).isoformat()
            except ValueError:
                pass
    # Uma página marcada como paga ou de uso restrito não é um artigo público aceito.
    if re.search(r'"isAccessibleForFree"\s*:\s*"?false', decoded, re.I):
        raise Invalid("O editor sinaliza acesso restrito. Use uma fonte aberta.")
    if soup.find("input", attrs={"type": re.compile("^password$", re.I)}):
        raise Invalid("Há uma área de login na página. Use uma publicação aberta.")
    for element in soup.find_all(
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
            "input",
            "select",
        ]
    ):
        element.decompose()
    for tag in soup.find_all(True):
        if not tag.attrs:
            continue
        style = re.sub(r"\s+", "", str(tag.get("style", "")).casefold())
        if (
            tag.has_attr("hidden")
            or str(tag.get("aria-hidden", "")).strip().casefold() == "true"
            or tag.has_attr("inert")
            or tag.has_attr("data-nosnippet")
            or re.search(
                r"(?:^|;)(?:display:none|visibility:(?:hidden|collapse)|(?:opacity|font-size):[+-]?(?:0+(?:\.0*)?|\.0+)(?:%|[a-z]+)?)(?:!important)?(?:;|$)",
                style,
            )
        ):
            tag.decompose()
    region = (
        soup.find("article")
        or soup.find("main")
        or soup.find(attrs={"role": "main"})
        or soup.body
    )
    if not region:
        raise Invalid("A página não oferece um artigo público legível.")
    heading = region.find("h1") or soup.find("h1") or soup.title
    if not heading:
        raise Invalid("Não foi identificado o título de um documento público.")
    title = short(heading.get_text(" ", strip=True), 200)
    text = []
    seen = set()
    for p in region.find_all(["p", "h2", "h3", "li", "blockquote", "tr", "dt", "dd"]):
        if p.find(["p", "li", "tr"]):
            continue
        line = " ".join(p.stripped_strings)
        line = " ".join(line.split())
        if len(line) < 20 or line in seen or len(line) > 5000:
            continue
        if len(" ".join(a.get_text(strip=True) for a in p.find_all("a"))) > 0.75 * len(line):
            continue
        text.append(line)
        seen.add(line)
    body = "\n".join(text)
    if not title or len(body) < 130:
        raise Invalid(
            "Não encontrei texto editorial suficiente. Use uma página estática ou um PDF público."
        )
    return dict(
        title=normalize(title),
        text=normalize(body[:100_000]),
        published=published,
        kind="artigo público",
    )
