#!/usr/bin/env python3
"""LLM digestion layer — runs AFTER collect.py, reads data/data.json.

Three functions (matching the source workflow):
  1. pulse_check       — one cross-source summary: the general story being told
                         and the highest-leverage thing to know this week.
  2. domain_relevance  — six bullets mapping the signals to YOUR situation
                         (config.DOMAIN_CONTEXT).
  3. eli5_arxiv        — each arXiv abstract rewritten so a fifth grader
                         could understand it.

Needs ANTHROPIC_API_KEY. Stdlib only. Output: data/digest.json — index.html
renders it when present and works fine without it.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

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


API_KEY = os.environ.get("ANTHROPIC_API_KEY")
MODEL = getattr(config, "DIGEST_MODEL", "claude-haiku-4-5-20251001")
DOMAIN = getattr(config, "DOMAIN_CONTEXT", "a reader interested in this topic")


def claude(prompt, max_tokens=1200):
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        method="POST",
        headers={
            "x-api-key": API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        data=json.dumps({
            "model": MODEL,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }).encode(),
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.loads(r.read())
    text = out["content"][0]["text"].strip().replace("**", "")
    # House style: no em dashes, ever. Deterministic, not prompt-hoped.
    return text.replace(" — ", ", ").replace("—", ", ").replace(" ,", ",")


def condense(data, per_source=8):
    """Compact text digest of the scraped data for prompting."""
    lines = []
    for key, s in data["sources"].items():
        if not s["items"]:
            continue
        lines.append(f"## {s['label']}")
        for it in s["items"][:per_source]:
            lines.append(f"- {it['title']} ({it['meta']})")
    return "\n".join(lines)


def pulse_check(data):
    return claude(
        f"Below are the top attention signals from the past {data['window_days']} days "
        f"across Reddit, Hacker News, GitHub, arXiv, Polymarket, and more, for the topic "
        f"\"{data['topic']}\".\n\n{condense(data)}\n\n"
        "First line: 'HEADLINE: ' then one bold declarative sentence (max 25 words) "
        "capturing the week's real story, the way a sharp analyst would title it. "
        "Then a blank line, then the pulse check: two short paragraphs on the story these sources are "
        "telling this week. Lead with the single most important thing to know. "
        "Plain English, short sentences, like catching up a smart friend who was "
        "away all week. Use the real names and numbers from the data. No headings, "
        "no bullet points, no intro or wrap-up phrases (never 'overall' or 'in "
        "summary'), no em dashes, and no buzzwords: banned words are landscape, leverage, rapidly "
        "evolving, game-changing, robust, seamless, cutting-edge, transformative."
    )


def domain_relevance(data):
    text = claude(
        f"Attention signals from the past {data['window_days']} days for the topic "
        f"\"{data['topic']}\":\n\n{condense(data)}\n\n"
        f"My situation: {DOMAIN}\n\n"
        "Give me exactly 6 bullet points on what these signals mean for my situation. "
        "Each bullet: name the specific thing that happened (with its source), then "
        "one plain sentence on what it means for me or what to do about it. Format "
        "each line as: a 3-7 word headline, then ' :: ', then the explanation. Short "
        "Banned words everywhere: landscape, leverage, rapidly evolving, game-changing, "
        "robust, seamless, cutting-edge, transformative, delve. No em dashes. Plain words only. "
        "sentences a smart friend would say out loud. Never hedge with 'consider' or "
        "'may want to explore'; say the concrete takeaway. Start each line with '- '. "
        "No preamble."
    )
    out = []
    for l in text.splitlines():
        l = l.lstrip("- ").strip()
        if not l:
            continue
        if "::" in l:
            t, b = l.split("::", 1)
            out.append({"title": t.strip(), "body": b.strip()})
        else:
            out.append({"title": "", "body": l})
    return out[:6]


def classify(data):
    """One call: assign each item a theme and extract company mentions.
    Returns (item_themes {url: theme}, share_of_voice {company: count})."""
    all_items = []
    for key, s in data["sources"].items():
        for it in s["items"]:
            all_items.append(it)
    listing = "\n".join(f"{i+1}. {it['title']}" for i, it in enumerate(all_items))
    text = claude(
        f"Here are this week's items about \"{data['topic']}\":\n\n{listing}\n\n"
        "First line: 'THEMES: ' then EXACTLY 5 short theme names (2-3 words each) "
        "separated by '; ' that together cover these items.\n"
        "Then numbered lines matching the list, each formatted 'N. Theme | Companies'. "
        "The theme MUST be copied verbatim from your THEMES line — never invent a new "
        "one per item. Companies = real vendors, labs, or products in this market "
        "mentioned by the item (max 2), or 'none'; never list distribution platforms "
        "(YouTube, Reddit, GitHub) unless the item is about that company itself. "
        "Nothing else.",
        max_tokens=3500,
    )
    themes, sov, allowed = {}, {}, None
    for line in text.splitlines():
        if line.strip().upper().startswith("THEMES:"):
            allowed = [t.strip() for t in line.split(":", 1)[1].split(";") if t.strip()]
            continue
        line = line.strip()
        if not line or "." not in line[:5]:
            continue
        try:
            n = int(line.split(".", 1)[0]) - 1
        except ValueError:
            continue
        if not (0 <= n < len(all_items)):
            continue
        rest = line.split(".", 1)[1].strip()
        theme, _, comps = rest.partition("|")
        theme = theme.strip()
        if theme:
            if allowed and theme not in allowed:
                # snap stray labels to the closest allowed theme, else Other
                match = next((a for a in allowed if a.lower() in theme.lower() or theme.lower() in a.lower()), "Other")
                theme = match
            themes[all_items[n]["url"]] = theme
        for cname in comps.split(","):
            cname = cname.strip()
            if cname and cname.lower() != "none":
                sov[cname] = sov.get(cname, 0) + 1
    sov = dict(sorted(sov.items(), key=lambda kv: -kv[1])[:8])
    return themes, sov


def item_notes(data):
    """One plain sentence per scraped item: why it's worth your attention.
    arXiv items instead get the fifth-grader explanation of the paper."""
    notes, source_notes, irrelevant = {}, {}, []
    for key, s in data["sources"].items():
        items = s["items"]
        if not items:
            continue
        listing = "\n".join(
            f"{i+1}. {it['title']} ({it['meta']})"
            + (f"\n   Abstract: {it['abstract']}" if it.get("abstract") else "")
            for i, it in enumerate(items)
        )
        if key == "arxiv":
            ask = ("For each paper, explain what it's about in ONE sentence a fifth "
                   "grader would understand.")
        else:
            ask = (f"My situation: {DOMAIN}\n\nFor each item, write ONE short plain-"
                   "English sentence on what it is and why it's worth my attention. "
                   "If an item is NOT relevant to my situation, reply for that number "
                   "with exactly the word SKIP and nothing else. "
                   "No hedging, say it like a smart friend would out loud. No em dashes. "
                   "Banned words: landscape, leverage, rapidly evolving, game-changing, "
                   "robust, seamless, cutting-edge, transformative, delve.")
        text = claude(
            f"Items from {s['label']} this week for the topic \"{data['topic']}\":\n\n"
            f"{listing}\n\n{ask}\n\n"
            "Reply with: first a line starting 'SOURCE: ' with one sentence on what "
            "this source's signals collectively mean for me this week, then numbered "
            "lines matching the item list. Nothing else.",
            max_tokens=1800,
        )
        for line in text.splitlines():
            line = line.strip()
            if line.upper().startswith("SOURCE:"):
                source_notes[key] = line.split(":", 1)[1].strip()
                continue
            if not line or "." not in line[:4]:
                continue
            try:
                n = int(line.split(".", 1)[0]) - 1
                if 0 <= n < len(items):
                    note = line.split(".", 1)[1].strip()
                    if note.upper().startswith("SKIP") or note.lower().startswith(("not relevant", "no relevance", "irrelevant")):
                        irrelevant.append(items[n]["url"])
                    else:
                        notes[items[n]["url"]] = note
            except ValueError:
                continue
        print(f"    {s['label']}: {sum(1 for it in items if it['url'] in notes)}/{len(items)} notes")
    return notes, source_notes, irrelevant


def main():
    if not API_KEY:
        sys.exit("ANTHROPIC_API_KEY not set — export it or put it in .env, then rerun.")
    with open("data/data.json") as f:
        data = json.load(f)
    print("  pulse check…")
    pulse = pulse_check(data)
    headline = ""
    if pulse.upper().startswith("HEADLINE:"):
        first, _, rest = pulse.partition("\n")
        headline = first.split(":", 1)[1].strip()
        pulse = rest.strip()
    print("  domain relevance…")
    bullets = domain_relevance(data)
    print("  themes + share of voice…")
    item_themes, share_of_voice = classify(data)
    print("  per-item notes…")
    notes, source_notes, irrelevant = item_notes(data)
    digest = {
        "pulse_headline": headline,
        "item_themes": item_themes,
        "share_of_voice": share_of_voice,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "domain_context": DOMAIN,
        "pulse_check": pulse,
        "domain_relevance": bullets,
        "source_notes": source_notes,
        "item_notes": notes,
        "irrelevant": irrelevant,
    }
    with open("data/digest.json", "w") as f:
        json.dump(digest, f, indent=1)
    print(f"Wrote data/digest.json — pulse ({len(pulse)} chars), {len(bullets)} bullets, "
          f"{len(source_notes)} source notes, {len(notes)} item notes")


if __name__ == "__main__":
    main()
