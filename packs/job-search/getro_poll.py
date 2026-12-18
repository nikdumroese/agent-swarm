#!/usr/bin/env python3
"""Search European VC portfolio job boards (Getro) and harvest ATS boards from them.

This closes the gap the other two pollers leave. `ats_poll.py` only works for companies
already on the target list, and `aggregator_poll.py` searches the whole German job market
including plenty that is nothing like the target profile. Getro sits exactly in between: it
indexes the portfolio companies of ~271 VC networks, which is close to a definition of
"funded B2B startup," and every record carries the company's funding stage and headcount.

The part that compounds: each job's `url` points at the company's **own ATS** (Ashby,
Greenhouse, Lever, ...), not at a Getro page. So this doubles as the cross-company ATS
index that per-company polling otherwise lacks. `--boards` prints the slugs it found that
aren't in `ATS_BOARDS.json` yet, which is how that file grows without anyone guessing.

Verified live 2026-09-17: no auth, no API key. Two things the endpoint requires and one
it ignores:
  - `Accept: application/json` is mandatory; without it you get HTTP 406.
  - An `Origin` header is expected.
  - `hitsPerPage` is ignored. Pages are always 20; paginate with `page`.

Usage:
  python3 getro_poll.py                          # Germany + Europe, role-filtered
  python3 getro_poll.py --where Germany          # one location filter
  python3 getro_poll.py --pages 5                # deeper paging per network
  python3 getro_poll.py --boards <ATS_BOARDS.json>   # ATS slugs not yet on file
"""
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ats_poll import JUNIOR, KEYWORDS  # noqa: E402  one definition of the role scope

API = "https://api.getro.com/api/v2/collections/{nid}/search/jobs"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",  # omit this and the API returns 406
    "Origin": "https://jobs.earlybird.com",
    "User-Agent": "Mozilla/5.0 (job-search agent-swarm getro_poll)",
}

# European networks whose portfolios match the target profile (B2B/SaaS, growth-stage).
# Each id was resolved against the public metadata endpoint to confirm which fund it is.
# More exist: ids are sequential and enumerable, so this list can grow.
NETWORKS = {
    617: "Earlybird", 947: "Speedinvest", 234: "HV Capital", 178: "firstminute",
    248: "byFounders", 228: "Entrepreneur First", 221: "Kindred", 926: "Peak",
    796: "BlueYard", 1126: "Endeit", 1110: "Pale Blue Dot", 919: "Techleap NL",
    400: "Atlantic Bridge", 1287: "2150", 475: "EIFO Denmark", 239: "StartupLab NO",
}

ATS_PATTERNS = [
    (re.compile(r"jobs\.ashbyhq\.com/([^/?#]+)", re.I), "ashby"),
    (re.compile(r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/([^/?#]+)", re.I), "greenhouse"),
    (re.compile(r"jobs\.lever\.co/([^/?#]+)", re.I), "lever"),
    (re.compile(r"([a-z0-9\-]+)\.recruitee\.com", re.I), "recruitee"),
    (re.compile(r"([a-z0-9\-]+)\.jobs\.personio\.(?:de|com)", re.I), "personio"),
    (re.compile(r"apply\.workable\.com/([^/?#]+)", re.I), "workable"),
]


def search(nid: int, where: str, page: int) -> tuple[list[dict], int]:
    body = json.dumps({"page": page, "filters": {"searchable_locations": [where]}}).encode()
    try:
        req = urllib.request.Request(API.format(nid=nid), data=body, method="POST", headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)
    except Exception:
        return [], 0
    res = d.get("results") or {}
    return res.get("jobs") or [], res.get("count") or 0


def collect(wheres: list[str], pages: int) -> list[dict]:
    seen, out = set(), []
    for nid, fund in NETWORKS.items():
        for where in wheres:
            for page in range(pages):
                jobs, count = search(nid, where, page)
                if not jobs:
                    break
                for j in jobs:
                    if j["id"] in seen:
                        continue
                    seen.add(j["id"])
                    org = j.get("organization") or {}
                    ts = j.get("created_at")
                    out.append({
                        "title": j.get("title", ""),
                        "company": org.get("name", ""),
                        "stage": org.get("stage") or "",
                        "head_count": org.get("head_count") or "",
                        "locations": ", ".join(j.get("locations") or []),
                        "seniority": j.get("seniority") or "",
                        "posted": datetime.fromtimestamp(ts, timezone.utc).date().isoformat() if ts else "",
                        "url": j.get("url", ""),
                        "fund": fund,
                    })
                if (page + 1) * 20 >= count:
                    break
    return out


def ats_from_url(url: str):
    for pat, ats in ATS_PATTERNS:
        m = pat.search(url or "")
        if m:
            return ats, m.group(1)
    return None, None


def main():
    a = sys.argv
    wheres = [a[a.index("--where") + 1]] if "--where" in a else ["Germany", "Europe"]
    pages = int(a[a.index("--pages") + 1]) if "--pages" in a else 3
    boards_path = Path(a[a.index("--boards") + 1]) if "--boards" in a else None

    rows = collect(wheres, pages)
    matched = [r for r in rows
               if KEYWORDS.search(r["title"]) and not JUNIOR.search(r["title"])]
    matched.sort(key=lambda r: r["posted"] or "0000", reverse=True)

    print(f"# Getro / VC-portfolio leads ({datetime.now(timezone.utc).date()})")
    print(f"# {len(rows)} jobs across {len(NETWORKS)} European VC networks ({', '.join(wheres)}); "
          f"{len(matched)} match the role scope.")
    print("# Leads, not verified-open. The URL is the company's own ATS, so check it there.\n")
    for r in matched:
        meta = " · ".join(filter(None, [r["stage"], f"headcount band {r['head_count']}" if r["head_count"] else "", r["fund"]]))
        print(f"{r['posted'] or '??????????'}  {r['company']}: {r['title']}")
        print(f"    {r['locations'] or '?'}{f'  [{meta}]' if meta else ''}")
        print(f"    {r['url']}")

    if boards_path:
        known = set()
        if boards_path.exists():
            for b in json.loads(boards_path.read_text())["boards"]:
                if b.get("ats") and b.get("slug"):
                    known.add((b["ats"], b["slug"].lower()))
        found = {}
        for r in rows:  # every job, not just matches: the board is worth knowing regardless
            ats, slug = ats_from_url(r["url"])
            if ats and (ats, slug.lower()) not in known:
                found.setdefault((ats, slug), r["company"])
        print(f"\n# {len(found)} ATS boards seen here that aren't in ATS_BOARDS.json yet.")
        print("# Add the ones whose company fits the profile, then ats_poll.py covers them directly.")
        for (ats, slug), company in sorted(found.items(), key=lambda kv: kv[1].lower()):
            print(f'    {{ "company": "{company}", "ats": "{ats}", "slug": "{slug}", "verified": false }},')


if __name__ == "__main__":
    main()
