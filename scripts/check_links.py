"""Check every url and api_docs link in data/sources.json, and optionally fix what can be fixed.

Run from the repository root:

    python3 scripts/check_links.py                 # report only; exits 1 if any link is broken
    python3 scripts/check_links.py --apply         # also update data/sources.json (see below)
    python3 scripts/check_links.py --report r.md   # also write a Markdown report

What --apply changes in data/sources.json:
  * A link that permanently redirects (301 or 308 at every hop) to a page that loads is replaced
    with its new address, and that entry's last_checked becomes today. Redirects that land on the
    site's home page or that pass through a temporary redirect are only reported, never applied.
  * A link that is clearly dead (404, 410, unknown host, refused connection, bad certificate) gets
    a "link_problems" note on its entry, saying what failed and since when. The note is removed
    once the link works again. Broken sources are never deleted automatically.
  * Sites that refuse automated checks (401, 403, 429) and temporary failures (timeouts, 5xx) are
    only reported: they are usually fine for a person in a browser.

The weekly GitHub Action in .github/workflows/check-links.yml runs this with --apply and opens
a pull request when anything changed.
"""
import argparse
import datetime
import json
import os
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse

SOURCES = Path(__file__).resolve().parent.parent / "data" / "sources.json"
HEADERS = {
    # Many university sites turn away obvious bots, so look like a normal browser but say who we are.
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0 Safari/537.36 college-data-feeds-link-check/2.0",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT = 25
MAX_HOPS = 10
WORKERS = 16
PER_HOST = 2          # at most this many requests at once to one site
RETRY_DELAYS = (5, 20)  # seconds to wait before the 2nd and 3rd try of a temporary failure

DEAD_CODES = {404, 410}
BLOCKED_CODES = {401, 403, 429}
PERMANENT = {301, 308}
REDIRECT = {301, 302, 303, 307, 308}

_host_locks = defaultdict(lambda: threading.BoundedSemaphore(PER_HOST))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def fetch_once(url):
    """Follow redirects by hand. Returns (status, final_url, hops) where hops is a list of codes.
    status is an HTTP code, or a short error name for network failures."""
    hops = []
    for _ in range(MAX_HOPS):
        req = urllib.request.Request(url, headers=HEADERS, method="GET")
        try:
            with _host_locks[urlparse(url).netloc]:
                with _opener.open(req, timeout=TIMEOUT) as r:
                    r.read(1024)
                    return r.status, url, hops
        except urllib.error.HTTPError as e:
            if e.code in REDIRECT and e.headers.get("Location"):
                hops.append(e.code)
                url = urljoin(url, e.headers["Location"])
                continue
            return e.code, url, hops
        except urllib.error.URLError as e:
            reason = e.reason
            if isinstance(reason, socket.gaierror):
                return "unknown-host", url, hops
            if isinstance(reason, ssl.SSLCertVerificationError):
                return "bad-certificate", url, hops
            if isinstance(reason, ConnectionRefusedError):
                return "connection-refused", url, hops
            if isinstance(reason, (TimeoutError, socket.timeout)):
                return "timeout", url, hops
            return type(reason).__name__, url, hops
        except (TimeoutError, socket.timeout):
            return "timeout", url, hops
        except Exception as e:  # connection resets, bad responses
            return type(e).__name__, url, hops
    return "too-many-redirects", url, hops


def classify(url, status, final, hops):
    """Return (kind, detail). kind is ok, moved, home-redirect, broken, blocked or flaky."""
    if isinstance(status, int) and 200 <= status < 300:
        if final == url:
            return "ok", ""
        old, new = urlparse(url), urlparse(final)
        if new.path in ("", "/") and old.path not in ("", "/"):
            return "home-redirect", final
        if not (hops and all(h in PERMANENT for h in hops)):
            return "ok", ""  # temporary redirects (logins, load balancers): leave the link alone
        same_host = old.netloc.removeprefix("www.") == new.netloc.removeprefix("www.")
        https_upgrade = old.scheme == "http" and new.scheme == "https"
        if same_host and not https_upgrade and new.path.startswith(old.path.rstrip("/")):
            return "ok", ""  # e.g. example.edu -> example.edu/home: the short address still works
        return "moved", final
    if status in DEAD_CODES or status in ("unknown-host", "connection-refused", "bad-certificate",
                                          "too-many-redirects"):
        return "broken", str(status)
    if status in BLOCKED_CODES:
        return "blocked", str(status)
    return "flaky", str(status)


def check(url):
    for delay in (0, *RETRY_DELAYS):
        time.sleep(delay)
        status, final, hops = fetch_once(url)
        kind, detail = classify(url, status, final, hops)
        if kind != "flaky" and status not in ("unknown-host", "connection-refused"):
            break
    return kind, detail


def links(sources):
    for s in sources:
        yield s, "url", s["url"]
        if s["access"].get("api_docs"):
            yield s, "api_docs", s["access"]["api_docs"]


def set_link(s, field, value):
    if field == "url":
        s["url"] = value
    else:
        s["access"][field] = value


def report_markdown(results, applied, today):
    by_kind = defaultdict(list)
    for s, field, url, kind, detail in results:
        by_kind[kind].append((s, field, url, detail))
    total = len(results)
    ok = len(by_kind["ok"])
    lines = [f"## Link check, {today}", "",
             f"Checked {total} links on {len(set(r[0]['id'] for r in results))} sources: "
             f"{ok} fine, {len(by_kind['moved'])} moved, {len(by_kind['broken'])} broken, "
             f"{len(by_kind['home-redirect'])} now go to a home page, "
             f"{len(by_kind['blocked'])} refused the checker, {len(by_kind['flaky'])} timed out or errored.", ""]
    sections = [
        ("moved", "Moved permanently" + (" (updated in this pull request)" if applied else ""),
         lambda u, d: f"{u} → {d}"),
        ("broken", "Broken (needs a person: find the new address or drop the source)",
         lambda u, d: f"{u} ({d})"),
        ("home-redirect", "Now redirect to the site's home page (the page was probably removed)",
         lambda u, d: f"{u} → {d}"),
        ("flaky", "Timed out or server error (usually temporary; check again next week)",
         lambda u, d: f"{u} ({d})"),
        ("blocked", "Refused the automated check (usually fine in a browser)",
         lambda u, d: f"{u} ({d})"),
    ]
    for kind, title, fmt in sections:
        rows = by_kind[kind]
        if not rows:
            continue
        lines += [f"### {title}: {len(rows)}", ""]
        lines += [f"- `{s['id']}` {field}: {fmt(url, d)}" for s, field, url, d in
                  sorted(rows, key=lambda r: r[0]["id"])]
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="update data/sources.json")
    ap.add_argument("--report", help="write a Markdown report to this file")
    ap.add_argument("--sources", default=str(SOURCES), help=argparse.SUPPRESS)
    args = ap.parse_args()

    path = Path(args.sources)
    sources = json.loads(path.read_text(encoding="utf-8"))
    todo = list(links(sources))
    today = datetime.date.today().isoformat()

    with ThreadPoolExecutor(WORKERS) as pool:
        outcomes = list(pool.map(lambda t: check(t[2]), todo))
    results = [(s, field, url, kind, detail) for (s, field, url), (kind, detail) in zip(todo, outcomes)]

    for s, field, url, kind, detail in results:
        if kind != "ok":
            print(f"{kind.upper():14} {s['id']} {field}: {url}" + (f"  {detail}" if detail else ""))

    changed = False
    if args.apply:
        problems = defaultdict(dict)  # id -> field -> note
        for s, field, url, kind, detail in results:
            if kind == "moved":
                set_link(s, field, detail)
                s["last_checked"] = today
                changed = True
            elif kind == "broken":
                old = s.get("link_problems", {}).get(field, {})
                since = old.get("since", today) if old.get("url") == url else today
                problems[s["id"]][field] = {"url": url, "error": detail, "since": since}
            elif kind in ("flaky", "blocked") and field in s.get("link_problems", {}):
                # Can't tell right now: keep the earlier note rather than clear it.
                problems[s["id"]][field] = s["link_problems"][field]
        for s in sources:
            new = problems.get(s["id"])
            if new != s.get("link_problems"):
                changed = True
                if new:
                    s["link_problems"] = new
                else:
                    s.pop("link_problems", None)
        if changed:
            path.write_text(json.dumps(sources, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    report = report_markdown(results, args.apply, today)
    if args.report:
        Path(args.report).write_text(report + "\n", encoding="utf-8")
    broken = sum(1 for r in results if r[3] == "broken")
    if os.environ.get("GITHUB_ACTIONS"):
        # Annotations show on the run and pull request pages without opening the logs.
        print(f"::notice title=Link check::{report.splitlines()[2]}")
        for s, field, url, kind, detail in results:
            if kind in ("broken", "home-redirect", "moved"):
                print(f"::warning title={kind} link::{s['id']} {field}: {url} ({detail})")
    print(f"Done: {len(results)} links, {broken} broken." + (" sources.json updated." if changed else ""))
    sys.exit(1 if broken and not args.apply else 0)


if __name__ == "__main__":
    main()
