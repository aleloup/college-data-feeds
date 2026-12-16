"""Generate the public website from data/sources.json.

Called by scripts/build.py. Writes public/college-data-feeds/:
  index.html                 the searchable catalog (home)
  sources/<id>/index.html    one page per source
  topics/<slug>/index.html   one page per topic
  sitemap.xml, 404.html, sources.json, sources.csv
The site is served at SITE_ORIGIN + BASE_PATH (the projects hub forwards that path here).
"""
import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_ORIGIN = "https://projects.alexleloup.com"
BASE_PATH = "/college-data-feeds"
OUT = ROOT / "public" / BASE_PATH.strip("/")
TEMPLATE = ROOT / "site" / "template.html"
STYLE = ROOT / "site" / "pages.css"
SITE_NAME = "College Data Feeds"
SUGGEST_URL = ("mailto:hello@alexleloup.com?subject=" +
               "Suggest%20a%20source%20for%20College%20Data%20Feeds&body=" +
               "Name%3A%0AUniversity%3A%0ALink%3A%0AWhat%20it%20contains%3A%0A")

e = lambda t: html.escape(str(t or ""), quote=True)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower().replace("&", "and")).strip("-")


def safe_url(u):
    return u if str(u or "").startswith(("http://", "https://")) else "#"


def clip(text, n=155):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rsplit(" ", 1)[0] + "…"


