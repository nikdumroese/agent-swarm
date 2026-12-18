#!/usr/bin/env python3
"""Poll target companies' real ATS job boards and emit a digest of live openings.

Why this exists: `scout` was sourcing via keyword web search, and three consecutive
sweeps found that a large share of promising-looking search hits were already closed
(410 Gone, or simply absent from the company's own board). Search indexes lag; an ATS
feed does not. A posting's presence in these feeds is itself the proof it is open, so
nothing here needs a separate liveness check.

This does no judging. It fetches, filters on title keywords, and prints. Deciding
whether a posting fits the criteria stays `screener`'s job, and deciding what to file
stays `scout`'s.

Usage:
  python3 ats_poll.py --boards <path/to/ATS_BOARDS.json>          # digest of matches
  python3 ats_poll.py --boards <path> --all                       # skip keyword filter
  python3 ats_poll.py --boards <path> --check                     # verify every slug
  python3 ats_poll.py --boards <path> --days 30                   # only recent postings
"""
import json
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (job-search agent-swarm ats_poll)"}

# Deliberately broad. Cheap to over-match here and let screener reject, expensive to
# miss a posting because the company called it something unexpected. PROFILE.md's own
# criteria note says title varies a lot by company.
KEYWORDS = re.compile(
    r"\b(gtm|go.to.market|revenue oper|revops|rev ops|marketing oper|marops|"
    r"sales oper|growth oper|business oper|bizops|ai enablement|enablement|"
    r"marketing automation|lifecycle|crm|demand gen|growth engineer|"
    r"automation|solutions engineer|chief of staff|growth|marketing)\b",
    re.I,
)

# PROFILE.md targets senior/lead scope. These words rule a posting out on their own,
# whatever else the title says, and they are common enough on German boards to swamp
# everything else if left in. Shared with aggregator_poll.py.
JUNIOR = re.compile(
    r"\b(praktikum|praktikant|werkstudent|intern|internship|ausbildung|azubi|"
    r"duales|dual stud|trainee|absolvent|working student|junior)\w*\b",
    re.I,
)

# Personio's XML feed is per-company and rate-limits aggressively when several are
# requested at once (observed: HTTP 429 on 3 concurrent). Everything else tolerated
# 32 threads fine, so the pool is small and Personio is fetched serially.
POOL = 12


