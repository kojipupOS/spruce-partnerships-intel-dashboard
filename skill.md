# Market Research Dashboard — operator skill

You (the agent) maintain an attention-signals dashboard: `collect.py` scrapes
7 days of activity for a topic across 8 sources into `data/data.json`, and
`index.html` renders it. Static site, no build step.

## Commands

- Refresh data: `python3 collect.py` (stdlib only, no venv needed)
- LLM digest: `python3 digest.py` — runs AFTER collect. Three functions from the
  source workflow: **pulse check** (cross-source "highest-leverage story" summary),
  **domain relevance** (6 bullets mapping signals to `config.DOMAIN_CONTEXT`),
  **arXiv ELI5** (fifth-grader summaries per paper). Needs `ANTHROPIC_API_KEY`
  in `.env` (copy `.env.example`); writes `data/digest.json`, which the frontend
  renders when present and ignores when absent.
- Preview: `python3 -m http.server 8123` then open http://localhost:8123
- Deploy: push to GitHub, import in Vercel (framework: Other, no build command,
  output dir: `.`) — or `vercel --prod` if the CLI is authed.

## Changing the topic

Edit `config.py`: set `TOPIC`, then tune each entry in `QUERIES` for the new
topic (each source has different search behavior — Reddit wants plain terms,
Twitter accepts operators like `min_faves:` and negative keywords, Polymarket
needs `POLYMARKET_KEYWORDS` updated to filter loose matches). Rerun collect.

## Source notes (why each is pulled the way it is)

- **Reddit**: `search.rss` returns titles/links but no engagement, so post IDs
  are batch-looked-up in Arctic Shift to backfill upvotes + comment counts.
- **Hacker News**: Algolia API is free and includes points/comments natively.
- **GitHub search**: repos `pushed:>` the window, sorted by stars; a
  `GITHUB_TOKEN` env var raises rate limits but isn't required.
- **GitHub trending**: HTML scrape — the only way to get "stars this week".
  Expect this to break when GitHub changes markup; fix the regexes in
  `github_trending()`.
- **arXiv**: official API, categories cs.AI/cs.LG/cs.CL.
- **Polymarket**: `gamma-api` public search, filtered by keywords because it
  matches loosely.
- **X/Twitter**: twitterapi.io (cheaper than the official API). Requires
  `TWITTERAPI_IO_KEY` env var; skips cleanly without it. Threshold laddering:
  retries with lower `min_faves:` floors until enough results.
- **YouTube**: yt-dlp flat search with the android player client workaround.
  Requires yt-dlp installed; skips cleanly without it.

## Rules

- Every source must degrade gracefully — a dead endpoint records an `error`
  string in data.json, never crashes the run.
- Never add auto-posting or outreach to this tool; it is read-only research.
- Keep the frontend dependency-free (no CDNs) so Vercel serves it as-is.
