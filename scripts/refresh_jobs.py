"""
refresh_jobs.py

Pulls Suffolk's Handshake postings (read-only), keeps the internships that look like finance,
and writes public/internships.json for the page to load.

Usage:
    python scripts/refresh_jobs.py                 # pull from Handshake, then build the file
    python scripts/refresh_jobs.py --reuse         # rebuild from the last pull (scripts/_raw), no API calls
    python scripts/refresh_jobs.py --env PATH      # read HANDSHAKE_API_KEY from another .env file

The key comes from HANDSHAKE_API_KEY (environment or .env). It is never printed or written to the output.
The output holds employer postings only. No student data is read or written.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "scripts" / "_raw"
OUT = ROOT / "public" / "internships.json"

BASE = "https://app.joinhandshake.com/api/v1/external"
HANDSHAKE_JOB_URL = "https://app.joinhandshake.com/edu/jobs/{id}"
PAGE_SIZE = 500


# ---------------------------------------------------------------- Handshake client

def load_env(env_path):
    """Reads HANDSHAKE_API_KEY and HANDSHAKE_FEED_URLS from the environment, then .env, then --env PATH."""
    for p in [ROOT / ".env"] + ([Path(env_path)] if env_path else []):
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                m = re.match(r"\s*(HANDSHAKE_API_KEY|HANDSHAKE_FEED_URLS)\s*=\s*(.*)\s*$", line)
                if m:
                    os.environ.setdefault(m.group(1), m.group(2).strip().strip('"').strip("'"))


def load_key():
    key = os.environ.get("HANDSHAKE_API_KEY")
    if not key:
        sys.exit("HANDSHAKE_API_KEY is missing (set it in .env or pass --env PATH).")
    return key


def get(session, key, url, params, label):
    headers = {"Authorization": f'Token token="{key}"', "Accept": "application/json"}
    for attempt in range(5):
        try:
            resp = session.get(url, headers=headers, params=params, timeout=60)
        except requests.RequestException as exc:
            if attempt == 4:
                sys.exit(f"{label}: network error {type(exc).__name__}")
            time.sleep(2 ** attempt)
            continue
        if resp.status_code == 202:
            time.sleep(min(int(resp.headers.get("Retry-After", 5)), 60))
            continue
        if resp.status_code in (429, 500, 502, 503, 504):
            time.sleep(2 ** attempt)
            continue
        if resp.status_code != 200:
            sys.exit(f"{label}: HTTP {resp.status_code}")
        return resp.json()
    sys.exit(f"{label}: gave up after 5 attempts")


def fetch_all(key, resource, updated_since=None):
    session = requests.Session()
    params = {"page_size": PAGE_SIZE}
    if updated_since:
        params["updated_since"] = updated_since
    n = 0
    while True:
        body = get(session, key, f"{BASE}/{resource}", params, resource)
        for rec in body.get("data", []):
            yield rec
            n += 1
        print(f"  {resource}: {n}", flush=True)
        cursor = (body.get("meta") or {}).get("next_cursor")
        if not cursor:
            return
        params["page_cursor"] = cursor


def pull(key, months):
    """Postings created in the last `months` months. The API cannot filter by created date, but a posting
    created in the window was also updated in it, so `updated_since` returns all of them (and some older ones,
    dropped here by created_at). Employers cannot be fetched by id, so they are read until every one needed is found."""
    RAW.mkdir(parents=True, exist_ok=True)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=round(months * 30.44))).date().isoformat()
    print(f"cutoff: postings created on or after {cutoff}", flush=True)
    print("industries", flush=True)
    industries = list(fetch_all(key, "industries"))
    print("jobs", flush=True)
    jobs = [j for j in fetch_all(key, "jobs", updated_since=cutoff)
            if (j.get("created_at") or "")[:10] >= cutoff and is_internship(j)]
    print(f"kept {len(jobs)} internships", flush=True)
    print("employers (stops once all are found)", flush=True)
    wanted = {str(j["employer_id"]) for j in jobs}
    employers = []
    for e in fetch_all(key, "employers"):
        if str(e["id"]) in wanted:
            employers.append(e)
            if len(employers) == len(wanted):
                break
    for name, data in (("industries", industries), ("jobs", jobs), ("employers", employers)):
        (RAW / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    return industries, jobs, employers


def reuse():
    try:
        return [json.loads((RAW / f"{n}.json").read_text(encoding="utf-8")) for n in ("industries", "jobs", "employers")]
    except FileNotFoundError:
        sys.exit("No saved pull in scripts/_raw. Run without --reuse first.")


# ---------------------------------------------------------------- RSS feeds: descriptions and deadlines
#
# The API has neither. Suffolk's Handshake RSS feeds do (the job id is in each item's guid), but each feed
# holds only about 200 items. Every refresh therefore adds the feed items to a local archive keyed by job id,
# so a posting keeps its description and deadline after it drops out of the feed. The archive is git-ignored.

ARCHIVE = ROOT / "data" / "feed_archive.json"
EXCERPT_CHARS = 400


def clean_description(text, employer):
    text = (text or "").replace("�", " ").replace("\r", "")
    text = re.sub(r"^\s*Employer:[^\n]*\n", "", text)
    text = re.sub(r"^\s*Expires:[^\n]*\n", "", text)
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def excerpt(text):
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= EXCERPT_CHARS:
        return flat
    cut = flat[:EXCERPT_CHARS].rsplit(" ", 1)[0]
    return cut.rstrip(",;:.") + "…"


def iso_from_us(mdy):
    try:
        return datetime.strptime(mdy, "%m/%d/%Y").date().isoformat()
    except (TypeError, ValueError):
        return ""


def update_archive():
    """Fetch every feed in HANDSHAKE_FEED_URLS and merge new and changed items into the archive."""
    import xml.etree.ElementTree as ET
    urls = [u.strip() for u in os.environ.get("HANDSHAKE_FEED_URLS", "").split(",") if u.strip()]
    archive = json.loads(ARCHIVE.read_text(encoding="utf-8")) if ARCHIVE.exists() else {}
    today = datetime.now(timezone.utc).date().isoformat()
    if not urls:
        print("no HANDSHAKE_FEED_URLS set; using the archive as it is", flush=True)
    for url in urls:
        label = re.search(r"external_feeds/(\d+)", url)
        label = f"feed {label.group(1)}" if label else "feed"
        try:
            resp = requests.get(url, timeout=60)
            channel = ET.fromstring(resp.content).find("channel")
            items = channel.findall("item")
        except Exception as exc:
            print(f"{label}: could not read ({type(exc).__name__}); skipped", flush=True)
            continue
        if not items:
            note = (channel.findtext("title") or "").strip()
            print(f"{label}: no items{' (' + note + ')' if note else ''}; skipped", flush=True)
            continue
        added = 0
        for it in items:
            jid = (it.findtext("guid") or "").rsplit("/", 1)[-1]
            if not jid.isdigit():
                continue
            raw = it.findtext("description") or ""
            m = re.search(r"Expires:\s*([\d/]+)", raw)
            employer = (re.search(r"Employer:\s*([^\n]*)", raw) or [None, ""])[1].strip()
            parts = [p.strip() for p in employer.split(" - ")]
            if len(parts) == 2 and parts[0].lower() == parts[1].lower():
                employer = parts[0]   # the feed repeats some names: "Voya Financial - Voya Financial"
            rec = archive.get(jid)
            if rec is None:
                rec = archive[jid] = {"first_seen": today, "feeds": []}
                added += 1
            rec["last_seen"] = today
            try:
                rec["posted"] = parsedate_to_datetime(it.findtext("pubDate")).date().isoformat()
            except (TypeError, ValueError):
                rec.setdefault("posted", "")
            rec["title"] = (it.findtext("title") or "").strip() or rec.get("title", "")
            rec["employer"] = employer or rec.get("employer", "")
            rec["description"] = clean_description(raw, employer) or rec.get("description", "")
            if m:
                rec["expires"] = iso_from_us(m.group(1)) or rec.get("expires", "")
            rec.setdefault("expires", "")
            if label not in rec["feeds"]:
                rec["feeds"].append(label)
        print(f"{label}: {len(items)} items, {added} new", flush=True)
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVE.write_text(json.dumps(archive), encoding="utf-8")
    print(f"archive holds {len(archive)} postings", flush=True)
    return archive


# ---------------------------------------------------------------- what counts as an internship / finance

INTERN_TITLE = re.compile(r"\bintern(ship)?s?\b|\bco-?op\b", re.I)   # \b keeps "Internal Audit" out


def is_internship(j):
    return j.get("type") in ("Internship", "Cooperative Education") or bool(INTERN_TITLE.search(j.get("title") or ""))


# Ordered: the first area whose pattern matches the title wins.
AREAS = [
    ("Investment banking", r"investment bank|\bibd\b|m&a|mergers|capital markets|leveraged|restructuring|advisory analyst|corporate finance"),
    ("Markets and trading", r"\btrad(ing|er)\b|sales (&|and) trading|equity research|securities|\bmarkets\b|derivatives|fixed income|quantitative|\bquant\b"),
    ("Asset and wealth management", r"asset management|wealth|portfolio|private equity|venture|investment (analyst|management|operations|research)|\bfunds?\b|hedge|real estate (finance|invest)|private (credit|wealth)"),
    ("Accounting and audit", r"account(ing|ant)|\baudit|\btax\b|assurance|\bcpa\b|bookkeep|payroll|forensic"),
    ("Corporate finance", r"financial analyst|\bfp&a\b|\bfp&amp;a\b|treasury|corporate finance|\bfinance\b|financial planning|controller|budget|financial reporting|\bfinancial\b"),
    ("Banking and lending", r"\bbank(ing|er)?\b|\bcredit\b|lending|\bloan|mortgage|underwrit|branch|commercial real estate"),
    ("Risk and compliance", r"\brisk\b|compliance|\baml\b|anti-money|regulatory|fraud|financial crime|\bkyc\b"),
    ("Insurance and actuarial", r"insurance|actuar|claims"),
    ("Financial advising", r"financial (advis|represent|consult|services|planning)|advisor|wealth advis"),
]
AREA_RE = [(name, re.compile(p, re.I)) for name, p in AREAS]

# Industries that make an employer a "finance employer".
FINANCE_INDUSTRY = re.compile(r"financ|bank|account|insurance|invest|capital|securit|wealth|fintech|real estate", re.I)
# A finance employer's internship is left out when the title is plainly another field.
NOT_FINANCE_TITLE = re.compile(
    r"software|engineer|developer|data scien|devops|cyber|\bit\b|information tech|network|machine learning|\bai\b|ux\b|design|"
    r"marketing|social media|communications|\bpr\b|human resources|\bhr\b|recruit|talent|legal|paralegal|law\b|"
    r"nurs|clinical|health|pharm|lab\b|biolog|chemi|mechanic|electric|civil|construction|facilities|"
    r"teach|education|tutor|camp|athletic|coach|retail|store|barista|server|cook|kitchen|"
    r"journalis|video|photograph|editor|writer|content|creative|graphic|broadcast|"
    r"supply chain|logistics|warehouse|manufactur|production|operations technician",
    re.I)


def classify(job, industry_names):
    title = job.get("title") or ""
    area = next((n for n, rx in AREA_RE if rx.search(title)), None)
    title_hit = area is not None
    employer_hit = bool(industry_names and FINANCE_INDUSTRY.search(industry_names))
    if title_hit and NOT_FINANCE_TITLE.search(title) and not employer_hit:
        title_hit = False   # "Marketing Analyst Intern" and the like at a non-finance employer
    if title_hit:
        return area, "Finance role"
    if employer_hit and not NOT_FINANCE_TITLE.search(title):
        return "Other, at a finance employer", "Finance employer"
    return None, None


# ---------------------------------------------------------------- build

def parse_start(text):
    if not text:
        return None
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(text)[:12].strip().rstrip(","), fmt).date()
        except ValueError:
            continue
    m = re.search(r"([A-Z][a-z]{2,8})\s+(\d{1,2}),\s+(\d{4})", str(text))
    if m:
        try:
            return datetime.strptime(" ".join(m.groups()), "%b %d %Y").date() if len(m.group(1)) == 3 else datetime.strptime(" ".join(m.groups()), "%B %d %Y").date()
        except ValueError:
            return None
    return None


def start_term(d):
    if not d:
        return ""
    season = "Spring" if d.month <= 4 else "Summer" if d.month <= 8 else "Fall"
    return f"{season} {d.year}"


def work_mode(j):
    if str(j.get("remote")).lower() == "true":
        return "Remote"
    if str(j.get("hybrid")).lower() == "true":
        return "Hybrid"
    return "On site"


def num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def build(industries, jobs, employers, archive):
    ind = {str(i["id"]): i["name"] for i in industries}
    emp = {str(e["id"]): e for e in employers}
    rows = []
    for j in jobs:
        if str(j.get("archived")).lower() == "true":
            continue
        e = emp.get(str(j["employer_id"]), {})
        ind_name = ind.get(str(e.get("industry_id")), "")
        area, fit = classify(j, ind_name)
        feed = archive.get(str(j["id"]))
        if not area and feed:
            area, fit = "Other finance", "Suffolk finance feed"   # staff put it in a finance feed
        if not area:
            continue
        start = parse_start(j.get("start_date_time"))
        place = ", ".join(x for x in (e.get("city"), e.get("state") if e.get("country") in ("United States", "", None) else e.get("country")) if x)
        pay_min, pay_max = num(j.get("min_salary")), num(j.get("max_salary"))
        rows.append({
            "id": str(j["id"]),
            "title": j.get("title") or "",
            "employer": e.get("name") or "",
            "industry": ind_name,
            "area": area,
            "fit": fit,
            "location": place,
            "mode": work_mode(j),
            "start": start.isoformat() if start else "",
            "term": start_term(start),
            "posted": (j.get("created_at") or "")[:10],
            "updated": (j.get("updated_at") or "")[:10],
            "pay_min": pay_min,
            "pay_max": pay_max,
            "pay_per": j.get("pay_schedule") or "",
            "employment": j.get("employment_type") or "",
            "expires": (feed or {}).get("expires", ""),
            "about": excerpt((feed or {}).get("description", "")),
            "description": (feed or {}).get("description", ""),
            "apply_url": j.get("external_url") or "",
            "handshake_url": HANDSHAKE_JOB_URL.format(id=j["id"]),
        })
    rows.sort(key=lambda r: r["posted"], reverse=True)
    return rows


TERM_IN_TITLE = re.compile(r"\b(spring|summer|fall|winter)\b\D{0,12}?(20\d\d)|\b(20\d\d)\s+(spring|summer|fall|winter)\b", re.I)


def build_from_archive(archive):
    """Quick build from the RSS archive alone (no API pull). Fills title, employer, posted date, deadline,
    description and the Handshake link. Location, pay, start date and employer apply link stay blank."""
    rows = []
    for jid, a in archive.items():
        title = a.get("title") or ""
        if not is_internship({"title": title}):
            continue
        area, fit = classify({"title": title}, "")
        if not area:
            continue   # without the employer's industry (an API field), a feed item must have a finance title
        m = TERM_IN_TITLE.search(title)
        term = f"{(m.group(1) or m.group(4)).capitalize()} {m.group(2) or m.group(3)}" if m else ""
        employer = a.get("employer", "")
        if not employer:   # feed 10227 has no Employer line; the title often ends "... at Employer"
            at = re.search(r"\sat\s+([^,]+)$", title)
            employer = at.group(1).strip() if at else ""
        rows.append({
            "id": jid, "title": title, "employer": employer, "industry": "", "area": area, "fit": fit,
            "location": "", "mode": "", "start": "", "term": term, "posted": a.get("posted", ""), "updated": a.get("last_seen", ""),
            "pay_min": None, "pay_max": None, "pay_per": "", "employment": "",
            "expires": a.get("expires", ""), "about": excerpt(a.get("description", "")),
            "description": a.get("description", ""),
            "apply_url": "", "handshake_url": HANDSHAKE_JOB_URL.format(id=jid),
        })
    rows.sort(key=lambda r: r["posted"], reverse=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feeds-only", action="store_true", help="build from the RSS archive alone (fast; no API pull)")
    ap.add_argument("--full-descriptions", action="store_true",
                    help="put each posting's full text in the data file (default: the first 400 characters only; use for a private site)")
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--env")
    ap.add_argument("--months", type=float, default=6, help="only postings created in the last N months (default 6)")
    args = ap.parse_args()
    load_env(args.env)
    if args.feeds_only:
        archive = update_archive()
        rows = build_from_archive(archive)
        industries = jobs = employers = None
    else:
        industries, jobs, employers = reuse() if args.reuse else pull(load_key(), args.months)
        archive = update_archive()
        rows = build(industries, jobs, employers, archive)
    if not args.full_descriptions:
        for r in rows:
            r["description"] = ""   # the page falls back to the excerpt; the full text stays in the local archive
    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "count": len(rows), "rows": rows}
    OUT.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    by_fit = {}
    for r in rows:
        by_fit[r["fit"]] = by_fit.get(r["fit"], 0) + 1
    print(f"wrote {OUT} with {len(rows)} postings {by_fit}")
    print(f"with a deadline: {sum(1 for r in rows if r['expires'])}, with a description: {sum(1 for r in rows if r['about'])}")
    ids = {r["id"] for r in rows}
    print(f"archive postings not in the internship list (full-time roles, non-finance, or not in the API pull): {sum(1 for k in archive if k not in ids)}")


if __name__ == "__main__":
    main()
