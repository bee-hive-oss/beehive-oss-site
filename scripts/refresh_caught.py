#!/usr/bin/env python3
"""Refresh the public Caught it list from merged bug fixes on Forgejo.

Reads FORGEJO_BASE_URL and FORGEJO_TOKEN. FORGEJO_HEATMAP_USER defaults
to bryan and names the owner of the Forgejo repos. When both
CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET are set, those values
are sent as request headers. Credentials are never printed. A failed
request leaves the existing JSON file unchanged.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "public" / "data"
USER_AGENT = "beehive-oss-site-refresh/1.0"
SEGMENT = re.compile(r"[A-Za-z0-9._-]+")
SHA = re.compile(r"[0-9a-f]{40}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def env_value(name: str) -> str:
    return os.environ.get(name, "").strip()


def require_env(name: str) -> str:
    value = env_value(name)
    if not value:
        fail("missing " + name)
    if any(ch in value for ch in ("\r", "\n", "\0")):
        fail(name + " is not a single line")
    return value


def header_pair() -> dict[str, str]:
    client_id = env_value("CF_ACCESS_CLIENT_ID")
    client_secret = env_value("CF_ACCESS_CLIENT_SECRET")
    if not client_id or not client_secret:
        return {}
    for name, value in (
        ("CF_ACCESS_CLIENT_ID", client_id),
        ("CF_ACCESS_CLIENT_SECRET", client_secret),
    ):
        if any(ch in value for ch in ("\r", "\n", "\0")):
            fail(name + " is not a single header value")
    return {
        "CF-Access-Client-Id": client_id,
        "CF-Access-Client-Secret": client_secret,
    }


class Forgejo:
    def __init__(self) -> None:
        base_url = require_env("FORGEJO_BASE_URL")
        token = require_env("FORGEJO_TOKEN")
        parsed = urllib.parse.urlparse(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            fail("FORGEJO_BASE_URL must be an http(s) base URL")
        if parsed.username or parsed.password:
            fail("FORGEJO_BASE_URL must not include credentials")
        self.base = base_url.rstrip("/") + "/api/v1/repos/"
        self.owner = env_value("FORGEJO_HEATMAP_USER") or "bryan"
        if not valid_segment(self.owner):
            fail("FORGEJO_HEATMAP_USER is not a single path segment")
        self.headers = {
            "Authorization": "token " + token,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        self.headers.update(header_pair())

    def get(self, repo: str, path: str, params: dict | None = None, raw: bool = False, optional: bool = False):
        query = "?" + urllib.parse.urlencode(params) if params else ""
        url = self.base + urllib.parse.quote(self.owner, safe="") + "/" + urllib.parse.quote(repo, safe="") + "/" + path + query
        request = urllib.request.Request(url, headers=self.headers, method="GET")
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(request, timeout=60) as response:
                if response.status != 200:
                    fail("Forgejo request failed (" + str(response.status) + ")")
                body = response.read()
                more = response.headers.get("X-HasMore")
        except urllib.error.HTTPError as exc:
            if optional and exc.code == 404:
                return None, None
            fail("Forgejo request failed (" + str(exc.code) + ")")
        except (urllib.error.URLError, TimeoutError, OSError):
            fail("Forgejo request failed")
        try:
            text = body.decode("utf-8")
            return (text if raw else json.loads(text)), more
        except (UnicodeDecodeError, json.JSONDecodeError):
            fail("Forgejo response could not be read")

    def pages(self, repo: str, path: str, params: dict | None = None) -> list[dict]:
        out: list[dict] = []
        seen: set[str] = set()
        page = 1
        while True:
            query = dict(params or {})
            query.update({"limit": 50, "page": page})
            batch, more = self.get(repo, path, query)
            if batch is None:
                batch = []
            if not isinstance(batch, list) or any(not isinstance(x, dict) for x in batch):
                fail("Forgejo response is not a list")
            if not batch:
                return out
            signature = json.dumps([batch[0], batch[-1]], sort_keys=True)
            if signature in seen:
                fail("Forgejo pagination did not advance")
            seen.add(signature)
            out.extend(batch)
            if more is not None and more.lower() == "false":
                return out
            page += 1


def valid_segment(value: object) -> bool:
    return isinstance(value, str) and bool(SEGMENT.fullmatch(value)) and value not in (".", "..")


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        fail("could not read " + path.name)


def public_projects(fj: Forgejo) -> list[dict]:
    data = read_json(DATA / "projects.json")
    projects = data.get("projects") if isinstance(data, dict) else None
    if not isinstance(projects, list):
        fail("projects.json has no projects list")
    found = []
    seen = set()
    for project in projects:
        if not isinstance(project, dict):
            fail("projects.json has an invalid project")
        url = project.get("url")
        if not isinstance(url, str) or not url:
            continue
        url = url.rstrip("/")
        match = re.fullmatch(r"https://github\.com/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)", url)
        ident = project.get("id")
        if not match or not valid_segment(ident) or not all(valid_segment(x) for x in match.groups()):
            continue
        public = match.group(1) + "/" + match.group(2)
        index, _ = fj.get(ident, "raw/repo-index.toml", {"ref": "main"}, raw=True, optional=True)
        if index is not None:
            try:
                parsed = tomllib.loads(index)
            except tomllib.TOMLDecodeError:
                fail("could not read the publishing settings for " + ident)
            publish = parsed.get("publish") or {}
            site = parsed.get("site") or {}
            if not isinstance(publish, dict) or not isinstance(site, dict):
                fail("invalid publishing settings for " + ident)
            declared = publish.get("github")
            if declared is False or declared == "":
                if site.get("github") != url:
                    continue
            elif declared is not None and declared != public:
                continue
        if ident not in seen:
            seen.add(ident)
            name = project.get("name")
            found.append({
                "id": ident,
                "name": name if isinstance(name, str) and name else ident,
                "url": url,
                "public": public,
            })
    return found


def write_output(document: dict) -> None:
    payload = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    temporary = OUT.with_name(OUT.name + ".tmp")
    try:
        temporary.write_text(payload, encoding="utf-8")
        os.chmod(temporary, 0o644)
        os.replace(temporary, OUT)
    except OSError:
        try:
            temporary.unlink()
        except OSError:
            pass
        fail("could not write " + OUT.name)


OUT = DATA / "caught.json"
SCHEMA = "beehive-oss-site.caught.v1"
ISSUE = re.compile(r"\b(?:crash(?:es|ed|ing)?|hang(?:s|ing)?|overflow(?:s|ed|ing)?|mismatch(?:es|ed)?)\b", re.I)
FOUND = re.compile(r"\b(?:found|caught|detected|reported|revealed)\b.*\b(?:fuzz\w*|cargo-fuzz|libfuzzer|afl)\b|\b(?:fuzz\w*|cargo-fuzz|libfuzzer|afl)\b.*\b(?:found|caught|detected|reported|revealed)\b", re.I)
FIX = re.compile(r"\b(?:fix(?:es|ed|ing)?|correct(?:s|ed|ing)?|resolv(?:e|es|ed|ing)|repair(?:s|ed|ing)?)\b", re.I)
FUZZ = re.compile(r"\b(?:fuzz\w*|cargo-fuzz|libfuzzer|afl)\b", re.I)
COMPARE = re.compile(r"\b(?:compar\w*|differential|differ\w*|parity)\b", re.I)
DASHES = re.compile("[\u2011\u2012\u2013\u2014\u2015\u2212]")


def _term(*codes: int) -> str:
    return bytes(codes).decode("ascii")


PRIVATE = re.compile(
    r"(?i)(?<![A-Za-z0-9])(" + "|".join([
        "private", "internal", "localhost",
        _term(0x68, 0x6F, 0x6E, 0x65, 0x79, 0x70, 0x6F, 0x74),
        _term(0x6C, 0x65, 0x76, 0x6F),
        _term(0x6F, 0x6E, 0x64, 0x61, 0x6C, 0x6F),
        _term(0x62, 0x72, 0x79, 0x61, 0x6E),
    ]) + r")(?![A-Za-z0-9])"
)
SECRET = re.compile(r"(?:ghp_|github_pat_|gho_|ghs_)[A-Za-z0-9_]{10,}|https?://|\S+@\S+\.[A-Za-z]{2,}")


# A title that only mentions crashes, such as a feature for sorting crash reports, is not a caught bug.
REMEDY = re.compile(r"\b(?:prevent(?:s|ed|ing)?|avoid(?:s|ed|ing)?|reject(?:s|ed|ing)?|stop(?:s|ped|ping)?|eliminat(?:e|es|ed|ing)|handle(?:s|d)?|do not|does not|no longer|cannot|never|without|no)\b", re.I)
LEADING_ISSUE = re.compile(r"^(?:(?:an?|integer|signed|unsigned|buffer|heap|stack|memory)\s+)*(?:crash|hang|overflow|mismatch)", re.I)


def is_bug_fix(title: str) -> bool:
    if ISSUE.search(title) and (FIX.search(title) or REMEDY.search(title) or LEADING_ISSUE.search(title)):
        return True
    gnu_compare = bool(re.search(r"\bGNU\b", title, re.I) and COMPARE.search(title))
    if FIX.search(title) and (FUZZ.search(title) or gnu_compare):
        return True
    return bool(re.search(r"\bbugs?\b", title, re.I) and (FOUND.search(title) or gnu_compare))


def clean_title(title: str) -> str:
    title = re.sub(r"\s*\(edits protected .*\)\s*$", "", title, flags=re.I)
    title = DASHES.sub("-", title)
    return " ".join(title.split())


def identifiers(text: str) -> set[str]:
    return set(re.findall(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b", text))


def exact_public_fix(project: dict, pull: dict) -> str | None:
    """Read an explicitly recorded public fix link from a merged pull request."""
    source = pull.get("original_url")
    candidates = [source] if isinstance(source, str) else []
    body = pull.get("body")
    if isinstance(body, str):
        candidates.extend(re.findall(r"(?m)^Public fix:[ \t]*(\S+)[ \t]*$", body))
    pattern = re.compile(
        re.escape(project["url"]) + r"/(?:commit/[0-9a-f]{7,40}|pull/[1-9][0-9]*)"
    )
    found = []
    for candidate in candidates:
        if pattern.fullmatch(candidate) and candidate not in found:
            found.append(candidate)
    return found[0] if len(found) == 1 else None


def refresh() -> bool:
    """Add merged public bug fixes from Forgejo. Return True when the file changed."""
    fj = Forgejo()
    old = read_json(OUT)
    if not isinstance(old, dict) or not isinstance(old.get("entries"), list):
        fail("caught.json has no entries list")
    entries = list(old["entries"])
    candidates = []
    for project in public_projects(fj):
        for pull in fj.pages(project["id"], "pulls", {"state": "closed"}):
            if pull.get("merged") is not True:
                continue
            title = pull.get("title")
            if not isinstance(title, str) or not is_bug_fix(title):
                continue
            title = clean_title(title)
            text = project["name"] + ": " + title
            if not title or PRIVATE.search(text) or SECRET.search(text):
                continue
            query = urllib.parse.urlencode({"q": title})
            url = project["url"] + "/commits/main?" + query
            exact = exact_public_fix(project, pull)
            entry = {"text": text, "url": exact or url}
            candidates.append((str(pull.get("merged_at") or ""), project["id"], pull.get("number") or 0, project, title, entry, url, exact))

    candidates.sort(key=lambda x: (x[0], x[1], x[2]))
    for _, _, _, project, title, entry, fallback, exact in candidates:
        duplicate = False
        for existing in entries:
            if not isinstance(existing, dict):
                continue
            existing_url = existing.get("url")
            existing_text = existing.get("text")
            if existing_url == entry["url"] or existing_text == entry["text"] or existing_text == title:
                duplicate = True
                break
            # Earlier hand-written entries may describe the same fix in different words.
            if (
                isinstance(existing_url, str)
                and isinstance(existing_text, str)
                and (existing_url == project["url"] or existing_url.startswith(project["url"] + "/"))
                and identifiers(existing_text) & identifiers(title)
            ):
                duplicate = True
                break
        if not duplicate:
            entries.append(entry)
        elif exact:
            # Upgrade only the generated search link for this exact entry.
            for index, existing in enumerate(entries):
                if (
                    isinstance(existing, dict)
                    and existing.get("text") == entry["text"]
                    and existing.get("url") == fallback
                ):
                    updated = dict(existing)
                    updated["url"] = exact
                    entries[index] = updated
    if entries == old["entries"]:
        return False
    document = dict(old)
    document.setdefault("schema", SCHEMA)
    document["entries"] = entries
    write_output(document)
    return True


def main() -> None:
    refresh()


if __name__ == "__main__":
    main()