def page(title, description, canonical_path, body, json_ld=None):
    ld = ""
    if json_ld:
        ld = '<script type="application/ld+json">' + json.dumps(json_ld, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{e(SITE_ORIGIN + canonical_path)}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{e(SITE_ORIGIN + canonical_path)}">
<link rel="stylesheet" href="{BASE_PATH}/pages.css">
{ld}
</head>
<body>
<nav class="top"><a href="{BASE_PATH}/">{SITE_NAME}</a><span><a href="{BASE_PATH}/topics/">Topics</a><a href="{e(SUGGEST_URL)}">Suggest a source</a></span></nav>
<main class="page">
{body}
</main>
<footer>Details were checked on the date shown. Licenses and access rules change, so confirm on the source before building on it. Part of <a href="/">Alex Leloup's projects</a>.</footer>
</body>
</html>
"""


def how_to_get(s):
    a = s["access"]
    steps = []
    if re.match(r"^none", a["auth"], re.I):
        steps.append("No account or key is needed.")
    else:
        steps.append(f"Sign-up: {a['auth']}.")
    if "API" in a["type"]:
        steps.append("Query it through its API" + (f" (see the <a href=\"{e(safe_url(a['api_docs']))}\" rel=\"noopener\">API documentation</a>)." if a.get("api_docs") else "."))
    if "Download" in a["type"]:
        steps.append(f"Download files from the <a href=\"{e(safe_url(s['url']))}\" rel=\"noopener\">source page</a> in {e(', '.join(a['formats']))}.")
    elif a.get("formats"):
        steps.append(f"Responses come as {e(', '.join(a['formats']))}.")
    if a.get("api_docs") and "API" not in a["type"]:
        steps.append(f"Programmatic access: <a href=\"{e(safe_url(a['api_docs']))}\" rel=\"noopener\">documentation</a>.")
    return "".join(f"<li>{x if '<a ' in x else e(x)}</li>" for x in steps)


def source_page(s, related):
    a = s["access"]
    path = f"{BASE_PATH}/sources/{s['id']}/"
    cat_path = f"{BASE_PATH}/topics/{slug(s['category'])}/"
    title = f"{s['name']} ({s['institution']}): free data and API guide"
    desc = clip(f"{s['summary']} {a['type']}, {('no sign-up' if re.match(r'^none', a['auth'], re.I) else a['auth'])}. What it contains and how to use it.")
    needs_key = not re.match(r"^none", a["auth"], re.I)
    rel = "".join(f'<li><a href="{BASE_PATH}/sources/{r["id"]}/">{e(r["name"])}</a> <span class="muted">· {e(r["institution"])}</span></li>' for r in related)
    body = f"""<p class="crumbs"><a href="{BASE_PATH}/">All sources</a> › <a href="{cat_path}">{e(s['category'])}</a></p>
<h1>{e(s['name'])}</h1>
<p class="inst">{e(s['institution'])}</p>
<p class="lede">{e(s['summary'])}</p>
<div class="badges"><span class="b">{e(a['type'])}</span><span class="b {'warn' if needs_key else ''}">{e(a['auth']) if needs_key else 'No sign-up'}</span><span class="b">{e(s['update_frequency'])}</span></div>
<p class="actions"><a class="btn" href="{e(safe_url(s['url']))}" rel="noopener">Open the source</a>{f' <a class="btn ghost" href="{e(safe_url(a["api_docs"]))}" rel="noopener">API documentation</a>' if a.get('api_docs') else ''}</p>
<h2>What the data contains</h2>
<p>{e(s['contents'])}</p>
<h2>How you can use it</h2>
<ul>{''.join(f'<li>{e(u)}</li>' for u in s['use_cases'])}</ul>
<h2>How to get it</h2>
<ul>{how_to_get(s)}</ul>
<h2>Details</h2>
<dl>
<dt>Access</dt><dd>{e(a['type'])}</dd>
<dt>Sign-up</dt><dd>{e(a['auth'])}</dd>
<dt>Formats</dt><dd>{e(', '.join(a['formats']))}</dd>
<dt>Updated</dt><dd>{e(s['update_frequency'])}</dd>
<dt>Coverage</dt><dd>{e(s['coverage'])}</dd>
<dt>License</dt><dd>{e(s['license'])}</dd>
{f"<dt>Notes</dt><dd>{e(s['notes'])}</dd>" if s.get('notes') else ''}
<dt>Tags</dt><dd>{e(', '.join(s['tags']))}</dd>
<dt>Last checked</dt><dd>{e(s['last_checked'])}</dd>
</dl>
<h2>More {e(s['category'])} sources</h2>
<ul class="list">{rel}</ul>
<p><a href="{cat_path}">See all {e(s['category'])} sources</a></p>"""
    ld = {
        "@context": "https://schema.org", "@type": "Dataset", "name": s["name"],
        "description": f"{s['summary']} {s['contents']}"[:5000], "url": safe_url(s["url"]),
        "sameAs": safe_url(s["url"]), "keywords": s["tags"] + [s["category"]],
        "creator": {"@type": "Organization", "name": s["institution"]},
        "isAccessibleForFree": True, "license": s["license"],
        "temporalCoverage": s["coverage"] if re.match(r"^\d{4}", s["coverage"]) else None,
        "distribution": [{"@type": "DataDownload", "encodingFormat": f, "contentUrl": safe_url(s["url"])} for f in a["formats"]],
    }
    ld = {k: v for k, v in ld.items() if v is not None}
    return path, page(title, desc, path, body, ld)


def source_li(s):
    return (f'<li><a href="{BASE_PATH}/sources/{s["id"]}/">{e(s["name"])}</a> <span class="muted">· {e(s["institution"])} · {e(s["access"]["type"])}</span>'
            f'<br><span class="small">{e(s["summary"])}</span></li>')


def topic_page(cat, items):
    path = f"{BASE_PATH}/topics/{slug(cat)}/"
    apis = sum("API" in s["access"]["type"] for s in items)
    title = f"Free {cat} data from universities: {len(items)} feeds and APIs"
    desc = clip(f"{len(items)} free {cat.lower()} data sources published by universities, {apis} with an API. What each contains, how to use it and how to get it.")
    body = f"""<p class="crumbs"><a href="{BASE_PATH}/">All sources</a> › <a href="{BASE_PATH}/topics/">Topics</a></p>
<h1>Free {e(cat)} data from universities</h1>
<p class="lede">{len(items)} free sources, {apis} with an API. Open any one for what it contains, how to use it and how to get it.</p>
<ul class="list">{''.join(source_li(s) for s in items)}</ul>"""
    return path, page(title, desc, path, body)


def topics_index(cats):
    path = f"{BASE_PATH}/topics/"
    body = f"""<p class="crumbs"><a href="{BASE_PATH}/">All sources</a></p>
<h1>Browse by topic</h1>
<ul class="list">{''.join(f'<li><a href="{BASE_PATH}/topics/{slug(c)}/">{e(c)}</a> <span class="muted">· {len(v)} sources</span></li>' for c, v in cats.items())}</ul>"""
    return path, page("University data feeds by topic | " + SITE_NAME,
                      "Free university data feeds and APIs grouped by topic, from finance and economics to climate, health and astronomy.", path, body)


def write(rel_path, content):
    f = OUT / rel_path.removeprefix(BASE_PATH).lstrip("/")
    if rel_path.endswith("/"):
        f = f / "index.html"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content, encoding="utf-8")


def build(sources, csv_path):
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    shutil.copy(STYLE, OUT / "pages.css")
    shutil.copy(csv_path, OUT / "sources.csv")
    (OUT / "sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=1), encoding="utf-8")

    cats = {}
    for s in sources:
        cats.setdefault(s["category"], []).append(s)
    cats = dict(sorted(cats.items()))
    urls = [f"{BASE_PATH}/", f"{BASE_PATH}/topics/"]

    for cat, items in cats.items():
        for i, s in enumerate(items):
            related = [items[(i + k) % len(items)] for k in range(1, min(6, len(items)))]
            path, content = source_page(s, related)
            write(path, content)
            urls.append(path)
        path, content = topic_page(cat, items)
        write(path, content)
        urls.append(path)
    path, content = topics_index(cats)
    write(path, content)

    # Home: the searchable catalog, with plain links so search engines can follow them.
    data = json.dumps(sources, ensure_ascii=False).replace("</", "<\\/")
    static = (f'<nav class="topics" aria-label="Topics"><span class="label">Browse</span>' +
              "".join(f'<a href="{BASE_PATH}/topics/{slug(c)}/">{e(c)}</a>' for c in cats) + "</nav>")
    noscript = "<noscript><ul>" + "".join(source_li(s) for s in sources) + "</ul></noscript>"
    home = (TEMPLATE.read_text(encoding="utf-8")
            .replace("/*DATA*/[]", data)
            .replace('/*PAGEBASE*/""', json.dumps(BASE_PATH))
            .replace("<!--HEAD-->", f'<meta name="description" content="{len(sources)} free data feeds and APIs from universities, searchable by topic, with what each contains and how to use it.">\n'
                                    f'<link rel="canonical" href="{SITE_ORIGIN}{BASE_PATH}/">')
            .replace("<!--STATIC-->", static)
            .replace("<!--NOSCRIPT-->", noscript)
            .replace("<!--SUGGEST-->", f'<a href="{e(SUGGEST_URL)}">Suggest a source</a> · <a href="{BASE_PATH}/sources.csv">Download as CSV</a> · <a href="{BASE_PATH}/sources.json">JSON</a> · '))
    (OUT / "index.html").write_text(home, encoding="utf-8")

    (OUT / "404.html").write_text(page("Page not found | " + SITE_NAME, "Page not found.", f"{BASE_PATH}/",
                                       f'<h1>Page not found</h1><p>That source may have moved. <a href="{BASE_PATH}/">Search all sources</a>.</p>'), encoding="utf-8")

    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"<url><loc>{e(SITE_ORIGIN + u)}</loc></url>" for u in urls]
    sm.append("</urlset>")
    (OUT / "sitemap.xml").write_text("\n".join(sm) + "\n", encoding="utf-8")
    return len(urls)