def _get(url: str, timeout: int = 20) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=UA), timeout=timeout
        ) as r:
            # 2MB used to be the cap here, which truncated large boards'
            # JSON mid-document and crashed json.loads on the whole poll (not
            # just that one board) — T044, hit on n8n's 2.18MB Ashby feed on
            # nearly every scout activation across several real runs. Scout
            # kept hand-patching a /tmp copy with a bigger cap instead of
            # this being fixed once; 30MB comfortably covers every board
            # size actually seen so far.
            return r.status, r.read(30_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def _iso(v) -> str:
    return (v or "")[:10]


def fetch_ashby(slug: str) -> list[dict]:
    code, body = _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    if code != 200:
        return []
    jobs = []
    for j in json.loads(body).get("jobs", []):
        if not j.get("isListed", True):
            continue
        jobs.append({
            "title": j.get("title", ""),
            "location": j.get("location") or "",
            "remote": bool(j.get("isRemote")),
            "workplace": j.get("workplaceType") or "",
            "posted": _iso(j.get("publishedAt")),
            "url": j.get("jobUrl") or j.get("applyUrl") or "",
        })
    return jobs


def fetch_greenhouse(slug: str) -> list[dict]:
    code, body = _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    if code != 200:
        return []
    return [{
        "title": j.get("title", ""),
        "location": (j.get("location") or {}).get("name", ""),
        "remote": "remote" in ((j.get("location") or {}).get("name", "")).lower(),
        "workplace": "",
        "posted": _iso(j.get("first_published") or j.get("updated_at")),
        "url": j.get("absolute_url", ""),
    } for j in json.loads(body).get("jobs", [])]


def fetch_lever(slug: str) -> list[dict]:
    code, body = _get(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    if code != 200:
        return []
    out = []
    for j in json.loads(body):
        cat = j.get("categories") or {}
        ts = j.get("createdAt")
        out.append({
            "title": j.get("text", ""),
            "location": cat.get("location") or "",
            "remote": "remote" in str(cat.get("location", "")).lower(),
            "workplace": cat.get("commitment") or "",
            "posted": datetime.fromtimestamp(ts / 1000, timezone.utc).date().isoformat() if ts else "",
            "url": j.get("hostedUrl", ""),
        })
    return out


def fetch_recruitee(slug: str) -> list[dict]:
    code, body = _get(f"https://{slug}.recruitee.com/api/offers/")
    if code != 200:
        return []
    return [{
        "title": o.get("title", ""),
        "location": ", ".join(filter(None, [o.get("city"), o.get("country")])),
        "remote": bool(o.get("remote")),
        "workplace": o.get("employment_type_code") or "",
        "posted": _iso(o.get("published_at") or o.get("created_at")),
        "url": o.get("careers_url") or o.get("careers_apply_url") or "",
    } for o in json.loads(body).get("offers", [])]


def fetch_personio(slug: str) -> list[dict]:
    """Personio serves XML, not JSON, and only over the company subdomain.

    Some real tenants have the XML feed switched off and 404 it (Noxtua/xayn is one), so
    a 404 here does not mean the company isn't on Personio. `search.json` is the reliable
    existence test: 200 means the tenant is real, a 307 to personio.com means it isn't.
    The fallback costs the posting date, which only the XML feed carries.
    """
    code, body = _get(f"https://{slug}.jobs.personio.de/xml")
    if code != 200:
        return _fetch_personio_json(slug)
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return _fetch_personio_json(slug)
    out = []
    for pos in root.iter("position"):
        def g(tag):
            el = pos.find(tag)
            return (el.text or "").strip() if el is not None and el.text else ""
        out.append({
            "title": g("name"),
            "location": g("office"),
            "remote": "remote" in (g("office") + g("name")).lower(),
            "workplace": g("employmentType") or g("occupation"),
            "posted": _iso(g("createdAt")),
            "url": f"https://{slug}.jobs.personio.de/job/{g('id')}" if g("id") else "",
        })
    return out


def _fetch_personio_json(slug: str) -> list[dict]:
    code, body = _get(f"https://{slug}.jobs.personio.de/search.json")
    if code != 200:
        return []
    try:
        items = json.loads(body)
    except json.JSONDecodeError:
        return []
    return [{
        "title": j.get("name", ""),
        "location": j.get("office") or "",
        "remote": "remote" in (str(j.get("office", "")) + j.get("name", "")).lower(),
        "workplace": j.get("seniority") or j.get("employment_type") or "",
        "posted": "",  # search.json carries no date; only the XML feed does
        "url": f"https://{slug}.jobs.personio.de/job/{j.get('id')}" if j.get("id") else "",
    } for j in items]


def fetch_workable(slug: str) -> list[dict]:
    code, body = _get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true")
    if code != 200:
        return []
    return [{
        "title": j.get("title", ""),
        "location": ", ".join(filter(None, [j.get("city"), j.get("country")])),
        "remote": bool(j.get("telecommuting")),
        "workplace": j.get("employment_type") or "",
        "posted": _iso(j.get("published_on") or j.get("created_at")),
        "url": j.get("url") or j.get("application_url") or "",
    } for j in json.loads(body).get("jobs", [])]


def fetch_teamtailor(host: str) -> list[dict]:
    """Teamtailor publishes a JSON Feed at the careers host, e.g. careers.juni.co."""
    code, body = _get(f"https://{host}/jobs.json")
    if code != 200:
        return []
    out = []
    for i in json.loads(body).get("items", []):
        posting = i.get("_jobposting") or {}
        loc = posting.get("location") or posting.get("city") or ""
        out.append({
            "title": i.get("title", ""),
            "location": loc if isinstance(loc, str) else str(loc),
            "remote": "remote" in (str(loc) + i.get("title", "")).lower(),
            "workplace": posting.get("employment_type") or "",
            "posted": _iso(i.get("date_published")),
            "url": i.get("url", ""),
        })
    return out


def fetch_pinpoint(host: str) -> list[dict]:
    """Pinpoint publishes at the careers host, e.g. careers.osapiens.com.

    Note: this feed carries no published date, only `deadline_at`. Postings from a
    Pinpoint board come through with an empty date, so `--days` will filter them out.
    They are still live; presence in the feed is what proves that.
    """
    code, body = _get(f"https://{host}/jobs.json")
    if code != 200:
        return []
    out = []
    for j in json.loads(body).get("data", []):
        loc = j.get("location") or {}
        out.append({
            "title": j.get("title", ""),
            "location": loc.get("name", "") if isinstance(loc, dict) else str(loc),
            "remote": (j.get("workplace_type") or "").lower() == "remote",
            "workplace": j.get("workplace_type_text") or j.get("workplace_type") or "",
            "posted": "",
            "url": j.get("url") or j.get("path") or "",
        })
    return out


FETCHERS = {
    "ashby": fetch_ashby,
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "recruitee": fetch_recruitee,
    "personio": fetch_personio,
    "workable": fetch_workable,
    "teamtailor": fetch_teamtailor,
    "pinpoint": fetch_pinpoint,
}


def poll(boards: list[dict]) -> tuple[list[dict], list[str]]:
    live = [b for b in boards if b.get("ats") in FETCHERS and b.get("slug")]
    unresolved = [b["company"] for b in boards if not (b.get("ats") in FETCHERS and b.get("slug"))]

    def one(b):
        return b, FETCHERS[b["ats"]](b["slug"])

    results = []
    serial = [b for b in live if b["ats"] == "personio"]
    parallel = [b for b in live if b["ats"] != "personio"]
    with ThreadPoolExecutor(POOL) as ex:
        results.extend(ex.map(one, parallel))
    results.extend(one(b) for b in serial)

    rows = []
    for b, jobs in results:
        for j in jobs:
            rows.append({**j, "company": b["company"], "ats": b["ats"], "slug": b["slug"]})
    return rows, unresolved


def main():
    a = sys.argv
    boards_path = Path(a[a.index("--boards") + 1]).resolve()
    show_all = "--all" in a
    check_only = "--check" in a
    days = int(a[a.index("--days") + 1]) if "--days" in a else None

    boards = json.loads(boards_path.read_text())["boards"]

    if check_only:
        for b in boards:
            if b.get("ats") in FETCHERS and b.get("slug"):
                n = len(FETCHERS[b["ats"]](b["slug"]))
                print(f"  ok      {b['company']:12} {b['ats']:11} {n:3} open")
            else:
                print(f"  NO SLUG {b['company']:12} (check by hand)")
        return

    rows, unresolved = poll(boards)
    matched = rows if show_all else [
        r for r in rows
        if KEYWORDS.search(r["title"]) and not JUNIOR.search(r["title"])
    ]

    if days:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
        matched = [r for r in matched if r["posted"] and r["posted"] >= cutoff]

    matched.sort(key=lambda r: (r["posted"] or "0000"), reverse=True)

    print(f"# Live ATS openings ({datetime.now(timezone.utc).date()})")
    print(f"# {len(rows)} total open postings across {len({r['company'] for r in rows})} "
          f"boards; {len(matched)} match the keyword filter.")
    print("# Every posting below is currently live on the company's own ATS. No staleness check needed.\n")
    for r in matched:
        loc = r["location"] or "?"
        flags = " [remote]" if r["remote"] else ""
        wp = f" ({r['workplace']})" if r["workplace"] else ""
        print(f"{r['posted'] or '??????????'}  {r['company']}: {r['title']}")
        print(f"    {loc}{flags}{wp}")
        print(f"    {r['url']}")
    if unresolved:
        print(f"\n# No ATS slug on file, so NOT covered above. Check these by hand: "
              f"{', '.join(unresolved)}")


if __name__ == "__main__":
    main()
