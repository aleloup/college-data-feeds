"""Validate data/sources.json, then write data/sources.csv, site/index.html and the public website.

Run from the repository root:  python3 scripts/build.py
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_site  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "data" / "sources.json"
CSV_OUT = ROOT / "data" / "sources.csv"
TEMPLATE = ROOT / "site" / "template.html"
HTML_OUT = ROOT / "site" / "index.html"

REQUIRED = ["id", "name", "institution", "category", "tags", "summary", "contents",
            "use_cases", "access", "update_frequency", "coverage", "license", "url", "last_checked"]
REQUIRED_ACCESS = ["type", "auth", "formats"]
ACCESS_TYPES = {"API", "Download", "API + Download"}


def validate(sources):
    errors, seen = [], set()
    for i, s in enumerate(sources):
        label = s.get("id", f"entry {i}")
        for f in REQUIRED:
            if not s.get(f):
                errors.append(f"{label}: missing {f}")
        for f in REQUIRED_ACCESS:
            if not s.get("access", {}).get(f):
                errors.append(f"{label}: missing access.{f}")
        if s.get("access", {}).get("type") not in ACCESS_TYPES:
            errors.append(f"{label}: access.type must be one of {sorted(ACCESS_TYPES)}")
        if not str(s.get("url", "")).startswith(("http://", "https://")):
            errors.append(f"{label}: url must start with http:// or https://")
        if label in seen:
            errors.append(f"{label}: duplicate id")
        seen.add(label)
    return errors


def main():
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))
    errors = validate(sources)
    if errors:
        print("\n".join(errors))
        sys.exit(1)
    sources.sort(key=lambda s: (s["category"], s["name"]))

    with CSV_OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "institution", "category", "tags", "summary", "contents", "use_cases",
                    "access_type", "auth", "formats", "api_docs", "update_frequency", "coverage",
                    "license", "url", "notes", "last_checked"])
        for s in sources:
            a = s["access"]
            w.writerow([s["id"], s["name"], s["institution"], s["category"], "; ".join(s["tags"]),
                        s["summary"], s["contents"], "; ".join(s["use_cases"]), a["type"], a["auth"],
                        "; ".join(a["formats"]), a.get("api_docs", ""), s["update_frequency"],
                        s["coverage"], s["license"], s["url"], s.get("notes", ""), s["last_checked"]])

    data = json.dumps(sources, ensure_ascii=False).replace("</", "<\\/")
    standalone = TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/[]", data)
    for marker in ("<!--HEAD-->", "<!--STATIC-->", "<!--NOSCRIPT-->", "<!--DOWNLOADS-->"):
        standalone = standalone.replace(marker, "")
    HTML_OUT.write_text(standalone, encoding="utf-8")
    pages = build_site.build(sources, CSV_OUT)
    print(f"OK: {len(sources)} sources -> {CSV_OUT.name}, {HTML_OUT.relative_to(ROOT)}, "
          f"{build_site.OUT.relative_to(ROOT)}/ ({pages} pages)")


if __name__ == "__main__":
    main()
