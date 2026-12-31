#!/usr/bin/env python3
"""Refresh public receipts from commit statuses on Forgejo.

Reads FORGEJO_BASE_URL, FORGEJO_TOKEN and RECEIPTS_STATUS_CONTEXT. FORGEJO_HEATMAP_USER defaults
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
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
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


OUT = DATA / "receipts.json"
SCHEMA = "beehive-oss-site.receipts.v1"
FINISHED = ("success", "failure", "error")
SCORE_PARTS = [
    ("GNU suite", "GNU"),
    ("self-check", "self-check"),
    ("harness", "harness"),
    ("starter cases", "starter"),
    ("starter", "starter"),
]


def parse_time(value: object) -> datetime:
    if not isinstance(value, str):
        fail("Forgejo status has no timestamp")
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        fail("Forgejo status has an invalid timestamp")
    if moment.tzinfo is None:
        fail("Forgejo status has a timestamp without a time zone")
    return moment.astimezone(timezone.utc)


def context_matches(context: object, status_context: str) -> bool:
    if not isinstance(context, str):
        return False
    if "/" in status_context:
        return context == status_context
    return context.endswith("/" + status_context)


def make_receipt(project: dict, sha: str, statuses: list[dict], status_context: str | None = None) -> dict | None:
    if status_context is None:
        status_context = require_env("RECEIPTS_STATUS_CONTEXT")
    mine = []
    for status in statuses:
        context = status.get("context")
        state = status.get("status") or status.get("state")
        if context_matches(context, status_context) and state in FINISHED:
            mine.append((parse_time(status.get("created_at")), status.get("id") if isinstance(status.get("id"), int) else 0, state, status))
    if not mine:
        return None
    moment, _, state, latest = max(mine, key=lambda x: (x[0], x[1]))
    description = latest.get("description")
    description = description if isinstance(description, str) else ""
    suite, scores, used = [], [], set()
    for label, short in SCORE_PARTS:
        if short in used:
            continue
        match = re.search(re.escape(label) + r"\s+(\d+)/(\d+)", description)
        if match:
            used.add(short)
            suite.append(label)
            scores.append(f"{match.group(1)}/{match.group(2)} {short}")
    result = "PASS" if state == "success" else "FAIL"
    if scores:
        result += " " + ", ".join(scores)
    return {
        "repo": project["public"],
        "commit": sha[:7],
        # Published copies can have different commit ids, so link to the public history.
        "commit_url": project["url"] + "/commits/main",
        "suite": " + ".join(suite) if suite else "check",
        "result": result,
        "timestamp": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def repo_commits(fj: Forgejo, repo: str) -> list[str]:
    shas: dict[str, None] = {}

    def add(value: object) -> None:
        if isinstance(value, str) and SHA.fullmatch(value):
            shas[value] = None

    for commit in fj.pages(repo, "commits", {"sha": "main", "stat": "false", "files": "false", "verification": "false"}):
        add(commit.get("sha"))
    for pull in fj.pages(repo, "pulls", {"state": "all"}):
        head = pull.get("head") or {}
        if isinstance(head, dict):
            add(head.get("sha"))
    for branch in fj.pages(repo, "branches"):
        commit = branch.get("commit") or {}
        if isinstance(commit, dict):
            add(commit.get("id"))
    return list(shas)


def refresh() -> bool:
    """Refresh receipts from Forgejo. Return True when the file changed."""
    status_context = require_env("RECEIPTS_STATUS_CONTEXT")
    fj = Forgejo()
    old = read_json(OUT)
    if not isinstance(old, dict):
        fail("receipts.json is not an object")
    projects = public_projects(fj)
    jobs = [(project, sha) for project in projects for sha in repo_commits(fj, project["id"])]

    def one(job: tuple[dict, str]) -> dict | None:
        project, sha = job
        statuses = fj.pages(project["id"], "commits/" + sha + "/statuses")
        return make_receipt(project, sha, statuses, status_context)

    with ThreadPoolExecutor(max_workers=8) as pool:
        receipts = [r for r in pool.map(one, jobs) if r is not None]
    if not receipts:
        fail("Forgejo returned no finished receipts; leaving receipts.json unchanged")
    receipts.sort(key=lambda r: (r["timestamp"], r["repo"], r["commit"]), reverse=True)
    passed = sum(1 for r in receipts if r["result"].startswith("PASS"))
    totals = {"judged": len(receipts), "passed": passed, "rejected": len(receipts) - passed}
    entries = receipts[:10]
    if old.get("schema") == SCHEMA and old.get("totals") == totals and old.get("entries") == entries:
        return False
    write_output({
        "schema": SCHEMA,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "totals": totals,
        "entries": entries,
    })
    return True


def main() -> None:
    refresh()


if __name__ == "__main__":
    main()
