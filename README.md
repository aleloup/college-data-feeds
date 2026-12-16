# College Data Feeds

A catalog of free data feeds and APIs published by universities, sorted by topic. Each entry says what the data contains, how you can use it, and how to get it (API or download, sign-up or not, formats, update frequency, license).

## What's here

| Path | What it is |
| --- | --- |
| `data/sources.json` | The catalog. Edit this file; everything else is generated from it. |
| `data/featured.json` | The home page's "start with what you want to do" goals: a title, a one-line blurb, 6 hand-picked source ids, and the topic (or search word) that "See all" opens. |
| `data/sources.csv` | Spreadsheet version, generated. |
| `site/index.html` | Searchable web page with filters, generated. Opens straight from disk. |
| `site/template.html` | The page template. |
| `site/pages.css` | Styles for the per-source and per-topic pages. |
| `public/college-data-feeds/` | The public website, generated: search page, one page per source, one per topic, `sitemap.xml`. |
| `scripts/build_site.py` | Generates `public/`. Called by `build.py`; the site address is set at the top. |
| `scripts/build.py` | Validates the catalog and rebuilds the CSV and page. |
| `scripts/check_links.py` | Checks every link; with `--apply` updates moved links and marks dead ones. |
| `.github/workflows/check-links.yml` | Runs the link check every Monday and opens a pull request with any fixes. |
| `scripts/merge_batches.py` | Folds `data/batches/*.json` into the catalog, skipping duplicate ids and URLs. |
| `scripts/discover_sources.py` | Finds university-run open data repositories in the re3data registry that the catalog lacks. |
| `.github/workflows/discover-sources.yml` | Runs the discovery scan on the 1st of each month. |
| `docs/monthly-source-run.md` | Instructions the monthly Claude run follows to write up candidates. |
| `data/discovery/reviewed.json` | Candidates already looked at, with the decision and reason, so they aren't proposed again. |

## Website

The site is served at **projects.alexleloup.com/college-data-feeds**. The hub in [aleloup/projects](https://github.com/aleloup/projects) copies the whole `public/college-data-feeds/` folder into its own `public/` and serves it. Every link in it starts with `/college-data-feeds/`. To preview locally, run `python3 -m http.server -d public 8000` and open http://localhost:8000/college-data-feeds/.

### Automatic updates to the live site

`.github/workflows/sync-to-hub.yml` runs on every push to `main` that changes the catalog, including merged link-check and new-source pull requests. It rebuilds the site, copies `public/college-data-feeds/` into aleloup/projects, rebuilds the hub's landing page and pushes to the hub's `main`. The hub's own Deploy workflow then publishes it. If nothing changed, it pushes nothing. You can also run it by hand from the Actions tab (Sync to hub > Run workflow).

It needs one repository secret, `HUB_PUSH_TOKEN`: a fine-grained GitHub token with access to **only** aleloup/projects and **Contents: Read and write**. Until it exists, the workflow skips with a warning.

## Add or change a source

1. Edit `data/sources.json` (copy an existing entry as a starting point).
2. Run `python3 scripts/build.py`. It refuses to build if a required field is missing.
3. Optionally run `python3 scripts/check_links.py` to catch dead links.
4. Commit all changed files, including `public/`. Once merged to main, the live site updates by itself (see below).

## Home page goals

The home page offers goals like "Invest and track markets" or "Explore space". Each one opens six hand-picked starter sources, then a button to see the whole topic. To change them, edit `data/featured.json` and rebuild. Picks with a dead link (`link_problems`) are hidden automatically, and an id that no longer exists is skipped with a warning, so the build never breaks over a pick. A goal can be linked directly: `/college-data-feeds/?goal=space`.

## Entry fields

| Field | Meaning |
| --- | --- |
| `id` | Short unique name, lowercase with dashes |
| `name`, `institution` | What it is and who publishes it |
| `category` | One topic: Biology & Genomics, Climate & Environment, Data Repositories, Economics & Trade, Finance & Markets, Health & Medicine, Language & Text, Law & Courts, Machine Learning & Computing, Maps & Geography, Politics & Society, Science & Research, Space & Astronomy |
| `tags` | Free-form labels for search |
| `summary` | One sentence |
| `contents` | What the data is made of: variables, granularity, history |
| `use_cases` | Concrete things you can do with it |
| `access.type` | `API`, `Download`, or `API + Download` |
| `access.auth` | `None`, or what sign-up is needed |
| `access.formats`, `access.api_docs` | File formats and API documentation link |
| `update_frequency`, `coverage`, `license` | How fresh, how wide, what rules |
| `url`, `notes`, `last_checked` | Main link, gotchas, date someone last checked it |
| `link_problems` | Written by the link check only: which link is dead, the error, and since when |

## Link checks

A GitHub Action checks every `url` and `api_docs` link each Monday. Links that moved permanently are updated to the new address. Dead links (404, gone, unknown host) get a `link_problems` note on the source, which clears itself once the link works again; nothing is deleted. Sites that refuse automated checks or time out are only listed in the report. Any change arrives as one pull request named "Weekly link check" for review. The report for every run is on its page in the Actions tab, and you can start a run there with "Run workflow".

One-time setup so the Action can open that pull request: Settings > Actions > General > Workflow permissions > tick "Allow GitHub Actions to create and approve pull requests".

## Finding new sources

Two steps, once a month:

1. **Registry scan (free GitHub Action, 1st of the month).** `scripts/discover_sources.py` reads [re3data](https://www.re3data.org), a registry of about 3,000 research data repositories, keeps the ones run by a university or college that are open and still running, and drops anything already in the catalog or in `data/discovery/reviewed.json`. The result goes to `data/discovery/candidates.json` on the branch `bot/source-candidates`; main is not touched.
2. **Claude write-up (scheduled Claude task, 3rd of the month).** Claude reads the candidates, checks each one, writes full entries for the good ones (contents, use cases, access, license), adds every candidate it looked at to `reviewed.json` with a reason, rebuilds, and opens one pull request, "New sources for <month>". The steps are in `docs/monthly-source-run.md`. Nothing is added until that pull request is merged.

To run the scan by hand: Actions tab > Discover sources > Run workflow.

## Caveats

Most university data is published as downloadable files, not live APIs; the `access.type` field says which. Licenses and sign-up rules change, so confirm on the source before building a product on it. Several sources (for example IHME and Eviction Lab) are free for non-commercial use only.
