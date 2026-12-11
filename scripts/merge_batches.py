"""Fold data/batches/*.json into data/sources.json, skipping duplicates.

Run from the repository root:  python3 scripts/merge_batches.py
A batch entry is a duplicate if its id or its normalized url already exists.
Merged batch files are deleted afterwards. Run scripts/build.py next.
"""
import json
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "data" / "sources.json"
BATCHES = ROOT / "data" / "batches"


def norm(url):
    p = urlparse(url.strip().lower())
    host = p.netloc.removeprefix("www.")
    return host + p.path.rstrip("/")


def main():
    data = json.loads(SOURCES.read_text(encoding="utf-8"))
    ids = {s["id"] for s in data}
    urls = {norm(s["url"]): s["id"] for s in data}
    files = sorted(BATCHES.glob("*.json"))
    for f in files:
        added = 0
        for s in json.loads(f.read_text(encoding="utf-8")):
            key = norm(s.get("url", ""))
            if s["id"] in ids:
                print(f"skip {f.name}: id {s['id']} already present")
            elif key in urls:
                print(f"skip {f.name}: {s['id']} has the same url as {urls[key]}")
            else:
                data.append(s)
                ids.add(s["id"])
                urls[key] = s["id"]
                added += 1
        print(f"{f.name}: added {added}")
    SOURCES.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for f in files:
        f.unlink()
    print(f"total {len(data)}")


if __name__ == "__main__":
    main()
