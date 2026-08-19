# Spruce Partnerships Intel

Attention-signals dashboard for the healthcare communications / MSP-MSO partner channel market: 8 sources, 7-day window, one static page. Built as a working artifact for a Spruce Health Senior Associate, Partnerships candidacy — walk into partner conversations already knowing the week.

```bash
python3 collect.py          # pull fresh data
python3 digest.py           # LLM digestion layer (needs ANTHROPIC_API_KEY)
python3 -m http.server 8126 # view at http://localhost:8126
```

Topic lives in `config.py`. See `skill.md` for how each source works and deploy steps.

Independent research project, not affiliated with Spruce Health.
