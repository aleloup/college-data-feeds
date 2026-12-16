"""Find university-run open data repositories in the re3data registry that the catalog lacks.

Run from the repository root:  python3 scripts/discover_sources.py [--limit N]

re3data.org is a free registry of about 3,000 research data repositories. This script:
  1. downloads the registry's list of repositories,
  2. fetches the full record of each one it hasn't seen before (records are cached in
     data/discovery/re3data_cache.json so later runs only fetch new ones),
  3. keeps repositories that are run by a university or college, are open to the public, and
     are still running,
  4. drops anything already in data/sources.json (same site or same name) or already reviewed
     and turned down (data/discovery/reviewed.json),
  5. writes what's left to data/discovery/candidates.json, most promising first.

It does not add anything to the catalog. The monthly Claude run reads candidates.json, checks
each candidate, writes full entries for the good ones and opens a pull request.
The monthly GitHub Action in .github/workflows/discover-sources.yml runs this.
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "data" / "sources.json"
DIR = ROOT / "data" / "discovery"
CACHE = DIR / "re3data_cache.json"
REVIEWED = DIR / "reviewed.json"
CANDIDATES = DIR / "candidates.json"

API = os.environ.get("RE3DATA_API", "https://www.re3data.org/api/v1")  # override for tests
HEADERS = {"User-Agent": "college-data-feeds-discovery/1.0 (+https://github.com/aleloup/college-data-feeds)",
           "Accept": "application/xml"}
WORKERS = 4

ACADEMIC = re.compile(
    r"universit|college|\bcollège|hochschule|école|escuela|institute of technology|polytechni|"
    r"\bETH\b|\bEPFL\b|\bMIT\b|caltech|school of|faculty of|academia sinica|"
    r"\bUC\s|\bUCLA\b|\bUCL\b|\bKU Leuven\b|\bTU\s|\bTU[A-Z]?\b|\bLMU\b",
    re.IGNORECASE)
# Names that contain "university" but are consortia or labs outside any one university.
NOT_ACADEMIC = re.compile(
    r"university corporation for atmospheric|universities space research|universities research association|"
    r"association of universities|universities allied for",
    re.IGNORECASE)
# Hosts shared by many unrelated projects: never treat a match on these as "already in the catalog".
SHARED_HOSTS = {"github.com", "zenodo.org", "doi.org", "figshare.com", "osf.io", "dataverse.org",
                "sites.google.com", "drive.google.com", "data.mendeley.com", "gitlab.com"}


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def texts(el, name):
    return [(e.text or "").strip() for e in el.iter() if local(e.tag) == name and (e.text or "").strip()]


def list_ids():
    root = ET.fromstring(get(f"{API}/repositories"))
    out = {}
    for repo in root.iter():
        if local(repo.tag) != "repository":
            continue
        rid = next(iter(texts(repo, "id")), None)
        if rid:
            out[rid] = next(iter(texts(repo, "name")), "")
    return out


def parse_record(xml_bytes):
    root = ET.fromstring(xml_bytes)
    institutions = []
    for inst in root.iter():
        if local(inst.tag) == "institution":
            institutions.append({
                "name": next(iter(texts(inst, "institutionname")), ""),
                "country": next(iter(texts(inst, "institutioncountry")), ""),
                "type": next(iter(texts(inst, "institutiontype")), ""),
                "roles": [r.lower() for r in texts(inst, "responsibilitytype")],
            })
    apis = [{"type": e.get("apiType") or e.get("apitype") or "", "url": (e.text or "").strip()}
            for e in root.iter() if local(e.tag) == "api"]
    return {
        "name": next(iter(texts(root, "repositoryname")), ""),
        "url": next(iter(texts(root, "repositoryurl")), ""),
        "description": next(iter(texts(root, "description")), ""),
        "subjects": texts(root, "subject"),
        "keywords": texts(root, "keyword"),
        "languages": texts(root, "repositorylanguage"),
        "start_date": next(iter(texts(root, "startdate")), ""),
        "end_date": next(iter(texts(root, "enddate")), ""),
        "database_access": texts(root, "databaseaccesstype"),
        "data_access": texts(root, "dataaccesstype"),
        "institutions": institutions,
        "apis": [a for a in apis if a["url"]],
    }


def host(url):
    h = urlparse(url if "://" in url else "https://" + url).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def site_key(url):
    """What counts as "the same site". Usually the host, but on shared hosts (Dataverse
    installations, GitHub and the like) one host carries many collections, so add the path."""
    h = host(url)
    if h in SHARED_HOSTS or "dataverse" in h:
        path = urlparse(url if "://" in url else "https://" + url).path.strip("/").lower()
        return h + "/" + path if path else h
    return h


def runs_it(inst):
    """True if the institution looks academic and does more than fund the repository."""
    if not ACADEMIC.search(inst["name"]) or NOT_ACADEMIC.search(inst["name"]):
        return False
    roles = inst.get("roles") or []
    return not roles or any(r != "funding" for r in roles)


def norm(name):
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def is_candidate(rec, today):
    if not rec.get("url") or not rec.get("name"):
        return False
    if not any(runs_it(i) for i in rec["institutions"]):
        return False
    if rec["database_access"] and "open" not in rec["database_access"]:
        return False
    if rec["data_access"] and "open" not in rec["data_access"]:
        return False
    end = rec.get("end_date", "")
    if end and end[:10] < today:
        return False
    return True


def score(rec):
    s = 0
    if rec["apis"]:
        s += 2
    if any(l.lower().startswith("eng") for l in rec["languages"]):
        s += 2
    if len(rec["description"]) > 200:
        s += 1
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--limit", type=int, default=0, help="fetch at most this many new records (for testing)")
    ap.add_argument("--summary", help="write a Markdown summary to this file")
    args = ap.parse_args()
    today = datetime.date.today().isoformat()
    DIR.mkdir(parents=True, exist_ok=True)

    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    reviewed = json.loads(REVIEWED.read_text(encoding="utf-8")) if REVIEWED.exists() else {}
    catalog = json.loads(SOURCES.read_text(encoding="utf-8"))
    known_sites = {site_key(u) for s in catalog for u in (s["url"], s["access"].get("api_docs") or "") if u}
    known_sites -= SHARED_HOSTS
    known_names = {norm(s["name"]) for s in catalog}

    ids = list_ids()
    print(f"re3data lists {len(ids)} repositories; {len(cache)} already cached.")
    new = [i for i in ids if i not in cache]
    if args.limit:
        new = new[:args.limit]

    def fetch(rid):
        try:
            return rid, parse_record(get(f"{API}/repository/{rid}"))
        except Exception as e:
            print(f"skip {rid}: {type(e).__name__}", file=sys.stderr)
            return rid, None

    with ThreadPoolExecutor(WORKERS) as pool:
        for rid, rec in pool.map(fetch, new):
            if rec is not None:
                rec["fetched"] = today
                cache[rid] = rec
    print(f"Fetched {len(new)} new records.")
    CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    candidates = []
    for rid, rec in cache.items():
        if rid not in ids or rid in reviewed or not is_candidate(rec, today):
            continue
        if site_key(rec["url"]) in known_sites or norm(rec["name"]) in known_names:
            continue
        candidates.append({
            "re3data_id": rid,
            "re3data_page": f"https://www.re3data.org/repository/{rid}",
            "name": rec["name"],
            "url": rec["url"],
            "institutions": [f'{i["name"]} ({i["country"]})' if i["country"] else i["name"]
                             for i in rec["institutions"]],
            "description": rec["description"][:800],
            "subjects": rec["subjects"][:6],
            "keywords": rec["keywords"][:10],
            "apis": rec["apis"],
            "languages": rec["languages"],
            "first_seen": rec.get("fetched", today),
        })
    candidates.sort(key=lambda c: (-score(cache[c["re3data_id"]]), c["first_seen"], c["name"].lower()))
    CANDIDATES.write_text(json.dumps(candidates, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(candidates)} candidates written to {CANDIDATES.relative_to(ROOT)}.")
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::notice title=Discovery::{len(ids)} in registry, {len(new)} fetched, {len(candidates)} candidates")
        for c in candidates[:8]:
            print(f"::notice title=Candidate::{c['name']} | {'; '.join(c['institutions'][:2])} | {c['url']}")

    if args.summary:
        lines = [f"## Source discovery, {today}", "",
                 f"re3data lists {len(ids)} repositories. Fetched {len(new)} new records. "
                 f"{len(candidates)} university-run, open repositories are not in the catalog yet.", ""]
        lines += [f"- {c['name']} ({'; '.join(c['institutions'][:2])}) {c['url']}" for c in candidates[:40]]
        if len(candidates) > 40:
            lines.append(f"- ...and {len(candidates) - 40} more")
        Path(args.summary).write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
