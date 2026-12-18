#!/usr/bin/env python3
"""Poll open job-aggregator APIs for postings at companies not yet on the target list.

`ats_poll.py` covers companies we already know about. This covers the rest: it is the
discovery half, and the one that answers "who is hiring that I have never heard of."

Unlike a web search, every source here returns a real posting date, so a stale result is
visible as stale instead of looking identical to a fresh one. That was the failure mode
that made three straight search-only sweeps yield nothing.

These are still leads, not verified-open postings. An aggregator copies a posting and
does not always notice when it closes. Confirm anything promising against the company's
own ATS (see scout.md) before filing it.

Sources, all verified live on 2026-09-17, none needing an API key:
  arbeitnow  - best Berlin coverage, refreshed hourly
  jobicy     - remote-only, and its geo filter genuinely filters
  hn         - "Who is hiring" thread; Berlin startup roles that never reach a job board

Usage:
  python3 aggregator_poll.py                     # all sources, keyword-filtered
  python3 aggregator_poll.py --source arbeitnow  # just one
  python3 aggregator_poll.py --days 14           # only recent
  python3 aggregator_poll.py --pages 4           # more arbeitnow pages (250/page)
"""
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from ats_poll import JUNIOR, KEYWORDS  # noqa: E402  same role scope, one definition

UA = {"User-Agent": "Mozilla/5.0 (job-search agent-swarm aggregator_poll)"}

# The location policy from PROFILE.md: remote-EU, or Berlin hybrid/on-site. Deliberately
# generous, since screener makes the real call and a missed posting costs more than a
# rejected one.
GEO = re.compile(
    r"\b(berlin|germany|deutschland|münchen|munich|hamburg|köln|cologne|frankfurt|"
    r"remote|anywhere|europe|european|emea|eu\b|netherlands|amsterdam|austria|wien|"
    r"vienna|zurich|switzerland|spain|portugal|lisbon|ireland|dublin|poland|warsaw)",
    re.I,
)


def _json(url: str, timeout: int = 25):
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=UA), timeout=timeout
        ) as r:
            return json.loads(r.read(6_000_000).decode("utf-8", "replace"))
    except Exception:
        return None


def from_arbeitnow(pages: int = 2) -> list[dict]:
    out = []
    for p in range(1, pages + 1):
        d = _json(f"https://www.arbeitnow.com/api/job-board-api?page={p}")
        if not d:
            break
        for j in d.get("data", []):
            ts = j.get("created_at")
            out.append({
                "source": "arbeitnow",
                "company": j.get("company_name", ""),
                "title": j.get("title", ""),
                "location": j.get("location") or "",
                "remote": bool(j.get("remote")),
                "posted": datetime.fromtimestamp(ts, timezone.utc).date().isoformat() if ts else "",
                "url": j.get("url", ""),
            })
    return out


def from_jobicy() -> list[dict]:
    out = []
    for q in ("geo=germany&count=50", "geo=europe&count=50",
              "geo=europe&industry=marketing&count=50"):
        d = _json(f"https://jobicy.com/api/v2/remote-jobs?{q}")
        if not d:
            continue
        for j in d.get("jobs", []):
            out.append({
                "source": "jobicy",
                "company": j.get("companyName", ""),
                "title": j.get("jobTitle", ""),
                "location": j.get("jobGeo") or "",
                "remote": True,
                "posted": (j.get("pubDate") or "")[:10],
                "url": j.get("url", ""),
            })
    return out


def from_hn() -> list[dict]:
    """The current 'Who is hiring' thread. Free text, so these need reading."""
    threads = _json("https://hn.algolia.com/api/v1/search_by_date"
                    "?tags=story,author_whoishiring&hitsPerPage=3")
    if not threads or not threads.get("hits"):
        return []
    story = next((h for h in threads["hits"] if "who is hiring" in (h.get("title") or "").lower()),
                 threads["hits"][0])
    sid = story["objectID"]
    out = []
    seen = set()
    for term in ("Berlin", "Germany", "remote europe", "REMOTE EU"):
        d = _json(f"https://hn.algolia.com/api/v1/search?tags=comment,story_{sid}"
                  f"&query={urllib.parse.quote(term)}&hitsPerPage=40")
        for h in (d or {}).get("hits", []):
            if h["objectID"] in seen:
                continue
            seen.add(h["objectID"])
            text = re.sub(r"<[^>]+>", " ", h.get("comment_text") or "")
            text = re.sub(r"\s+", " ", text).strip()
            out.append({
                "source": f"hn:{story.get('title','')}",
                "company": text[:60],
                "title": text[60:240],
                "location": "",
                "remote": "remote" in text.lower(),
                "posted": (h.get("created_at") or "")[:10],
                "url": f"https://news.ycombinator.com/item?id={h['objectID']}",
            })
    return out


SOURCES = {"arbeitnow": from_arbeitnow, "jobicy": from_jobicy, "hn": from_hn}


def main():
    a = sys.argv
    only = a[a.index("--source") + 1] if "--source" in a else None
    days = int(a[a.index("--days") + 1]) if "--days" in a else None
    pages = int(a[a.index("--pages") + 1]) if "--pages" in a else 2

    rows, failed = [], []
    for name, fn in SOURCES.items():
        if only and name != only:
            continue
        got = fn(pages) if name == "arbeitnow" else fn()
        if got:
            rows.extend(got)
        else:
            failed.append(name)

    # HN comments are prose, so the structured geo/keyword filters don't apply to them
    # the same way; they get keyword-filtered only, and are listed separately.
    hn = [r for r in rows if r["source"].startswith("hn")]
    board = [r for r in rows if not r["source"].startswith("hn")]

    matched = [r for r in board
               if KEYWORDS.search(r["title"])
               and not JUNIOR.search(r["title"])
               and (r["remote"] or GEO.search(r["location"] + " " + r["title"]))]
    hn_matched = [r for r in hn if KEYWORDS.search(r["company"] + " " + r["title"])]

    if days:
        cut = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
        matched = [r for r in matched if r["posted"] >= cut]

    matched.sort(key=lambda r: r["posted"] or "0000", reverse=True)

    print(f"# Aggregator leads ({datetime.now(timezone.utc).date()})")
    print(f"# Scanned {len(board)} postings; {len(matched)} match role scope + location policy.")
    print("# These are LEADS. Confirm against the company's own ATS API before filing.\n")
    for r in matched:
        print(f"{r['posted'] or '??????????'}  {r['company']}: {r['title']}")
        print(f"    {r['location'] or '?'}{' [remote]' if r['remote'] else ''}  ({r['source']})")
        print(f"    {r['url']}")

    if hn_matched:
        print(f"\n# Hacker News 'Who is hiring' - {len(hn_matched)} relevant comments. "
              f"Free text; read them rather than parsing.")
        for r in hn_matched[:15]:
            print(f"  {r['posted']}  {r['company']}…")
            print(f"    {r['url']}")

    if failed:
        print(f"\n# Source(s) returned nothing this run: {', '.join(failed)}")


if __name__ == "__main__":
    main()
