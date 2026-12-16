# Monthly source write-up (instructions for the scheduled Claude run)

A scheduled Claude task follows these steps on the 3rd of each month, two days after the
"Discover sources" GitHub Action has scanned re3data. The output is one pull request for Alex
to review. Nothing goes into the catalog until Alex merges it.

## 1. Get the candidates

- Start from the latest `main`.
- Read `data/discovery/candidates.json` from the branch `bot/source-candidates`:
  `git fetch origin bot/source-candidates && git show FETCH_HEAD:data/discovery/candidates.json`.
- If that branch doesn't exist, or its last commit is older than 10 days, stop and report that the
  scan didn't run (Alex can start it from Actions > Discover sources > Run workflow).
- If there are no candidates, stop and report that; open no pull request.

## 2. Check up to 25 candidates, in the order listed

For each one, look at the repository's own site (web search and fetch; the container blocks many
university hosts, so use search results and other pages about it when a fetch is refused). Keep it
only if all of these hold:

- Run by a university or college, or a lab hosted at one (not a government agency, company or
  consortium that only has "university" in its name).
- Free to use: no paid tier needed for the data. Free sign-up is fine; say so in `access.auth`.
- Still running and reachable, with real data someone could download or query today.
- Useful on its own: a dataset, feed, API or archive people would look for. A general
  institutional repository counts only if it's large and well known (the catalog already has
  several under "Data Repositories").
- Not already in `data/sources.json` under another name or address. Search the file for the
  institution and key words, not just the URL.

## 3. Write entries for the ones that pass

Put them in `data/batches/discovered-YYYY-MM.json` as a JSON list, in the same shape as
`data/sources.json` (see "Entry fields" in the README). Every field is written from what you
checked, not copied from re3data:

- `id`: short, lowercase, hyphenated, unique.
- `category`: one of the existing categories in `data/sources.json`. Don't invent new ones.
- `summary`: one sentence on what it is and why someone would want it.
- `contents`: what the data actually contains (variables, time span, size, granularity).
- `use_cases`: 2 to 4 concrete things a person could build or study with it.
- `access`: `type` is `API`, `Download` or `API + Download`; `auth`, `formats`, `api_docs` if any.
- `update_frequency`, `coverage`, `license`, `url`, `notes` (gotchas), `last_checked` = today.

## 4. Record every decision

Add every candidate you looked at, kept or not, to `data/discovery/reviewed.json`, keyed by its
`re3data_id`:

```json
"r3d100010000": {"name": "Example Archive", "decision": "added", "id": "example-archive", "reason": "", "date": "2027-01-03"}
```

`decision` is `added` or `skipped`; for `skipped`, give a short `reason` (for example "paid
subscription", "government agency", "already listed as icpsr", "site offline"). The scan never
proposes a reviewed candidate again, so only skip for lasting reasons. If a site was only
temporarily down, leave it out of `reviewed.json` so it comes back next month.

## 5. Build and open the pull request

1. `python3 scripts/merge_batches.py` then `python3 scripts/build.py` (it must pass).
2. Commit on a new branch `bot/new-sources-YYYY-MM` and push.
3. Open one pull request to `main` titled "New sources for <Month YYYY>". In the body: how many
   candidates were checked, a table of the added sources (name, institution, category, one-line
   summary, link), and a short list of the skipped ones with reasons.
4. Assign it to `aleloup` and request their review.
5. Don't merge it, and don't republish the catalog page. Alex reviews first.
