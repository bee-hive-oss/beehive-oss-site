#!/usr/bin/env python3
"""Build the articles index, reading pages, and RSS feed.

Reads Markdown files from content/articles and writes
public/articles/ plus public/rss.xml. Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONTENT = ROOT / "content" / "articles"
DEFAULT_OUT = ROOT / "public"
SITE_ORIGIN = "https://beehiveoss.org"
FALLBACK_IMAGE = SITE_ORIGIN + "/og-image.png"
FALLBACK_ALT = "Bee Hive OSS logo, a gold honeycomb in a hexagon, beside the headline Don't trust the bots. Check the receipt."
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
KEY_RE = re.compile(r"^[a-z0-9_]+$")
HEADING_RE = re.compile(r"^(#{1,3}) +(.*?)\s*$")
UL_RE = re.compile(r"^[-*] +(.*)$")
OL_RE = re.compile(r"^(\d+)\. +(.*)$")
TRAILING_HASHES_RE = re.compile(r"\s+#+\s*$")


@dataclass(frozen=True)
class Article:
    slug: str
    title: str
    when: date
    summary: str
    cover: str | None
    cover_alt: str
    body: str
    source: Path
    cover_path: Path | None


def show(path: Path) -> str:
    return path.as_posix()


def fail_lines(lines: list[str]) -> int:
    for line in lines:
        print(line, file=sys.stderr)
    return 1


def escaped(src: str, index: int) -> bool:
    slashes = 0
    cursor = index - 1
    while cursor >= 0 and src[cursor] == "\\":
        slashes += 1
        cursor -= 1
    return slashes % 2 == 1


def find_token(src: str, start: int, token: str) -> int:
    pos = start
    while True:
        found = src.find(token, pos)
        if found == -1:
            return -1
        if escaped(src, found):
            pos = found + 1
            continue
        return found


def underscore_edge(src: str, index: int, length: int, opener: bool) -> bool:
    prev = src[index - 1] if index > 0 else ""
    nxt = src[index + length] if index + length < len(src) else ""
    if opener:
        if prev.isalnum():
            return False
        return nxt != "" and not nxt.isspace()
    if nxt.isalnum():
        return False
    return prev != "" and not prev.isspace()


def find_underscore(src: str, start: int, token: str) -> int:
    pos = start
    while True:
        found = find_token(src, pos, token)
        if found == -1:
            return -1
        if underscore_edge(src, found, len(token), opener=False):
            return found
        pos = found + 1


def parse_link(src: str, index: int) -> tuple[str, str, int] | None:
    """index points at '['. Return label, url, and the index after ')'."""
    if index >= len(src) or src[index] != "[":
        return None
    depth = 1
    cursor = index + 1
    while cursor < len(src):
        if src[cursor] == "\\" and cursor + 1 < len(src):
            cursor += 2
            continue
        if src[cursor] == "[":
            depth += 1
        elif src[cursor] == "]":
            depth -= 1
            if depth == 0:
                break
        cursor += 1
    else:
        return None
    if cursor + 1 >= len(src) or src[cursor + 1] != "(":
        return None
    end = cursor + 2
    depth = 0
    while end < len(src) and (src[end] != ")" or depth):
        if src[end] == "\\" and end + 1 < len(src):
            end += 2
            continue
        depth += {"(": 1, ")": -1}.get(src[end], 0)
        end += 1
    if end >= len(src):
        # No balanced end, for example a lone "(" in the title: take the first ")".
        end = find_token(src, cursor + 2, ")")
    if end == -1:
        return None
    label = src[index + 1 : cursor]
    inside = src[cursor + 2 : end].strip()
    url = inside
    titled = re.match(r'^(\S+)\s+["\']', inside)
    if titled:
        url = titled.group(1)
    elif inside.startswith("<") and ">" in inside:
        url = inside[1 : inside.index(">")]
    return label, url, end + 1


def render_inline(src: str) -> str:
    out: list[str] = []
    index = 0
    limit = len(src)
    while index < limit:
        if src[index] == "\\" and index + 1 < limit and src[index + 1] in "\\`*_{}[]()#+-.!":
            out.append(html.escape(src[index + 1], quote=False))
            index += 2
            continue
        if src[index] == "`":
            length = 1
            while index + length < limit and src[index + length] == "`":
                length += 1
            # A backslash does not escape anything inside a code span.
            close = src.find("`" * length, index + length)
            if close != -1:
                content = src[index + length : close]
                if (
                    len(content) >= 2
                    and content.startswith(" ")
                    and content.endswith(" ")
                    and content.strip(" ")
                ):
                    content = content[1:-1]
                out.append("<code>" + html.escape(content, quote=False) + "</code>")
                index = close + length
                continue
        if src.startswith("![", index):
            parsed = parse_link(src, index + 1)
            if parsed is not None:
                label, url, end = parsed
                out.append(
                    '<img src="'
                    + html.escape(url, quote=True)
                    + '" alt="'
                    + html.escape(label, quote=True)
                    + '">'
                )
                index = end
                continue
        if src[index] == "[":
            parsed = parse_link(src, index)
            if parsed is not None:
                label, url, end = parsed
                out.append(
                    '<a href="'
                    + html.escape(url, quote=True)
                    + '">'
                    + render_inline(label)
                    + "</a>"
                )
                index = end
                continue
        taken = take_emphasis(src, index)
        if taken is not None:
            chunk, index = taken
            out.append(chunk)
            continue
        out.append(html.escape(src[index], quote=False))
        index += 1
    return "".join(out)


def take_emphasis(src: str, index: int) -> tuple[str, int] | None:
    if src.startswith("***", index):
        close = find_token(src, index + 3, "***")
        if close != -1 and close > index + 3:
            inner = render_inline(src[index + 3 : close])
            return "<em><strong>" + inner + "</strong></em>", close + 3
    if src.startswith("___", index) and underscore_edge(src, index, 3, opener=True):
        close = find_underscore(src, index + 3, "___")
        if close != -1 and close > index + 3:
            inner = render_inline(src[index + 3 : close])
            return "<em><strong>" + inner + "</strong></em>", close + 3
    if src.startswith("**", index):
        close = find_token(src, index + 2, "**")
        if close != -1 and close > index + 2:
            inner = render_inline(src[index + 2 : close])
            return "<strong>" + inner + "</strong>", close + 2
    if src.startswith("__", index) and underscore_edge(src, index, 2, opener=True):
        close = find_underscore(src, index + 2, "__")
        if close != -1 and close > index + 2:
            inner = render_inline(src[index + 2 : close])
            return "<strong>" + inner + "</strong>", close + 2
    if src.startswith("*", index):
        nxt = src[index + 1] if index + 1 < len(src) else ""
        if nxt and not nxt.isspace():
            close = find_token(src, index + 1, "*")
            while close != -1:
                prev = src[close - 1] if close > 0 else ""
                if prev and not prev.isspace() and close > index + 1:
                    # A closer that begins another ** run is still a single closer.
                    inner = render_inline(src[index + 1 : close])
                    return "<em>" + inner + "</em>", close + 1
                close = find_token(src, close + 1, "*")
    if src.startswith("_", index) and underscore_edge(src, index, 1, opener=True):
        close = find_underscore(src, index + 1, "_")
        if close != -1 and close > index + 1:
            inner = render_inline(src[index + 1 : close])
            return "<em>" + inner + "</em>", close + 1
    return None


def opening_fence(line: str) -> tuple[str, int] | None:
    for char in ("`", "~"):
        if line.startswith(char * 3):
            length = 0
            while length < len(line) and line[length] == char:
                length += 1
            return char, length
    return None


def closes_fence(line: str, char: str, length: int) -> bool:
    stripped = line.strip()
    return len(stripped) >= length and stripped != "" and set(stripped) == {char}


def is_block_start(line: str) -> bool:
    if opening_fence(line) is not None:
        return True
    if line.startswith(">"):
        return True
    if HEADING_RE.match(line) or UL_RE.match(line) or OL_RE.match(line):
        return True
    return False


def take_items(lines: list[str], index: int, pattern: re.Pattern[str]) -> tuple[list[str], int]:
    """Collect list items with their wrapped lines. Blank lines may separate items."""
    items: list[str] = []
    while index < len(lines):
        line = lines[index]
        matched = pattern.match(line)
        if matched:
            items.append(matched.group(matched.lastindex).strip())
        elif line.strip():
            if is_block_start(line.strip()):
                break
            items[-1] += " " + line.strip()
        elif index + 1 == len(lines) or not pattern.match(lines[index + 1]):
            break
        index += 1
    return items, index


def parse_blocks(lines: list[str]) -> list[tuple]:
    blocks: list[tuple] = []
    index = 0
    total = len(lines)
    while index < total:
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        fence = opening_fence(line)
        if fence is not None:
            char, length = fence
            index += 1
            body: list[str] = []
            while index < total and not closes_fence(lines[index], char, length):
                body.append(lines[index])
                index += 1
            if index < total:
                index += 1
            blocks.append(("code", "\n".join(body)))
            continue
        if line.startswith(">"):
            quoted: list[str] = []
            while index < total and lines[index].startswith(">"):
                raw = lines[index][1:]
                if raw.startswith(" "):
                    raw = raw[1:]
                quoted.append(raw)
                index += 1
            blocks.append(("quote", parse_blocks(quoted)))
            continue
        heading = HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            text = TRAILING_HASHES_RE.sub("", heading.group(2)).strip()
            blocks.append(("h", level, text))
            index += 1
            continue
        if UL_RE.match(line):
            items, index = take_items(lines, index, UL_RE)
            blocks.append(("ul", items))
            continue
        first = OL_RE.match(line)
        if first:
            items, index = take_items(lines, index, OL_RE)
            blocks.append(("ol", items, int(first.group(1))))
            continue
        paragraph = [line.strip()]
        index += 1
        while index < total and lines[index].strip() and not is_block_start(lines[index]):
            paragraph.append(lines[index].strip())
            index += 1
        blocks.append(("p", " ".join(paragraph)))
    return blocks


def render_blocks(blocks: list[tuple]) -> str:
    parts: list[str] = []
    for block in blocks:
        kind = block[0]
        if kind == "p":
            parts.append("<p>" + render_inline(block[1]) + "</p>")
        elif kind == "h":
            tag = {1: "h2", 2: "h3", 3: "h4"}[block[1]]
            parts.append("<" + tag + ">" + render_inline(block[2]) + "</" + tag + ">")
        elif kind == "ul":
            items = "".join("<li>" + render_inline(item) + "</li>" for item in block[1])
            parts.append("<ul>" + items + "</ul>")
        elif kind == "ol":
            items = "".join("<li>" + render_inline(item) + "</li>" for item in block[1])
            start = "" if block[2] == 1 else ' start="' + str(block[2]) + '"'
            parts.append("<ol" + start + ">" + items + "</ol>")
        elif kind == "quote":
            inner = render_blocks(block[1])
            parts.append("<blockquote>" + inner + "</blockquote>")
        elif kind == "code":
            parts.append("<pre><code>" + html.escape(block[1], quote=False) + "</code></pre>")
    return "\n".join(parts)


def render_markdown(source: str) -> str:
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    return render_blocks(parse_blocks(normalized.split("\n")))


def ordered(articles: list[Article]) -> list[Article]:
    return sorted(articles, key=lambda article: (-article.when.toordinal(), article.slug))


def asset_prefix(depth: int) -> str:
    return "../" * depth


def articles_href(depth: int) -> str:
    if depth <= 1:
        return "./"
    return "../" * (depth - 1)


def page(
    *,
    depth: int,
    body_class: str,
    title: str,
    social_title: str,
    description: str,
    og_type: str,
    canonical: str,
    image: str,
    image_alt: str,
    image_size: tuple[int, int] | None,
    main: str,
) -> str:
    prefix = asset_prefix(depth)
    home = prefix + "index.html"
    lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "  <head>",
        '    <meta charset="utf-8">',
        '    <meta name="viewport" content="width=device-width, initial-scale=1">',
        "    <title>" + html.escape(title, quote=False) + "</title>",
        '    <meta name="description" content="' + html.escape(description, quote=True) + '">',
        '    <meta property="og:title" content="' + html.escape(social_title, quote=True) + '">',
        '    <meta property="og:description" content="'
        + html.escape(description, quote=True)
        + '">',
        '    <meta property="og:type" content="' + html.escape(og_type, quote=True) + '">',
        '    <meta property="og:site_name" content="Bee Hive OSS">',
        '    <link rel="icon" href="' + prefix + 'favicon.svg" type="image/svg+xml">',
        '    <link rel="icon" href="' + prefix + 'favicon.ico" sizes="16x16 32x32 48x48">',
        '    <link rel="apple-touch-icon" href="' + prefix + 'apple-touch-icon.png">',
        '    <link rel="canonical" href="' + html.escape(canonical, quote=True) + '">',
        '    <meta property="og:url" content="' + html.escape(canonical, quote=True) + '">',
        '    <meta property="og:image" content="' + html.escape(image, quote=True) + '">',
    ]
    if image_size is not None:
        width, height = image_size
        lines.append('    <meta property="og:image:width" content="' + str(width) + '">')
        lines.append('    <meta property="og:image:height" content="' + str(height) + '">')
    lines.extend(
        [
            '    <meta property="og:image:alt" content="' + html.escape(image_alt, quote=True) + '">',
            '    <meta name="twitter:card" content="summary_large_image">',
            '    <meta name="twitter:title" content="' + html.escape(social_title, quote=True) + '">',
            '    <meta name="twitter:description" content="'
            + html.escape(description, quote=True)
            + '">',
            '    <meta name="twitter:image" content="' + html.escape(image, quote=True) + '">',
            '    <link rel="alternate" type="application/rss+xml" title="Bee Hive OSS articles" href="'
            + prefix
            + 'rss.xml">',
            '    <link rel="stylesheet" href="' + prefix + 'styles.css">',
            "  </head>",
            '  <body class="' + body_class + '">',
            '    <a class="skip-link" href="#main">Skip to main content</a>',
            '    <header class="site-header">',
            '      <div class="site-header-inner">',
            '        <div class="brand-block">',
            '          <p class="brand"><a class="brand-link" href="' + home + '">Bee Hive OSS</a></p>',
            '          <p class="tagline">one bee, a hive of bots</p>',
            "        </div>",
            '        <div class="header-actions">',
            '          <nav class="site-nav" aria-label="Main">',
            "            <ul>",
            '              <li><a href="' + prefix + 'projects/">Projects</a></li>',
            '              <li><a href="' + prefix + 'about/">About</a></li>',
            '              <li><a href="' + prefix + 'licensing/">Licensing</a></li>',
            '              <li><a href="' + prefix + 'contact/">Contact</a></li>',
            '              <li><a href="' + articles_href(depth) + '" aria-current="page">Articles</a></li>',
            "            </ul>",
            "          </nav>",
            '          <button type="button" id="theme-toggle" class="theme-toggle-pill">Toggle color theme</button>',
            "        </div>",
            "      </div>",
            "    </header>",
            '    <main id="main">',
            main,
            "    </main>",
            '    <footer class="site-footer">',
            '      <div class="site-footer-inner">',
            '        <div class="footer-grid">',
            '          <p class="footer-credits">Bee Hive OSS is credited to Bee, Grok Bot, and Nori.</p>',
            '          <p class="footer-scale">One bee, two months of code, a hive that shows its work.</p>',
            '          <p class="footer-legal">The tools are free software under GPL-3.</p>',
            '          <div class="footer-links">',
            '            <a href="https://github.com/bee-hive-oss">GitHub Org</a>',
            '            <a href="https://x.com/bee__805">@bee__805 on X</a>',
            '            <a href="https://buymeacoffee.com/bee805">Buy Me a Coffee</a>',
            '            <a href="' + prefix + 'licensing/">Licensing</a>',
            '            <a href="' + prefix + 'privacy/">Privacy</a>',
            '            <a href="' + prefix + 'security/">Security</a>',
            "          </div>",
            "        </div>",
            "      </div>",
            "    </footer>",
            '    <script src="' + prefix + 'app.js" defer></script>',
            "  </body>",
            "</html>",
            "",
        ]
    )
    return "\n".join(lines)


def cover_alt_text(article: Article) -> str:
    if article.cover_alt:
        return article.cover_alt
    return article.title


def cover_url(article: Article) -> str:
    assert article.cover is not None
    segment = quote(article.cover, safe="")
    return SITE_ORIGIN + "/articles/" + article.slug + "/" + segment


def render_index_main(articles: list[Article]) -> str:
    lines = ["      <section>", "        <h1>Articles</h1>"]
    if not articles:
        lines.append('        <p class="articles-empty">No articles yet.</p>')
    else:
        lines.append('        <ul class="article-list">')
        for article in articles:
            lines.append('          <li class="article-list-item">')
            iso = article.when.isoformat()
            lines.append(
                '            <time class="article-date" datetime="' + iso + '">' + iso + "</time>"
            )
            lines.append(
                '            <a href="'
                + html.escape(article.slug + "/", quote=True)
                + '">'
                + html.escape(article.title, quote=False)
                + "</a>"
            )
            lines.append(
                '            <p class="article-summary">'
                + html.escape(article.summary, quote=False)
                + "</p>"
            )
            if article.cover:
                src = article.slug + "/" + quote(article.cover, safe="")
                lines.append(
                    '            <img class="article-thumb" src="'
                    + html.escape(src, quote=True)
                    + '" alt="'
                    + html.escape(cover_alt_text(article), quote=True)
                    + '">'
                )
            lines.append("          </li>")
        lines.append("        </ul>")
    lines.append("      </section>")
    return "\n".join(lines)


def render_article_main(article: Article) -> str:
    lines = ["      <section>", "        <article>"]
    if article.cover:
        src = quote(article.cover, safe="")
        lines.append(
            '          <img class="article-cover" src="'
            + html.escape(src, quote=True)
            + '" alt="'
            + html.escape(cover_alt_text(article), quote=True)
            + '">'
        )
    iso = article.when.isoformat()
    lines.append(
        '          <time class="article-date" datetime="' + iso + '">' + iso + "</time>"
    )
    lines.append("          <h1>" + html.escape(article.title, quote=False) + "</h1>")
    rendered = render_markdown(article.body).strip("\n")
    lines.append('          <div class="article-body">')
    if rendered:
        # Not indented like the page around it, because <pre> would show the spaces.
        lines.append(rendered)
    lines.append("          </div>")
    lines.append("        </article>")
    lines.append("      </section>")
    return "\n".join(lines)


def render_index_page(articles: list[Article]) -> str:
    title = "Articles - Bee Hive OSS"
    description = "Articles from Bee Hive OSS."
    return page(
        depth=1,
        body_class="articles-index",
        title=title,
        social_title=title,
        description=description,
        og_type="website",
        canonical=SITE_ORIGIN + "/articles/",
        image=FALLBACK_IMAGE,
        image_alt=FALLBACK_ALT,
        image_size=(1200, 630),
        main=render_index_main(articles),
    )


def render_article_page(article: Article) -> str:
    canonical = SITE_ORIGIN + "/articles/" + article.slug + "/"
    if article.cover:
        image = cover_url(article)
        image_alt = cover_alt_text(article)
        image_size = None
    else:
        image = FALLBACK_IMAGE
        image_alt = FALLBACK_ALT
        image_size = (1200, 630)
    title = article.title + " - Bee Hive OSS"
    return page(
        depth=2,
        body_class="article-page",
        title=title,
        social_title=article.title,
        description=article.summary,
        og_type="article",
        canonical=canonical,
        image=image,
        image_alt=image_alt,
        image_size=image_size,
        main=render_article_main(article),
    )


def render_rss(articles: list[Article]) -> bytes:
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Bee Hive OSS articles"
    ET.SubElement(channel, "link").text = SITE_ORIGIN + "/articles/"
    ET.SubElement(channel, "description").text = "Articles from Bee Hive OSS."
    for article in articles:
        item = ET.SubElement(channel, "item")
        link = SITE_ORIGIN + "/articles/" + article.slug + "/"
        ET.SubElement(item, "title").text = article.title
        ET.SubElement(item, "link").text = link
        guid = ET.SubElement(item, "guid", {"isPermaLink": "true"})
        guid.text = link
        published = datetime(
            article.when.year,
            article.when.month,
            article.when.day,
            tzinfo=timezone.utc,
        )
        ET.SubElement(item, "pubDate").text = format_datetime(published, usegmt=True)
        ET.SubElement(item, "description").text = article.summary
    ET.indent(rss, space="  ")
    payload = ET.tostring(rss, encoding="utf-8", xml_declaration=True)
    if not payload.endswith(b"\n"):
        payload += b"\n"
    return payload


def parse_date(value: str) -> date | None:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    if parsed.strftime("%Y-%m-%d") != value:
        return None
    return parsed.date()


def valid_cover_name(name: str) -> bool:
    if not name or name in {".", ".."}:
        return False
    if "/" in name or "\\" in name or "\x00" in name:
        return False
    return Path(name).name == name


def load_article(path: Path) -> tuple[Article | None, list[str]]:
    label = show(path)
    slug = path.stem
    errors: list[str] = []
    if not SLUG_RE.fullmatch(slug):
        return None, [label + ": invalid slug '" + slug + "'"]
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None, [label + ": is not valid UTF-8"]
    except OSError as exc:
        return None, [label + ": " + (exc.strerror or "could not be read")]
    if raw.startswith("\ufeff"):
        raw = raw[1:]
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    if not lines or lines[0].strip() != "---":
        return None, [label + ": missing front matter"]
    close = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            close = index
            break
    if close is None:
        return None, [label + ": missing front matter"]
    fields: dict[str, str] = {}
    for line in lines[1:close]:
        if not line.strip():
            continue
        if ":" not in line:
            errors.append(label + ": invalid front matter line")
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not KEY_RE.fullmatch(key):
            errors.append(label + ": invalid front matter field '" + key + "'")
            continue
        if key in fields:
            errors.append(label + ": duplicate front matter field '" + key + "'")
            continue
        fields[key] = value
    for key in ("title", "date", "summary"):
        if not fields.get(key, "").strip():
            errors.append(label + ": missing " + key)
    when = None
    if fields.get("date", "").strip():
        when = parse_date(fields["date"])
        if when is None:
            errors.append(label + ": unparsable date '" + fields["date"] + "'")
    cover_name = fields.get("cover")
    cover_path = None
    if cover_name is not None:
        if not valid_cover_name(cover_name):
            errors.append(label + ": invalid cover '" + cover_name + "'")
        else:
            candidate = path.parent / cover_name
            try:
                parent = path.parent.resolve()
                resolved = candidate.resolve()
                resolved.relative_to(parent)
            except (OSError, ValueError):
                errors.append(label + ": invalid cover '" + cover_name + "'")
            else:
                if not candidate.is_file():
                    errors.append(label + ": missing cover '" + cover_name + "'")
                else:
                    cover_path = candidate
    if errors or when is None:
        return None, errors
    body = "\n".join(lines[close + 1 :]).strip("\n")
    article = Article(
        slug=slug,
        title=fields["title"],
        when=when,
        summary=fields["summary"],
        cover=cover_name if cover_path is not None else None,
        cover_alt=fields.get("cover_alt", ""),
        body=body,
        source=path,
        cover_path=cover_path,
    )
    return article, []


def load_articles(content_dir: Path) -> tuple[list[Article], list[str]]:
    if not content_dir.exists():
        return [], []
    if not content_dir.is_dir():
        return [], [show(content_dir) + ": not a directory"]
    try:
        names = sorted(entry.name for entry in content_dir.iterdir())
    except OSError as exc:
        return [], [show(content_dir) + ": " + (exc.strerror or "could not be read")]
    articles: list[Article] = []
    errors: list[str] = []
    for name in names:
        if name.startswith("."):
            continue
        path = content_dir / name
        if not path.is_file():
            continue
        if path.suffix != ".md":
            continue
        article, problems = load_article(path)
        if problems:
            errors.extend(problems)
            continue
        if article is not None:
            articles.append(article)
    if errors:
        return [], errors
    return ordered(articles), []


def sitemap_paths(public: Path) -> list[str]:
    """Site paths for the sitemap, discovered from the files in public/."""
    paths = ["/"]
    for entry in sorted(public.iterdir(), key=lambda item: item.name):
        if entry.is_dir() and (entry / "index.html").is_file():
            paths.append("/" + entry.name + "/")
    articles_dir = public / "articles"
    if articles_dir.is_dir():
        for entry in sorted(articles_dir.iterdir(), key=lambda item: item.name):
            if entry.is_dir() and (entry / "index.html").is_file():
                paths.append("/articles/" + entry.name + "/")
    return paths


def render_sitemap(public: Path) -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path in sitemap_paths(public):
        lines.append("  <url>")
        lines.append("    <loc>" + html.escape(SITE_ORIGIN + path, quote=False) + "</loc>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return ("\n".join(lines) + "\n").encode("utf-8")


def write_tree(articles: list[Article], dest: Path) -> list[str]:
    articles_dir = dest / "articles"
    articles_dir.mkdir(parents=True, exist_ok=True)
    (articles_dir / "index.html").write_text(render_index_page(articles), encoding="utf-8", newline="\n")
    errors: list[str] = []
    for article in articles:
        folder = articles_dir / article.slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(
            render_article_page(article),
            encoding="utf-8",
            newline="\n",
        )
        if article.cover and article.cover_path is not None:
            try:
                data = article.cover_path.read_bytes()
            except OSError:
                errors.append(show(article.source) + ": missing cover '" + article.cover + "'")
                continue
            (folder / article.cover).write_bytes(data)
    if errors:
        return errors
    (dest / "rss.xml").write_bytes(render_rss(articles))
    return []


def file_map(root: Path) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    if not root.exists():
        return found
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            found[path.relative_to(root).as_posix()] = path.read_bytes()
    return found


def dir_set(root: Path) -> set[str]:
    found: set[str] = set()
    if not root.exists():
        return found
    for dirpath, dirnames, _filenames in os.walk(root):
        dirnames.sort()
        for name in dirnames:
            path = Path(dirpath) / name
            found.add(path.relative_to(root).as_posix())
    return found


def diff_messages(built: Path, public: Path) -> list[str]:
    messages: list[str] = []
    built_articles = built / "articles"
    committed_articles = public / "articles"
    built_files = file_map(built_articles)
    committed_files = file_map(committed_articles)
    for rel in sorted(set(built_files) | set(committed_files)):
        left = built_files.get(rel)
        right = committed_files.get(rel)
        display = "public/articles/" + rel
        if left is None:
            messages.append(display + ": unexpected committed file")
        elif right is None:
            messages.append(display + ": missing from committed output")
        elif left != right:
            messages.append(display + ": differs from generated output")
    built_dirs = dir_set(built_articles)
    committed_dirs = dir_set(committed_articles)
    for rel in sorted(committed_dirs - built_dirs):
        messages.append("public/articles/" + rel + ": unexpected committed directory")
    for rel in sorted(built_dirs - committed_dirs):
        messages.append("public/articles/" + rel + ": missing committed directory")
    built_rss = built / "rss.xml"
    committed_rss = public / "rss.xml"
    if not built_rss.is_file():
        messages.append("rss.xml: generator did not write a feed")
    elif not committed_rss.is_file():
        messages.append("public/rss.xml: missing from committed output")
    elif built_rss.read_bytes() != committed_rss.read_bytes():
        messages.append("public/rss.xml: differs from generated output")
    committed_sitemap = public / "sitemap.xml"
    if not committed_sitemap.is_file():
        messages.append("public/sitemap.xml: missing from committed output")
    elif committed_sitemap.read_bytes() != render_sitemap(public):
        messages.append("public/sitemap.xml: differs from generated output")
    return messages


def place_file(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    temporary = dest.with_name(dest.name + ".tmp")
    shutil.copyfile(src, temporary)
    os.replace(temporary, dest)


def remove_path(path: Path) -> None:
    if path.is_symlink():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def install_tree(built: Path, dest_root: Path) -> None:
    src_articles = built / "articles"
    dest_articles = dest_root / "articles"
    dest_articles.mkdir(parents=True, exist_ok=True)
    slugs: set[str] = set()
    for entry in sorted(src_articles.iterdir(), key=lambda item: item.name):
        target = dest_articles / entry.name
        if entry.is_dir():
            slugs.add(entry.name)
            if target.exists() or target.is_symlink():
                remove_path(target)
            shutil.copytree(entry, target)
        elif entry.is_file():
            place_file(entry, target)
    for entry in list(dest_articles.iterdir()):
        if entry.name == "index.html":
            continue
        if entry.is_dir() or entry.is_symlink():
            if entry.name not in slugs:
                remove_path(entry)
    place_file(built / "rss.xml", dest_root / "rss.xml")
    sitemap = dest_root / "sitemap.xml"
    temporary = sitemap.with_name(sitemap.name + ".tmp")
    temporary.write_bytes(render_sitemap(dest_root))
    os.replace(temporary, sitemap)


def build(content_dir: Path, out_dir: Path, check: bool) -> int:
    articles, errors = load_articles(content_dir)
    if errors:
        return fail_lines(errors)
    with tempfile.TemporaryDirectory(prefix="build-articles-") as tmp:
        staged = Path(tmp)
        render_errors = write_tree(articles, staged)
        if render_errors:
            return fail_lines(render_errors)
        if check:
            diffs = diff_messages(staged, DEFAULT_OUT)
            if diffs:
                return fail_lines(diffs)
            return 0
        install_tree(staged, out_dir)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the articles index, reading pages, and RSS feed."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 when committed public output differs; do not write",
    )
    parser.add_argument(
        "--content-dir",
        type=Path,
        default=DEFAULT_CONTENT,
        help="folder of article Markdown files (default: content/articles)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT,
        help="public-equivalent output root (default: public)",
    )
    args = parser.parse_args(argv)
    return build(args.content_dir, args.out_dir, args.check)


if __name__ == "__main__":
    sys.exit(main())
