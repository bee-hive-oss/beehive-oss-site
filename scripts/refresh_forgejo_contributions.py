#!/usr/bin/env python3
"""Refresh the public Forgejo contribution aggregate.

Reads FORGEJO_BASE_URL and FORGEJO_TOKEN. FORGEJO_HEATMAP_USER defaults
to bryan. When both CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET are
set, those values are sent as request headers. Credentials are never
printed. A failed request leaves the existing JSON file unchanged.
Call refresh() to run the same refresh from another program.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "data" / "forgejo-contributions.json"
SCHEMA = "beehive-oss-site.forgejo-contributions.v1"
USER_AGENT = "beehive-oss-site-refresh/1.0"
# 53 full weeks, matching the heatmap API's max age so empty days can be drawn.
HEATMAP_WINDOW_SECONDS = 371 * 24 * 60 * 60


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def env_value(name: str) -> str:
    return os.environ.get(name, "").strip()


def require_env(name: str) -> str:
    value = env_value(name)
    if not value:
        fail("missing " + name)
    if any(ch in value for ch in ("\r", "\n", "\0")):
        fail(name + " is not a single line")
    return value


def heatmap_user() -> str:
    user = env_value("FORGEJO_HEATMAP_USER") or "bryan"
    if any(ch in user for ch in ("\r", "\n", "\0", "/", "\\", "?", "#", " ")):
        fail("FORGEJO_HEATMAP_USER is not a single path segment")
    if user in (".", ".."):
        fail("FORGEJO_HEATMAP_USER is not a single path segment")
    return user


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


def fetch_heatmap(base_url: str, token: str, user: str) -> object:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        fail("FORGEJO_BASE_URL must be an http(s) base URL")
    if parsed.username or parsed.password:
        fail("FORGEJO_BASE_URL must not include credentials")
    url = base_url.rstrip("/") + "/api/v1/users/" + urllib.parse.quote(user) + "/heatmap"
    headers = {
        "Authorization": "token " + token,
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    headers.update(header_pair())
    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=60) as response:
            if response.status != 200:
                fail("heatmap request failed (" + str(response.status) + ")")
            raw = response.read()
    except urllib.error.HTTPError as exc:
        fail("heatmap request failed (" + str(exc.code) + ")")
    except (urllib.error.URLError, TimeoutError, OSError):
        fail("heatmap request failed")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        fail("heatmap response is not JSON")


def parse_buckets(payload: object) -> list[tuple[int, int]]:
    if not isinstance(payload, list):
        fail("heatmap response is not a list")
    rows: list[tuple[int, int]] = []
    for item in payload:
        if not isinstance(item, dict):
            fail("heatmap bucket is not an object")
        if "timestamp" not in item or "contributions" not in item:
            fail("heatmap bucket is missing timestamp or contributions")
        timestamp = item["timestamp"]
        contributions = item["contributions"]
        if not is_int(timestamp):
            fail("heatmap timestamp is not an integer")
        if not is_int(contributions) or contributions < 0:
            fail("heatmap contributions is not a non-negative integer")
        rows.append((timestamp, contributions))
    # Forgejo also answers with [] when the token may not see the activity.
    if not rows:
        fail("heatmap is empty")
    return rows


DEFAULT_TZ = "America/Chicago"


def bucket_zone() -> ZoneInfo:
    name = env_value("FORGEJO_HEATMAP_TZ") or DEFAULT_TZ
    try:
        return ZoneInfo(name)
    except Exception:
        fail("FORGEJO_HEATMAP_TZ is not a valid IANA time zone")


def local_day(timestamp: int, tz: ZoneInfo) -> date:
    try:
        return datetime.fromtimestamp(timestamp, tz).date()
    except (OverflowError, OSError, ValueError):
        fail("heatmap timestamp is out of range")


def aggregate(rows: list[tuple[int, int]], now: datetime, tz: ZoneInfo | None = None) -> dict:
    zone = tz or bucket_zone()
    by_day: dict[date, int] = {}
    for timestamp, contributions in rows:
        day = local_day(timestamp, zone)
        by_day[day] = by_day.get(day, 0) + contributions
    moment_utc = now.astimezone(timezone.utc)
    moment_local = moment_utc.astimezone(zone)
    range_end = moment_local.date()
    range_start = datetime.fromtimestamp(
        int(moment_utc.timestamp()) - HEATMAP_WINDOW_SECONDS,
        zone,
    ).date()
    for day in by_day:
        if day < range_start:
            range_start = day
        if day > range_end:
            range_end = day
    days = []
    total = 0
    for day in sorted(by_day):
        contributions = by_day[day]
        if contributions <= 0:
            continue
        days.append({"date": day.isoformat(), "contributions": contributions})
        total += contributions
    return {
        "schema": SCHEMA,
        "source": "Forgejo contribution heatmap",
        "window": "last 12 months",
        "total_contributions": total,
        "active_days": len(days),
        "range_start": range_start.isoformat(),
        "range_end": range_end.isoformat(),
        "days": days,
        "updated_at": moment_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def write_output(document: dict) -> None:
    payload = json.dumps(document, indent=2) + "\n"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUT.with_name(OUT.name + ".tmp")
    try:
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, OUT)
    except OSError:
        try:
            temporary.unlink()
        except OSError:
            pass
        fail("could not write the contributions file")


def contribution_data(document: dict) -> dict:
    return {key: value for key, value in document.items() if key != "updated_at"}


def refresh() -> bool:
    """Refresh contributions from Forgejo. Return True when the file changed."""
    base_url = require_env("FORGEJO_BASE_URL")
    token = require_env("FORGEJO_TOKEN")
    user = heatmap_user()
    payload = fetch_heatmap(base_url, token, user)
    document = aggregate(parse_buckets(payload), datetime.now(timezone.utc))
    if OUT.exists():
        try:
            current = json.loads(OUT.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            fail("could not read the existing contributions file")
        if isinstance(current, dict) and contribution_data(current) == contribution_data(document):
            return False
    write_output(document)
    return True


def main() -> None:
    refresh()


if __name__ == "__main__":
    main()
