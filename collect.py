#!/usr/bin/env python3
"""Market research collector — pulls 7 days of attention signals for a topic.

Stdlib only. Every source degrades gracefully: a failure records an error
string for that source instead of killing the run. Output: data/data.json,
which index.html renders.

Sources: Reddit (RSS + Arctic Shift backfill), Hacker News (Algolia),
GitHub (search API + trending scrape), arXiv (API), Polymarket (gamma API),
X/Twitter (twitterapi.io, only if TWITTERAPI_IO_KEY is set),
YouTube (yt-dlp, only if installed).
"""
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import config

def _load_dotenv(path=".env"):
    """Minimal .env loader: KEY=VALUE lines, no quotes needed, # comments ok."""
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
_load_dotenv()


UA = {"User-Agent": "market-research-dashboard/1.0 (personal research tool)"}
NOW = datetime.now(timezone.utc)
SINCE = NOW - timedelta(days=config.WINDOW_DAYS)


def fetch(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def fetch_json(url, headers=None, timeout=20):
    return json.loads(fetch(url, headers, timeout))


def item(title, url, score, meta):
    return {"title": title.strip(), "url": url, "score": int(score or 0), "meta": meta}


# ── Reddit: RSS search (no engagement) + Arctic Shift backfill ────────────────

def reddit():
    q = urllib.parse.quote(config.QUERIES["reddit"])
    xml_text = fetch(f"https://www.reddit.com/search.rss?q={q}&sort=new&t=week&limit=50")
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    posts = {}
    for e in root.findall("a:entry", ns):
        pid = (e.findtext("a:id", "", ns) or "").strip()          # t3_xxxxx
        title = e.findtext("a:title", "", ns)
        link = ""
        ln = e.find("a:link", ns)
        if ln is not None:
            link = ln.get("href", "")
        if pid.startswith("t3_"):
            posts[pid] = {"title": title, "url": link, "score": 0, "comments": 0, "sub": ""}
    if not posts:
        return []
    # Arctic Shift: backfill scores + comment counts by post id (batched)
    ids = list(posts.keys())
    for i in range(0, len(ids), 100):
        batch = ",".join(ids[i : i + 100])
        try:
            data = fetch_json(f"https://arctic-shift.photon-reddit.com/api/posts/ids?ids={batch}")
            for p in data.get("data", []):
                pid = "t3_" + p.get("id", "")
                if pid in posts:
                    posts[pid]["score"] = p.get("score", 0) or 0
                    posts[pid]["comments"] = p.get("num_comments", 0) or 0
                    posts[pid]["sub"] = p.get("subreddit", "") or ""
                    if p.get("created_utc"):
                        posts[pid]["ts"] = datetime.fromtimestamp(int(p["created_utc"]), tz=timezone.utc).date().isoformat()
        except Exception:
            pass  # RSS titles/links still usable without engagement
    out = []
    for p in posts.values():
        meta = f"r/{p['sub']} · {p['score']}▲ · {p['comments']} comments" if p["sub"] else "engagement unavailable"
        it = item(p["title"], p["url"], p["score"], meta)
        if p.get("ts"):
            it["ts"] = p["ts"]
        out.append(it)
    return out


# ── Hacker News: Algolia search API ───────────────────────────────────────────

def hackernews():
    q = urllib.parse.quote(config.QUERIES["hackernews"])
    cutoff = int(SINCE.timestamp())
    data = fetch_json(
        f"https://hn.algolia.com/api/v1/search?query={q}&tags=story&numericFilters=created_at_i%3E{cutoff}&hitsPerPage=30"
    )
    out = []
    for h in data.get("hits", []):
        url = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
        pts, com = h.get("points", 0) or 0, h.get("num_comments", 0) or 0
        it = item(h.get("title", ""), url, pts, f"{pts} points · {com} comments")
        if h.get("created_at_i"):
            it["ts"] = datetime.fromtimestamp(h["created_at_i"], tz=timezone.utc).date().isoformat()
        out.append(it)
    return out


# ── GitHub: search API (repos pushed this week, by stars) ─────────────────────

def github_search():
    q = urllib.parse.quote(f"{config.QUERIES['github']} pushed:>{SINCE.date().isoformat()}")
    headers = {"Accept": "application/vnd.github+json"}
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    data = fetch_json(
        f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page=20", headers
    )
    out = []
    for r in data.get("items", []):
        desc = (r.get("description") or "")[:120]
        it = item(r["full_name"], r["html_url"], r.get("stargazers_count", 0),
                  f"★ {r.get('stargazers_count', 0):,} · {desc}")
        if r.get("pushed_at"):
            it["ts"] = r["pushed_at"][:10]
        out.append(it)
    return out


# ── GitHub trending: HTML scrape (stars-this-week isn't in the API) ───────────

def github_trending():
    html = fetch("https://github.com/trending?since=weekly")
    out = []
    for block in re.findall(r"<article[\s\S]*?</article>", html):
        m = re.search(r'href="/([^"/]+/[^"/]+)"', block)
        if not m:
            continue
        repo = m.group(1)
        dm = re.search(r'<p[^>]*col-9[^>]*>([\s\S]*?)</p>', block)
        desc = re.sub(r"<[^>]+>", "", dm.group(1)).strip()[:120] if dm else ""
        sm = re.search(r"([\d,]+)\s+stars\s+this\s+week", block)
        stars_week = int(sm.group(1).replace(",", "")) if sm else 0
        out.append(item(repo, f"https://github.com/{repo}", stars_week,
                        f"+{stars_week:,} stars this week · {desc}"))
    return out


# ── arXiv: official API, categories from config ───────────────────────────────

def arxiv():
    cats = getattr(config, "ARXIV_CATS", "cat:cs.AI OR cat:cs.LG OR cat:cs.CL")
    q = urllib.parse.quote(f'({cats}) AND all:"{config.QUERIES["arxiv"]}"')
    xml_text = fetch(
        f"http://export.arxiv.org/api/query?search_query={q}&sortBy=submittedDate&sortOrder=descending&max_results=15",
        timeout=45,
    )
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    out = []
    for e in root.findall("a:entry", ns):
        title = re.sub(r"\s+", " ", e.findtext("a:title", "", ns))
        link = e.findtext("a:id", "", ns)
        pub = e.findtext("a:published", "", ns)[:10]
        authors = [a.findtext("a:name", "", ns) for a in e.findall("a:author", ns)][:3]
        it = item(title, link, 0, f"{pub} · {', '.join(authors)}")
        it["ts"] = pub
        it["abstract"] = re.sub(r"\s+", " ", e.findtext("a:summary", "", ns)).strip()[:600]
        out.append(it)
    return out


# ── Polymarket: gamma public search, filtered to on-topic events ──────────────

def polymarket():
    q = urllib.parse.quote(config.QUERIES["polymarket"])
    data = fetch_json(f"https://gamma-api.polymarket.com/public-search?q={q}&limit_per_type=25")
    out = []
    for ev in data.get("events", []):
        title = ev.get("title", "")
        if not any(k in title.lower() for k in config.POLYMARKET_KEYWORDS):
            continue
        vol = float(ev.get("volume", 0) or 0)
        prob = ""
        try:  # the market price IS the implied probability
            mkts = ev.get("markets") or []
            prices = json.loads(mkts[0].get("outcomePrices", "[]")) if mkts else []
            if len(prices) == 2:  # binary market: Yes price = implied probability
                p = float(prices[0]) * 100
                if 1 <= p <= 99:
                    prob = f"{p:.0f}% implied · "
        except Exception:
            pass
        out.append(item(title, f"https://polymarket.com/event/{ev.get('slug','')}", vol,
                        f"{prob}${vol:,.0f} volume"))
    return out


# ── X / Twitter: twitterapi.io with threshold laddering (needs API key) ───────

def twitter():
    key = os.environ.get("TWITTERAPI_IO_KEY")
    if not key:
        raise RuntimeError("skipped — set TWITTERAPI_IO_KEY to enable")
    base_q = config.QUERIES["twitter"]
    tweets = []
    for floor in config.TWITTER_FAVE_LADDER:
        q = re.sub(r"min_faves:\d+", f"min_faves:{floor}", base_q)
        data = fetch_json(
            "https://api.twitterapi.io/twitter/tweet/advanced_search?queryType=Top&query="
            + urllib.parse.quote(q),
            headers={"X-API-Key": key},
        )
        tweets = data.get("tweets", []) or []
        if len(tweets) >= config.TWITTER_MIN_RESULTS:
            break
    out = []
    for t in tweets:
        likes = t.get("likeCount", 0) or 0
        rts = t.get("retweetCount", 0) or 0
        author = (t.get("author") or {}).get("userName", "")
        text = re.sub(r"\s+", " ", t.get("text", ""))[:140]
        out.append(item(text, t.get("url", ""), likes, f"@{author} · {likes:,} likes · {rts:,} RTs"))
    return out


# ── YouTube: yt-dlp flat search (needs yt-dlp installed) ──────────────────────

def youtube():
    import importlib.util, sys as _sys
    if importlib.util.find_spec("yt_dlp") is None:
        raise RuntimeError("skipped — pip install yt-dlp to enable")
    seen, out = set(), []
    cutoff = SINCE.strftime("%Y%m%d")
    for q in (config.QUERIES["youtube"], config.QUERIES["youtube"] + " news"):
        proc = subprocess.run(
            [_sys.executable, "-m", "yt_dlp", f"ytsearch20:{q}", "--flat-playlist", "--dump-json", "--no-warnings"],
            capture_output=True, text=True, timeout=120,
        )
        for line in proc.stdout.splitlines():
            try:
                v = json.loads(line)
            except json.JSONDecodeError:
                continue
            url = v.get("url") or ""
            if not url or url in seen:
                continue
            up = str(v.get("upload_date") or "")
            if up and up < cutoff:
                continue  # older than the window; undated entries pass
            seen.add(url)
            views = v.get("view_count") or 0
            out.append(item(v.get("title", ""), url, views,
                            f"{v.get('channel') or v.get('uploader') or ''} · {views:,} views"))
    return out


SOURCES = [
    ("reddit", "Reddit", reddit),
    ("hackernews", "Hacker News", hackernews),
    ("github", "GitHub — top repos this week", github_search),
    ("github_trending", "GitHub Trending (weekly)", github_trending),
    ("arxiv", "arXiv — recent papers", arxiv),
    ("polymarket", "Polymarket", polymarket),
    ("twitter", "X / Twitter", twitter),
    ("youtube", "YouTube", youtube),
]


def main():
    result = {"topic": config.TOPIC, "generated_at": NOW.isoformat(), "window_days": config.WINDOW_DAYS, "sources": {}}
    for key, label, fn in SOURCES:
        t0 = time.time()
        try:
            items = sorted(fn(), key=lambda x: -x["score"])[: config.MAX_ITEMS]
            result["sources"][key] = {"label": label, "items": items, "error": None}
            print(f"  {label}: {len(items)} items ({time.time()-t0:.1f}s)")
        except Exception as e:
            result["sources"][key] = {"label": label, "items": [], "error": str(e)[:200]}
            print(f"  {label}: ERROR {str(e)[:120]}")
    os.makedirs("data", exist_ok=True)
    with open("data/data.json", "w") as f:
        json.dump(result, f, indent=1)
    total = sum(len(s["items"]) for s in result["sources"].values())
    print(f"\nWrote data/data.json — {total} items across {len(SOURCES)} sources for topic: {config.TOPIC}")


if __name__ == "__main__":
    main()
