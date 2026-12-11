"""Check every url and api_docs link in data/sources.json.

Run from the repository root:  python3 scripts/check_links.py
Prints one line per link that fails or redirects to a different host. Exits 1 if any fail.
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

SOURCES = Path(__file__).resolve().parent.parent / "data" / "sources.json"
HEADERS = {"User-Agent": "college-data-feeds-link-check/1.0"}


def check(url):
    req = urllib.request.Request(url, headers=HEADERS, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, url
    except Exception as e:  # network errors, timeouts
        return type(e).__name__, url


def main():
    failed = 0
    for s in json.loads(SOURCES.read_text(encoding="utf-8")):
        for label, url in (("url", s["url"]), ("api_docs", s["access"].get("api_docs"))):
            if not url:
                continue
            status, final = check(url)
            if status != 200:
                failed += 1
                print(f"FAIL {status}  {s['id']} {label}: {url}")
            elif urlparse(final).netloc != urlparse(url).netloc:
                print(f"MOVED       {s['id']} {label}: {url} -> {final}")
    print("Done." if not failed else f"{failed} link(s) failed.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
