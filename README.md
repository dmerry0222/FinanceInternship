# Finance internships

A single filterable table of finance internships posted to Suffolk's Handshake, for Suffolk finance students. Static site (Vite + React), built for GitHub Pages.

## Refresh the list

The list is a file, `public/internships.json`, built by a script that reads Handshake and writes the file. The site never calls Handshake and holds no key.

1. Put `HANDSHAKE_API_KEY=...` in `.env` (see `.env.example`). `.env` is git-ignored.
2. `python scripts/refresh_jobs.py` pulls all postings (a few minutes), keeps the internships that look like finance, and rewrites the file. `--reuse` rebuilds from the last pull without calling the API. `--env PATH` reads the key from another `.env`.
3. Commit `public/internships.json` and push. The workflow in `.github/workflows/deploy.yml` publishes the site.

## Run locally

```
npm install
npm run dev
```

## Deadlines and descriptions

The Handshake API returns neither. Suffolk's Handshake RSS feeds do, but each feed holds only about 200 items. Put the feed URLs in `.env` as `HANDSHAKE_FEED_URLS` (comma-separated; each URL carries a private token, so never commit them).

Each refresh adds the feed items to `data/feed_archive.json`, keyed by Handshake job id (the id is in each item's `guid`). A posting keeps its description and deadline after it drops out of the feed. The archive is git-ignored, so keep the folder, and refresh often: a posting that enters and leaves a feed between two refreshes is never captured. By default the data file carries the deadline and only the first 400 characters of each description, and the full text stays in the archive. Add `--full-descriptions` to put the whole text in the data file so the Description popup shows all of it. Do that only for a private site: the text belongs to the employers.

## What the data has and does not have

Has: title, employer, start date, posted date, location, work mode, pay (when disclosed), the employer's apply link (when one is listed), a Handshake link (`https://app.joinhandshake.com/edu/jobs/{id}`), and, for postings that have passed through a feed, a deadline and description excerpt.

Does not have: a deadline or description for postings the feeds have never carried. Those cells say "See Handshake".

## How "finance" is decided

Rules are in `scripts/refresh_jobs.py` (`AREAS`, `FINANCE_INDUSTRY`, `NOT_FINANCE_TITLE`).

- **Finance role:** the title matches a finance area (investment banking, accounting and audit, and so on).
- **Finance employer:** the employer is in a finance industry and the title is not clearly another field.

The Match and Area columns show which rule fired, so the rules can be tuned.

## Before making the repository public

The page lists employer postings only, no student data. Handshake links require a Suffolk sign-in. Check with Handshake or the university that publishing a list of postings is acceptable, or keep the repository private and use GitHub Pages access control.
