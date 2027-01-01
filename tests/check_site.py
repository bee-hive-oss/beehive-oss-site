#!/usr/bin/env python3
"""Validate the Bee Hive OSS static site.

Run from the repository root via ./check.sh, or directly:
    python3 tests/check_site.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from datetime import date, datetime
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote, urlparse


ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "public"
SITE_TEXT_SUFFIXES = {
    ".css",
    ".htm",
    ".html",
    ".js",
    ".json",
    ".md",
    ".svg",
    ".txt",
    ".sh",
    ".yml",
    ".yaml",
    ".xml",
    ".csv",
}
SKIP_DIR_NAMES = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    ".idea",
    ".vscode",
}
# Official GPL-3 text is kept verbatim and is not subject to house style.
STYLE_EXEMPT = {"LICENSE"}

ALLOWED_STATUSES = {"complete", "in-progress", "planned"}
PROJECT_REQUIRED = ("id", "name", "description", "status")
PROJECT_OPTIONAL = {"notes", "url", "upstream", "category", "license"}
PROJECT_CATEGORIES = {"gnu-port", "other"}
REQUIRED_PROJECT_IDS = {
    "ed-rs",
    "patch-rs",
    "sed-rs",
    "grep-rs",
    "gawk-rs",
    "m4-rs",
    "bc-rs",
    "gzip-rs",
    "cpio-rs",
    "tar-rs",
    "make-rs",
}

TYPOGRAPHIC_DASHES = {
    "\u2011": "non-breaking hyphen",
    "\u2012": "figure dash",
    "\u2013": "en dash",
    "\u2014": "em dash",
    "\u2015": "horizontal bar",
    "\u2212": "minus sign",
}

VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}

SECRET_PATTERNS = (
    ("PEM private key", re.compile(r"BEGIN [A-Z ]*PRIVATE KEY")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}")),
    ("GitHub pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "Assignment of a token secret",
        re.compile(r"\bAWS_SECRET_ACCESS_KEY\s*="),
    ),
)

# Terms that must not appear in this public repository, stored as code
# points so the source itself does not include the words.
def _term(*codes: int) -> str:
    return bytes(codes).decode("ascii")


FORBIDDEN_TERMS = (
    _term(0x68, 0x6F, 0x6E, 0x65, 0x79, 0x70, 0x6F, 0x74),
    _term(0x6C, 0x65, 0x76, 0x6F),
    _term(0x6F, 0x6E, 0x64, 0x61, 0x6C, 0x6F),
)
FORBIDDEN_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9])("
    + "|".join(re.escape(t) for t in FORBIDDEN_TERMS)
    + r")(?![A-Za-z0-9])"
)

CSS_URL_RE = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.I | re.S)
CSS_IMPORT_RE = re.compile(r"@import\s+(?:url\()?['\"]?([^'\"\s\);]+)", re.I)
HTML_DOCTYPE_RE = re.compile(r"^\s*<!DOCTYPE\s+html\s*>", re.I)


class CheckFailure(Exception):
    pass


class Findings:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def fail(self, message: str) -> None:
        self.errors.append(message)

    def extend(self, messages: Iterable[str]) -> None:
        self.errors.extend(messages)


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def iter_repo_files() -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIR_NAMES]
        for name in filenames:
            # A linked worktree keeps its gitdir in a .git file, not a directory.
            if name == ".git":
                continue
            files.append(Path(dirpath) / name)
    return sorted(files, key=lambda p: rel(p))


def is_text_file(path: Path) -> bool:
    if path.suffix.lower() in SITE_TEXT_SUFFIXES:
        return True
    if path.name in {".gitignore", ".nojekyll", "LICENSE", "check.sh"}:
        return True
    try:
        data = path.read_bytes()
    except OSError:
        return False
    if not data:
        return True
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def check_typographic_dashes(path: Path, text: str, findings: Findings) -> None:
    if path.name in STYLE_EXEMPT:
        return
    for lineno, line in enumerate(text.splitlines(), 1):
        for ch, label in TYPOGRAPHIC_DASHES.items():
            if ch in line:
                findings.fail(
                    f"{rel(path)}:{lineno}: typographic dash ({label}) is not allowed"
                )


def check_forbidden_terms(path: Path, text: str, findings: Findings) -> None:
    if path.name in STYLE_EXEMPT:
        return
    for lineno, line in enumerate(text.splitlines(), 1):
        for match in FORBIDDEN_RE.finditer(line):
            findings.fail(
                f"{rel(path)}:{lineno}: forbidden private or internal term"
            )


def check_secrets(path: Path, text: str, findings: Findings) -> None:
    for lineno, line in enumerate(text.splitlines(), 1):
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.fail(f"{rel(path)}:{lineno}: possible secret ({label})")


class SiteHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.errors: list[str] = []
        self.stack: list[str] = []
        self.tags: list[str] = []
        self.title_parts: list[str] = []
        self.in_title = False
        self.html_lang: str | None = None
        self.has_charset = False
        self.stylesheet_hrefs: list[str] = []
        self.script_srcs: list[str] = []
        self.local_refs: list[tuple[str, str]] = []
        self.external_assets: list[tuple[str, str]] = []
        self.seen_attrs: list[tuple[str, str, str]] = []

    def error_here(self, message: str) -> None:
        line, col = self.getpos()
        self.errors.append(f"index.html:{line}:{col + 1}: {message}")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, self.get_starttag_text() or "")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, self.get_starttag_text() or "", self_closing=True)

    def _start(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
        raw: str,
        self_closing: bool = False,
    ) -> None:
        tag = tag.lower()
        self.tags.append(tag)
        attrmap = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html":
            self.html_lang = attrmap.get("lang", "")
        if tag == "meta":
            if attrmap.get("charset", "").strip():
                self.has_charset = True
            http_equiv = attrmap.get("http-equiv", "").lower()
            content = attrmap.get("content", "")
            if http_equiv == "content-type" and "charset=" in content.lower():
                self.has_charset = True
        if tag == "title":
            self.in_title = True
        if tag == "link" and "stylesheet" in attrmap.get("rel", "").lower().split():
            href = attrmap.get("href", "")
            self.stylesheet_hrefs.append(href)
            self._note_asset("stylesheet", href)
        if tag == "script":
            src = attrmap.get("src", "")
            if src:
                self.script_srcs.append(src)
                self._note_asset("script", src)
        if tag == "style":
            # Inline style is allowed; remote @import is caught later.
            pass
        for key in ("href", "src", "poster", "data", "action"):
            if key in attrmap:
                self.seen_attrs.append((tag, key, attrmap[key]))
                self._note_local(key, attrmap[key], tag)
        if "srcset" in attrmap:
            for part in attrmap["srcset"].split(","):
                cand = part.strip().split(" ", 1)[0].strip()
                if cand:
                    self._note_local("srcset", cand, tag)
        if tag not in VOID_TAGS and not self_closing and not raw.strip().endswith("/>"):
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        if tag in VOID_TAGS:
            return
        if tag in self.stack:
            while self.stack:
                opened = self.stack.pop()
                if opened == tag:
                    break
                self.error_here(f"missing closing tag for <{opened}>")
        else:
            self.error_here(f"unexpected closing tag </{tag}>")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)

    def close(self) -> None:
        super().close()
        for opened in self.stack:
            self.errors.append(f"index.html: missing closing tag for <{opened}>")

    def _note_asset(self, kind: str, url: str) -> None:
        if is_external_url(url):
            self.external_assets.append((kind, url))

    def _note_local(self, attr: str, url: str, tag: str) -> None:
        if not url or url.startswith("#") or is_special_url(url):
            return
        if is_external_url(url):
            if tag in {"script"} or (
                tag == "link" and attr == "href"
            ):
                # stylesheets already recorded; skip non-stylesheet links
                pass
            return
        self.local_refs.append((attr, url))


def is_special_url(url: str) -> bool:
    lowered = url.strip().lower()
    return lowered.startswith(
        ("mailto:", "tel:", "data:", "javascript:", "about:", "blob:")
    )


def is_external_url(url: str) -> bool:
    stripped = url.strip()
    if stripped.startswith("//"):
        return True
    parsed = urlparse(stripped)
    return bool(parsed.scheme in {"http", "https"} and parsed.netloc)


def resolve_local(url: str, from_dir: Path) -> Path | None:
    raw = url.strip()
    if not raw or raw.startswith("#") or is_special_url(raw) or is_external_url(raw):
        return None
    parsed = urlparse(raw)
    path = unquote(parsed.path)
    if not path:
        return None
    candidate = (from_dir / path).resolve() if not path.startswith("/") else (ROOT / path.lstrip("/")).resolve()
    try:
        candidate.relative_to(ROOT.resolve())
    except ValueError:
        raise CheckFailure(f"path escapes the repository: {url}")
    return candidate


def check_html(findings: Findings) -> SiteHTMLParser:
    path = SITE / "index.html"
    if not path.is_file():
        findings.fail("missing index.html")
        return SiteHTMLParser()
    text = read_text(path)
    if not HTML_DOCTYPE_RE.search(text):
        findings.fail("index.html: missing <!DOCTYPE html>")
    parser = SiteHTMLParser()
    try:
        parser.feed(text)
        parser.close()
    except Exception as exc:  # pragma: no cover - parser itself is defensive
        findings.fail(f"index.html: HTML parse error: {exc}")
        return parser
    for err in parser.errors:
        findings.fail(err)
    if "header" not in parser.tags:
        findings.fail("index.html: missing <header> landmark")
    if "main" not in parser.tags:
        findings.fail("index.html: missing <main> landmark")
    if "footer" not in parser.tags:
        findings.fail("index.html: missing <footer> landmark")
    if "h1" not in parser.tags:
        findings.fail("index.html: missing <h1>")
    title = "".join(parser.title_parts).strip()
    if not title:
        findings.fail("index.html: missing or empty <title>")
    if not parser.html_lang:
        findings.fail("index.html: <html> is missing a lang attribute")
    if not parser.has_charset:
        findings.fail("index.html: missing charset declaration")
    if "styles.css" not in parser.stylesheet_hrefs:
        findings.fail("index.html: must link the local stylesheet styles.css")
    if "app.js" not in parser.script_srcs:
        findings.fail("index.html: must load the local script app.js")
    for kind, url in parser.external_assets:
        findings.fail(
            f"index.html: {kind} must not load from an external host: {url}"
        )
    for _attr, url in parser.local_refs:
        check_local_asset(url, path.parent, findings, "index.html")
    return parser


def check_local_asset(url: str, from_dir: Path, findings: Findings, source: str) -> None:
    try:
        target = resolve_local(url, from_dir)
    except CheckFailure as exc:
        findings.fail(f"{source}: {exc}")
        return
    if target is None:
        return
    if not target.exists():
        findings.fail(f"{source}: broken local path {url} (expected {rel(target)})")


def strip_css_comments_and_strings(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end == -1:
                raise CheckFailure("styles.css: unclosed CSS comment")
            out.append(" ")
            i = end + 2
            continue
        ch = text[i]
        if ch in {'"', "'"}:
            end = i + 1
            while end < n:
                if text[end] == "\\" and end + 1 < n:
                    end += 2
                    continue
                if text[end] == ch:
                    end += 1
                    break
                end += 1
            else:
                raise CheckFailure("styles.css: unclosed CSS string")
            out.append(" ")
            i = end
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def check_css(findings: Findings) -> None:
    path = SITE / "styles.css"
    if not path.is_file():
        findings.fail("missing styles.css")
        return
    text = read_text(path)
    try:
        stripped = strip_css_comments_and_strings(text)
    except CheckFailure as exc:
        findings.fail(str(exc))
        return
    balance = 0
    for ch in stripped:
        if ch == "{":
            balance += 1
        elif ch == "}":
            balance -= 1
            if balance < 0:
                findings.fail("styles.css: unmatched closing brace")
                return
    if balance != 0:
        findings.fail("styles.css: unmatched CSS braces")
    if re.search(r"@import\s+(?:url\()?\s*['\"]?\s*https?:", text, re.I):
        findings.fail("styles.css: @import must not load a remote stylesheet")
    if re.search(r"@import\s+(?:url\()?\s*['\"]?\s*//", text, re.I):
        findings.fail("styles.css: @import must not load a remote stylesheet")
    for match in CSS_URL_RE.finditer(text):
        url = match.group(2).strip()
        if is_external_url(url) or url.startswith("//"):
            findings.fail(f"styles.css: url() must not load a remote asset: {url}")
        else:
            check_local_asset(url, path.parent, findings, "styles.css")


def check_js(findings: Findings) -> None:
    path = SITE / "app.js"
    if not path.is_file():
        findings.fail("missing app.js")
        return
    text = read_text(path)
    node = shutil.which("node")
    if node:
        result = subprocess.run(
            [node, "--check", str(path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            err = (result.stderr or result.stdout or "node --check failed").strip()
            findings.fail(f"app.js: JavaScript syntax error:\n{err}")
        return
    try:
        balance_js(text)
    except CheckFailure as exc:
        findings.fail(str(exc))


def balance_js(text: str) -> None:
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end == -1 else end + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end == -1:
                raise CheckFailure("app.js: unclosed JavaScript comment")
            i = end + 2
            continue
        if ch in {'"', "'", "`"}:
            end = i + 1
            while end < n:
                if text[end] == "\\" and end + 1 < n:
                    end += 2
                    continue
                if ch == "`" and text[end] == "$" and end + 1 < n and text[end + 1] == "{":
                    # Resume scanning inside the interpolation.
                    end += 2
                    break
                if text[end] == ch:
                    end += 1
                    break
                end += 1
            else:
                raise CheckFailure("app.js: unclosed JavaScript string")
            i = end
            continue
        if ch in pairs:
            stack.append(pairs[ch])
        elif ch in ")]}":
            if not stack or stack[-1] != ch:
                raise CheckFailure("app.js: unmatched JavaScript bracket")
            stack.pop()
        i += 1
    if stack:
        raise CheckFailure("app.js: unmatched JavaScript bracket")


def check_projects_json(findings: Findings) -> None:
    path = SITE / "data" / "projects.json"
    if not path.is_file():
        findings.fail("missing data/projects.json")
        return
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        findings.fail(f"data/projects.json: invalid JSON: {exc}")
        return
    if not isinstance(data, dict) or "projects" not in data:
        findings.fail("data/projects.json: top-level object must have a projects array")
        return
    extra_top = set(data) - {"projects"}
    if extra_top:
        findings.fail(
            "data/projects.json: unexpected top-level keys: "
            + ", ".join(sorted(extra_top))
        )
    projects = data.get("projects")
    if not isinstance(projects, list) or not projects:
        findings.fail("data/projects.json: projects must be a non-empty array")
        return
    seen_ids: set[str] = set()
    for index, item in enumerate(projects):
        prefix = f"data/projects.json: projects[{index}]"
        if not isinstance(item, dict):
            findings.fail(f"{prefix} must be an object")
            continue
        keys = set(item)
        missing = [k for k in PROJECT_REQUIRED if k not in keys]
        if missing:
            findings.fail(f"{prefix} missing required keys: {', '.join(missing)}")
        unknown = keys - set(PROJECT_REQUIRED) - PROJECT_OPTIONAL
        if unknown:
            findings.fail(f"{prefix} unexpected keys: {', '.join(sorted(unknown))}")
        for key in PROJECT_REQUIRED:
            if key in item and not isinstance(item[key], str):
                findings.fail(f"{prefix}.{key} must be a string")
            elif key in item and not item[key].strip():
                findings.fail(f"{prefix}.{key} must be non-empty")
        category = "gnu-port"
        if "category" in item:
            raw_category = item["category"]
            if not isinstance(raw_category, str):
                findings.fail(f"{prefix}.category must be a string")
            elif not raw_category.strip():
                findings.fail(f"{prefix}.category must be non-empty")
            elif raw_category not in PROJECT_CATEGORIES:
                findings.fail(
                    f"{prefix}.category must be one of "
                    + ", ".join(sorted(PROJECT_CATEGORIES))
                )
            else:
                category = raw_category
        if "upstream" in item:
            if not isinstance(item["upstream"], str):
                findings.fail(f"{prefix}.upstream must be a string")
            elif not item["upstream"].strip():
                findings.fail(f"{prefix}.upstream must be non-empty")
        elif category == "gnu-port":
            findings.fail(f"{prefix} missing required keys: upstream")
        ident = item.get("id")
        if isinstance(ident, str):
            if ident in seen_ids:
                findings.fail(f"{prefix}.id is duplicated: {ident}")
            seen_ids.add(ident)
        status = item.get("status")
        if isinstance(status, str) and status not in ALLOWED_STATUSES:
            findings.fail(
                f"{prefix}.status must be one of {', '.join(sorted(ALLOWED_STATUSES))}"
            )
        if "notes" in item and item["notes"] is not None and not isinstance(item["notes"], str):
            findings.fail(f"{prefix}.notes must be a string when present")
        if "license" in item:
            if not isinstance(item["license"], str):
                findings.fail(f"{prefix}.license must be a string when present")
            elif not item["license"].strip():
                findings.fail(f"{prefix}.license must be non-empty when present")
        if "url" in item and item["url"] is not None:
            if not isinstance(item["url"], str):
                findings.fail(f"{prefix}.url must be a string or null")
            elif not item["url"].startswith("https://"):
                findings.fail(f"{prefix}.url must be an https URL or null")
    missing_ids = REQUIRED_PROJECT_IDS - seen_ids
    if missing_ids:
        findings.fail(
            "data/projects.json: missing required project ids: "
            + ", ".join(sorted(missing_ids))
        )



FORGEJO_CONTRIBUTIONS_SCHEMA = "beehive-oss-site.forgejo-contributions.v1"
FORGEJO_CONTRIBUTIONS_FORBIDDEN_KEYS = {
    "username",
    "user",
    "login",
    "repo",
    "repository",
    "email",
    "token",
    "url",
    "host",
    "hostname",
}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
UPDATED_AT_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$"
)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_ymd(value: object) -> date | None:
    if not isinstance(value, str) or DATE_RE.fullmatch(value) is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _walk_strings(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)


def _forbidden_keys_in(obj: dict) -> list[str]:
    return sorted(
        k for k in obj if isinstance(k, str) and k in FORGEJO_CONTRIBUTIONS_FORBIDDEN_KEYS
    )


def check_forgejo_contributions_json(findings: Findings) -> None:
    path = SITE / "data" / "forgejo-contributions.json"
    label = "data/forgejo-contributions.json"
    if not path.is_file():
        findings.fail(f"missing {label}")
        return
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        findings.fail(f"{label}: is not valid UTF-8")
        return
    except OSError as exc:
        findings.fail(f"{label}: could not be read: {exc}")
        return
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        findings.fail(f"{label}: invalid JSON: {exc}")
        return
    if not isinstance(data, dict):
        findings.fail(f"{label}: top-level value must be a JSON object")
        return

    bad_keys = _forbidden_keys_in(data)
    if bad_keys:
        findings.fail(f"{label}: forbidden keys: " + ", ".join(bad_keys))

    if data.get("schema") != FORGEJO_CONTRIBUTIONS_SCHEMA:
        findings.fail(f"{label}: schema must be {FORGEJO_CONTRIBUTIONS_SCHEMA}")

    for key in ("source", "window"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            findings.fail(f"{label}: {key} must be a non-empty string")

    days = data.get("days")
    if not isinstance(days, list):
        findings.fail(f"{label}: days must be a list")
        days = None

    day_sum = 0
    previous: date | None = None
    if days is not None:
        for index, item in enumerate(days):
            prefix = f"{label}: days[{index}]"
            if not isinstance(item, dict):
                findings.fail(f"{prefix} must be an object")
                continue
            bad_day_keys = _forbidden_keys_in(item)
            if bad_day_keys:
                findings.fail(f"{prefix} forbidden keys: " + ", ".join(bad_day_keys))
            parsed = _parse_ymd(item.get("date"))
            if parsed is None:
                findings.fail(f"{prefix}.date must be a valid YYYY-MM-DD date string")
            else:
                if previous is not None and parsed <= previous:
                    findings.fail(
                        f"{prefix}.date must be strictly after the previous day"
                    )
                previous = parsed
            contributions = item.get("contributions")
            if not _is_int(contributions) or contributions <= 0:
                findings.fail(f"{prefix}.contributions must be a positive integer")
            else:
                day_sum += contributions

    total = data.get("total_contributions")
    if not _is_int(total) or total < 0:
        findings.fail(f"{label}: total_contributions must be a non-negative integer")
    elif days is not None and total != day_sum:
        findings.fail(
            f"{label}: total_contributions must equal the sum of day contributions"
        )

    active = data.get("active_days")
    if not _is_int(active) or active < 0:
        findings.fail(f"{label}: active_days must be a non-negative integer")
    elif days is not None and active != len(days):
        findings.fail(f"{label}: active_days must equal the number of day entries")

    start = _parse_ymd(data.get("range_start"))
    end = _parse_ymd(data.get("range_end"))
    if start is None:
        findings.fail(f"{label}: range_start must be a valid YYYY-MM-DD date string")
    if end is None:
        findings.fail(f"{label}: range_end must be a valid YYYY-MM-DD date string")
    if start is not None and end is not None and start > end:
        findings.fail(f"{label}: range_start must be on or before range_end")

    updated = data.get("updated_at")
    stamp_ok = (
        isinstance(updated, str)
        and bool(updated.strip())
        and updated.endswith("Z")
        and UPDATED_AT_RE.fullmatch(updated) is not None
    )
    if stamp_ok:
        try:
            datetime.fromisoformat(updated[:-1] + "+00:00")
        except ValueError:
            stamp_ok = False
    if not stamp_ok:
        findings.fail(
            f"{label}: updated_at must be a non-empty ISO-8601 UTC timestamp ending in Z"
        )

    for value in _walk_strings(data):
        if "@" in value or "http://" in value or "https://" in value:
            findings.fail(
                f"{label}: string values must not contain @, http://, or https://"
            )
            break


def check_required_files(findings: Findings) -> None:
    required = [
        "LICENSE",
        "README.md",
        "AGENTS.md",
        ".gitignore",
        "public/.nojekyll",
        "public/index.html",
        "public/styles.css",
        "public/app.js",
        "public/data/projects.json",
        "public/data/forgejo-contributions.json",
        "check.sh",
        "tests/check_site.py",
    ]
    for name in required:
        if not (ROOT / name).is_file():
            findings.fail(f"missing required file: {name}")


ARTICLE_SITE_ORIGIN = "https://beehiveoss.org"
ARTICLE_FALLBACK_IMAGE = ARTICLE_SITE_ORIGIN + "/og-image.png"


class ArticleHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: set[str] = set()
        self.html_lang = ""
        self.has_charset = False
        self.in_head = False
        self.svg_depth = 0
        self.in_title = False
        self.title_parts: list[str] = []
        self.titles: list[str] = []
        self.meta: dict[str, list[str]] = {}
        self.links: list[dict[str, str]] = []
        self.stylesheets: list[str] = []
        self.scripts: list[str] = []
        self.refs: list[tuple[str, str]] = []
        self.anchors: list[str] = []
        self.nav_stack: list[bool] = []
        self.nav_links: list[str] = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        self.tags.add(tag)
        if tag == "svg":
            self.svg_depth += 1
        if tag == "html" and a.get("lang", "").strip():
            self.html_lang = a["lang"].strip()
        if tag == "head":
            self.in_head = True
        if tag == "body":
            self.in_head = False
        if tag == "meta":
            content = a.get("content", "")
            if a.get("charset", "").strip():
                self.has_charset = True
            if a.get("http-equiv", "").lower() == "content-type" and "charset=" in content.lower():
                self.has_charset = True
            if self.in_head:
                keys = {a.get("property", "").strip().lower(), a.get("name", "").strip().lower()}
                for key in keys - {""}:
                    self.meta.setdefault(key, []).append(content.strip())
        if tag == "title" and not self.svg_depth:
            self.in_title = True
            self.title_parts = []
        if tag == "link":
            self.links.append(a)
            if "stylesheet" in a.get("rel", "").lower().split():
                self.stylesheets.append(a.get("href", ""))
        if tag == "script" and "src" in a:
            self.scripts.append(a["src"])
        if tag == "nav":
            self.nav_stack.append("site-nav" in a.get("class", "").split())
        if tag == "a" and "href" in a:
            self.anchors.append(a["href"])
            if any(self.nav_stack):
                self.nav_links.append(a["href"])
        for key in ("href", "src"):
            if a.get(key):
                self.refs.append((key, a[key]))
        if "srcset" in a:
            for url in parse_article_srcset(a["srcset"]):
                self.refs.append(("srcset", url))

    def handle_endtag(self, tag: str) -> None:
        if tag == "head":
            self.in_head = False
        if tag == "svg" and self.svg_depth:
            self.svg_depth -= 1
        if tag == "title" and self.in_title and not self.svg_depth:
            self.in_title = False
            self.titles.append("".join(self.title_parts).strip())
        if tag == "nav" and self.nav_stack:
            self.nav_stack.pop()

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)


def parse_article_srcset(value: str) -> list[str]:
    urls: list[str] = []
    pos = 0
    while pos < len(value):
        while pos < len(value) and (value[pos].isspace() or value[pos] == ","):
            pos += 1
        start = pos
        while pos < len(value) and not value[pos].isspace():
            pos += 1
        url = value[start:pos]
        if url.endswith(","):
            url = url.rstrip(",")
        else:
            end = value.find(",", pos)
            pos = len(value) if end == -1 else end + 1
        if url:
            urls.append(url)
    return urls


def parse_article_html(path: Path, findings: Findings, source: str) -> tuple[str, ArticleHTMLParser] | None:
    parser = ArticleHTMLParser()
    try:
        text = read_text(path)
        parser.feed(text)
        parser.close()
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        findings.fail(f"{source}: cannot parse HTML: {exc}")
        return None
    return text, parser


def is_absolute_https(url: str) -> bool:
    if not url.startswith("https://") or any(ch.isspace() for ch in url):
        return False
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and bool(parsed.hostname)
    except ValueError:
        return False


def article_has_scheme(url: str) -> bool:
    raw = url.strip()
    return raw.startswith("//") or bool(re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw))


def resolve_article_url(url: str, page: Path) -> Path | None:
    """Resolve a URL relative to the page and require an existing public target."""
    raw = url.strip()
    if not raw or raw.startswith("#"):
        return None
    if raw.startswith("//"):
        return None
    try:
        parsed = urlparse(raw)
    except ValueError as exc:
        raise CheckFailure(f"invalid URL {url}: {exc}") from exc
    if parsed.scheme:
        return None
    path = unquote(parsed.path)
    if path.startswith("/"):
        # Match the home page resolver, which maps root-relative URLs to the
        # repository root. Reject every such URL because the published site
        # uses relative links only.
        raise CheckFailure(f"root-relative local path is not allowed: {url}")
    target = resolve_local(raw, page.parent)
    if target is None:
        return None
    try:
        public_path = target.relative_to(SITE.resolve())
    except ValueError as exc:
        raise CheckFailure(f"local path is outside public/: {url}") from exc
    if not target.exists():
        raise CheckFailure(f"broken local path {url} (expected public/{public_path.as_posix()})")
    return target


def article_page_target(url: str, page: Path) -> Path | None:
    try:
        target = resolve_article_url(url, page)
    except CheckFailure:
        return None
    if target is not None and target.is_dir():
        return (target / "index.html").resolve()
    return target


def article_links_to(links: Iterable[str], page: Path, expected: Path) -> bool:
    expected = expected.resolve()
    return any(article_page_target(url, page) == expected for url in links)


def check_article_rss_link(page: Path, parser: ArticleHTMLParser, findings: Findings, source: str) -> None:
    expected = (SITE / "rss.xml").resolve()
    for link in parser.links:
        if "alternate" not in link.get("rel", "").lower().split():
            continue
        if link.get("type", "").strip().lower() != "application/rss+xml":
            continue
        href = link.get("href", "").strip()
        if href.startswith(ARTICLE_SITE_ORIGIN + "/"):
            parsed = urlparse(href)
            if (SITE / unquote(parsed.path).lstrip("/")).resolve() == expected:
                return
        elif article_page_target(href, page) == expected:
            return
    findings.fail(
        f"{source}: missing RSS alternate link resolving to public/rss.xml"
    )


def article_site_path(url: str) -> Path | None:
    parsed = urlparse(url)
    return (SITE / unquote(parsed.path).lstrip("/")).resolve()


def check_article_metadata(parser: ArticleHTMLParser, findings: Findings, source: str) -> None:
    for key in ("og:title", "og:description", "og:type", "og:url", "og:image", "twitter:card", "twitter:image"):
        values = parser.meta.get(key, [])
        if not values or any(not value for value in values):
            findings.fail(f"{source}: head is missing non-empty {key}")
    for key in ("og:url", "og:image", "twitter:image"):
        for value in parser.meta.get(key, []):
            if not is_absolute_https(value):
                findings.fail(f"{source}: {key} must be an absolute https:// URL: {value}")
    for value in parser.meta.get("og:image", []):
        if not is_absolute_https(value):
            continue
        parsed = urlparse(value)
        if parsed.netloc.lower() != urlparse(ARTICLE_SITE_ORIGIN).netloc:
            continue
        target = article_site_path(value)
        try:
            if target is None:
                raise ValueError(value)
            target.relative_to(SITE.resolve())
        except ValueError:
            findings.fail(f"{source}: og:image is outside public/: {value}")
            continue
        if not target.is_file():
            findings.fail(f"{source}: og:image does not exist under public/: {value}")


def check_article_page(page: Path, parser: ArticleHTMLParser, text: str, findings: Findings) -> None:
    source = rel(page)
    if not HTML_DOCTYPE_RE.search(text):
        findings.fail(f"{source}: missing <!DOCTYPE html>")
    if not parser.html_lang:
        findings.fail(f"{source}: <html> is missing a lang attribute")
    if not parser.has_charset:
        findings.fail(f"{source}: missing charset declaration")
    if not any(parser.titles):
        findings.fail(f"{source}: missing or empty <title>")
    for tag in ("header", "main", "footer", "h1"):
        if tag not in parser.tags:
            findings.fail(f"{source}: missing <{tag}>")
    assets = [("stylesheet", url) for url in parser.stylesheets]
    assets.extend(("script", url) for url in parser.scripts)
    for kind, url in assets:
        raw = url.strip()
        if not raw:
            findings.fail(f"{source}: {kind} has no local path")
            continue
        if article_has_scheme(raw):
            findings.fail(f"{source}: {kind} must not load from an external host: {url}")
            continue
        try:
            target = resolve_article_url(raw, page)
        except CheckFailure as exc:
            findings.fail(f"{source}: {kind}: {exc}")
            continue
        if target is None or not target.is_file():
            findings.fail(f"{source}: missing local {kind}: {url}")
    for attr, url in parser.refs:
        try:
            target = resolve_article_url(url, page)
        except CheckFailure as exc:
            findings.fail(f"{source}: {attr}: {exc}")
            continue
        if target is not None and target.is_dir():
            try:
                path = unquote(urlparse(url.strip()).path)
            except ValueError:
                path = ""
            if attr == "href" and (path.endswith("/") or path in {".", ".."}):
                if not (target / "index.html").is_file():
                    findings.fail(f"{source}: {attr}: directory link has no index.html: {url}")


def parse_article_feed(path: Path, findings: Findings, source: str) -> ET.Element | None:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        findings.fail(f"{source}: RSS is not well-formed XML: {exc}")
        return None
    if root.tag != "rss":
        findings.fail(f"{source}: root element must be <rss>")
        return None
    return root


def check_article_feed(articles: list[Path], findings: Findings) -> None:
    source = "public/rss.xml"
    root = parse_article_feed(SITE / "rss.xml", findings, source)
    if root is None:
        return
    channel = root.find("channel")
    if channel is None:
        findings.fail(f"{source}: missing <channel>")
        return

    def value(element: ET.Element, name: str) -> str:
        return (element.findtext(name) or "").strip()

    for name in ("title", "link"):
        if not value(channel, name):
            findings.fail(f"{source}: channel is missing non-empty <{name}>")
    items = root.findall("./channel/item")
    for number, item in enumerate(items, 1):
        label = f"{source}: item {number}"
        for name in ("title", "link", "guid", "pubDate"):
            if not value(item, name):
                findings.fail(f"{label}: missing non-empty <{name}>")
        for name in ("link", "guid"):
            url = value(item, name)
            if not url:
                continue
            match = re.fullmatch(
                re.escape(ARTICLE_SITE_ORIGIN) + r"/articles/([^/?#\\]+)/", url
            )
            slug = unquote(match.group(1)) if match else ""
            if (
                not match
                or not is_absolute_https(url)
                or slug in {".", ".."}
                or "/" in slug
                or "\\" in slug
                or "\x00" in slug
            ):
                findings.fail(
                    f"{label}: <{name}> must be an absolute article URL under "
                    f"{ARTICLE_SITE_ORIGIN}/articles/<slug>/: {url}"
                )
                continue
            if not (SITE / "articles" / slug / "index.html").is_file():
                findings.fail(f"{label}: <{name}> article page does not exist: {url}")
    if len(items) != len(articles):
        findings.fail(
            f"{source}: has {len(items)} item(s), expected {len(articles)} for the published article pages"
        )


def run_article_generator(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        ["python3", "scripts/build_articles.py", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        errors="replace",
        env=env,
    )


def generator_output(result: subprocess.CompletedProcess[str]) -> str:
    return " | ".join(
        line.strip()
        for line in (result.stdout + "\n" + result.stderr).splitlines()
        if line.strip()
    )


def check_article_generator_fixtures(findings: Findings) -> None:
    with tempfile.TemporaryDirectory(prefix="site-article-check-") as tmp:
        base = Path(tmp)
        counter = 0

        def run_fixture(
            name: str,
            fields: dict[str, str] | None,
            slug: str = "fixture-article",
        ) -> tuple[subprocess.CompletedProcess[str] | None, Path]:
            nonlocal counter
            counter += 1
            folder = base / str(counter)
            content = folder / "content"
            out = folder / "out"
            content.mkdir(parents=True)
            out.mkdir()
            if fields is not None:
                lines = ["---"]
                lines.extend(f"{key}: {value}" for key, value in fields.items())
                lines.extend(["---", "", "Fixture article body.", ""])
                (content / f"{slug}.md").write_text("\n".join(lines), encoding="utf-8")
            try:
                result = run_article_generator(
                    ["--content-dir", str(content), "--out-dir", str(out)]
                )
            except OSError as exc:
                findings.fail(f"article generator fixture ({name}): cannot run: {exc}")
                return None, out
            return result, out

        def report(name: str, message: str) -> None:
            findings.fail(
                f"article generator fixture ({name}): {message}".replace(str(base), "<temp>")
            )

        def successful(
            name: str, fields: dict[str, str] | None
        ) -> tuple[Path, ET.Element] | None:
            result, out = run_fixture(name, fields)
            if result is None:
                return None
            if result.returncode != 0:
                report(name, f"exited {result.returncode}: {generator_output(result)}")
                return None
            if not (out / "articles" / "index.html").is_file():
                report(name, "did not build articles/index.html")
                return None
            local = Findings()
            root = parse_article_feed(out / "rss.xml", local, "rss.xml")
            for error in local.errors:
                report(name, error)
            if root is None:
                return None
            if root.find("channel") is None:
                report(name, "RSS is missing <channel>")
                return None
            return out, root

        def single_item(name: str, fields: dict[str, str]) -> tuple[Path, ET.Element] | None:
            built = successful(name, fields)
            if built is None:
                return None
            out, root = built
            items = root.findall("./channel/item")
            if len(items) != 1:
                report(name, f"RSS has {len(items)} item(s), expected 1")
                return None
            if not (out / "articles" / "fixture-article" / "index.html").is_file():
                report(name, "did not build the article page")
                return None
            return out, items[0]

        default = {
            "title": "Fixture title",
            "date": "2026-01-02",
            "summary": "Fixture summary",
        }

        empty = successful("empty content", None)
        if empty is not None:
            items = empty[1].findall(".//item")
            if items:
                report("empty content", f"RSS has {len(items)} item(s), expected 0")

        name = "article without cover"
        no_cover = single_item(name, default)
        if no_cover is not None:
            local = Findings()
            parsed = parse_article_html(
                no_cover[0] / "articles" / "fixture-article" / "index.html",
                local,
                "article page",
            )
            for error in local.errors:
                report(name, error)
            if parsed is not None:
                images = parsed[1].meta.get("og:image", [])
                if images != [ARTICLE_FALLBACK_IMAGE]:
                    report(
                        name,
                        f"og:image must be the absolute site fallback {ARTICLE_FALLBACK_IMAGE}, got {images}",
                    )
                elif not (SITE / "og-image.png").is_file():
                    report(name, "fallback image public/og-image.png does not exist")

        for field, rss_name in (("title", "title"), ("summary", "description")):
            name = f"RSS escaping in {field}"
            original = f"""Fixture {field} with & and <tag> and "double" and 'single' quotes &amp;"""
            fields = dict(default)
            fields[field] = original
            built = single_item(name, fields)
            if built is not None:
                recovered = built[1].findtext(rss_name)
                if recovered != original:
                    report(
                        name,
                        f"RSS <{rss_name}> did not preserve the original characters: {recovered!r}",
                    )

        invalid: list[tuple[str, dict[str, str], str]] = []
        invalid.append(
            ("missing cover file", {**default, "cover": "missing-cover.png"}, "fixture-article")
        )
        for field in ("title", "date", "summary"):
            fields = dict(default)
            del fields[field]
            invalid.append((f"missing required field {field}", fields, "fixture-article"))
        invalid.append(("invalid date", {**default, "date": "2026-02-30"}, "fixture-article"))
        invalid.append(("invalid slug", dict(default), "Invalid Slug"))
        for name, fields, slug in invalid:
            result, _out = run_fixture(name, fields, slug)
            if result is not None and result.returncode == 0:
                report(name, "generator succeeded but must exit non-zero")


def check_articles(findings: Findings) -> None:
    generator = ROOT / "scripts" / "build_articles.py"
    articles_dir = SITE / "articles"
    index = articles_dir / "index.html"
    feed = SITE / "rss.xml"
    for path in (generator, index, feed):
        if not path.is_file():
            findings.fail(f"missing required file: {path.relative_to(ROOT).as_posix()}")

    if generator.is_file():
        try:
            result = run_article_generator(["--check"])
        except OSError as exc:
            findings.fail(f"cannot run scripts/build_articles.py --check: {exc}")
        else:
            if result.returncode != 0:
                findings.fail(
                    "scripts/build_articles.py --check exited "
                    f"{result.returncode}: {generator_output(result)}"
                )

    articles = (
        sorted(p for p in articles_dir.glob("*/index.html") if p.is_file())
        if articles_dir.is_dir()
        else []
    )
    article_set = set(articles)
    parsed_pages: dict[Path, ArticleHTMLParser] = {}
    if articles_dir.is_dir():
        for page in sorted(articles_dir.rglob("*.html")):
            if not page.is_file():
                continue
            parsed = parse_article_html(page, findings, rel(page))
            if parsed is None:
                continue
            text, parser = parsed
            parsed_pages[page] = parser
            check_article_page(page, parser, text, findings)
            check_article_rss_link(page, parser, findings, rel(page))
            if page in article_set:
                check_article_metadata(parser, findings, rel(page))
                if not article_links_to(parser.anchors, page, index):
                    findings.fail(f"{rel(page)}: does not link back to public/articles/index.html")

    if index in parsed_pages:
        for article in articles:
            if not article_links_to(parsed_pages[index].anchors, index, article):
                findings.fail(f"public/articles/index.html: does not link to {rel(article)}")

    home = SITE / "index.html"
    if home.is_file():
        parsed_home = parse_article_html(home, findings, "public/index.html")
        if parsed_home is not None:
            home_parser = parsed_home[1]
            check_article_rss_link(home, home_parser, findings, "public/index.html")
            if not article_links_to(home_parser.nav_links, home, index):
                findings.fail(
                    "public/index.html: nav.site-nav does not link to public/articles/index.html"
                )

    if feed.is_file():
        check_article_feed(articles, findings)

    if generator.is_file():
        check_article_generator_fixtures(findings)


NEW_SITE_ORIGIN = "https://beehiveoss.org"


def check_new_domain_metadata(findings: Findings) -> None:
    pages = [SITE / "index.html", SITE / "articles" / "index.html"]
    articles_dir = SITE / "articles"
    if articles_dir.is_dir():
        pages.extend(sorted(p for p in articles_dir.glob("*/index.html") if p.is_file()))
    prefix = NEW_SITE_ORIGIN + "/"
    for page in pages:
        if not page.is_file():
            findings.fail(f"missing required file: {rel(page)}")
            continue
        parsed = parse_article_html(page, findings, rel(page))
        if parsed is None:
            continue
        parser = parsed[1]
        source = rel(page)
        canonicals = [
            link.get("href", "").strip()
            for link in parser.links
            if "canonical" in link.get("rel", "").lower().split()
        ]
        if not canonicals:
            findings.fail(f"{source}: missing <link rel=\"canonical\">")
        for href in canonicals:
            if not href.startswith(prefix):
                findings.fail(f"{source}: canonical must start with {prefix}: {href}")
        for key in ("og:url", "og:image", "twitter:image"):
            values = parser.meta.get(key, [])
            if not values:
                findings.fail(f"{source}: missing {key}")
            for value in values:
                if not value.startswith(prefix):
                    findings.fail(f"{source}: {key} must start with {prefix}: {value}")


def check_new_domain_feed(findings: Findings) -> None:
    source = "public/rss.xml"
    feed = SITE / "rss.xml"
    if not feed.is_file():
        return
    root = parse_article_feed(feed, findings, source)
    if root is None:
        return
    prefix = NEW_SITE_ORIGIN + "/"
    channel = root.find("channel")
    if channel is None:
        return
    link = (channel.findtext("link") or "").strip()
    if not link.startswith(prefix):
        findings.fail(f"{source}: channel <link> must start with {prefix}: {link}")
    for number, item in enumerate(root.findall("./channel/item"), 1):
        for name in ("link", "guid"):
            value = (item.findtext(name) or "").strip()
            if not value.startswith(prefix):
                findings.fail(
                    f"{source}: item {number} <{name}> must start with {prefix}: {value}"
                )


MIDDLEWARE_CHECK_JS = r"""
import { pathToFileURL } from "node:url";
const OLD_HOST = ["beehive", "oss", "pages", "dev"].join(".").replace("beehive.oss", "beehive-oss");
const problems = [];
const mod = await import(pathToFileURL(process.argv[2]).href);
if (typeof mod.onRequest !== "function") {
  problems.push("functions/_middleware.js: does not export onRequest");
} else {
  const marker = { marker: true };
  const cases = [
    ["https://" + OLD_HOST + "/", 301, "https://beehiveoss.org/"],
    ["https://" + OLD_HOST + "/articles/?x=1", 301, "https://beehiveoss.org/articles/?x=1"],
    ["https://" + OLD_HOST.toUpperCase() + "/", 301, "https://beehiveoss.org/"],
    ["https://beehiveoss.org/articles/", 0, ""],
    ["https://www.beehiveoss.org/", 0, ""],
    ["https://2c838863." + OLD_HOST + "/", 0, ""],
  ];
  for (const [url, status, location] of cases) {
    let nextCalled = false;
    const context = {
      request: new Request(url),
      next: async () => { nextCalled = true; return marker; },
    };
    let response;
    try {
      response = await mod.onRequest(context);
    } catch (err) {
      problems.push("functions/_middleware.js: onRequest threw for " + url + ": " + err);
      continue;
    }
    if (status === 301) {
      if (!response || response.status !== 301) {
        problems.push("functions/_middleware.js: " + url + " must return 301, got " + (response && response.status));
      } else if (response.headers.get("location") !== location) {
        problems.push("functions/_middleware.js: " + url + " must redirect to " + location + ", got " + response.headers.get("location"));
      }
    } else if (response !== marker || !nextCalled) {
      problems.push("functions/_middleware.js: " + url + " must be passed to next() unchanged");
    }
  }
}
for (const p of problems) console.log(p);
"""


def check_domain_redirect(findings: Findings) -> None:
    source = "functions/_middleware.js"
    path = ROOT / "functions" / "_middleware.js"
    if not path.is_file():
        findings.fail(f"missing required file: {source}")
        return
    node = shutil.which("node")
    if not node:
        return
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "middleware_check.mjs"
        script.write_text(MIDDLEWARE_CHECK_JS, encoding="utf-8")
        try:
            result = subprocess.run(
                [node, str(script), str(path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            findings.fail(f"{source}: cannot run redirect check: {exc}")
            return
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        findings.fail(f"{source}: redirect check failed to run: {err}")
        return
    for line in result.stdout.splitlines():
        if line.strip():
            findings.fail(line.strip())


def main() -> int:
    os.chdir(ROOT)
    findings = Findings()
    check_required_files(findings)
    for path in iter_repo_files():
        if not is_text_file(path):
            continue
        try:
            text = read_text(path)
        except UnicodeDecodeError:
            findings.fail(f"{rel(path)}: is not valid UTF-8")
            continue
        check_typographic_dashes(path, text, findings)
        check_forbidden_terms(path, text, findings)
        check_secrets(path, text, findings)
    check_html(findings)
    check_css(findings)
    check_js(findings)
    check_projects_json(findings)
    check_forgejo_contributions_json(findings)
    check_articles(findings)
    check_new_domain_metadata(findings)
    check_new_domain_feed(findings)
    check_domain_redirect(findings)
    if findings.errors:
        print("SITE CHECK FAILED")
        for item in findings.errors:
            print(f"  - {item}")
        print(f"{len(findings.errors)} problem(s) found.")
        return 1
    print("SITE CHECK PASSED")
    print("  HTML landmarks, projects data, CSS, JavaScript,")
    print("  local assets, wording, and house style are clean.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
