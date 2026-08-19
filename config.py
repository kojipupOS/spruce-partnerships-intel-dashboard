# Market research dashboard — topic configuration
# Change TOPIC and QUERIES, rerun collect.py, refresh the dashboard.

TOPIC = "Healthcare Communications & the MSP/MSO Partner Channel"

# Per-source search queries (tuned per source's search behavior)
QUERIES = {
    "reddit": "telehealth OR \"patient communication\" OR \"practice management software\"",
    "hackernews": "healthcare",
    "github": "patient engagement",
    "arxiv": "health informatics communication",
    "polymarket": "healthcare",
    "twitter": '"patient communication" OR "practice management software" OR telehealth OR MSO OR "healthcare SaaS" min_faves:50 -giveaway -gift lang:en',
    "youtube": "healthcare communications platform",
}

# arXiv categories for this topic (health informatics / communication systems
# for clinical workflows lives mostly in CY/HC, with AI-in-healthcare work
# landing in cs.AI).
ARXIV_CATS = "cat:cs.CY OR cat:cs.HC OR cat:cs.AI"

# Polymarket returns loosely-matched markets; keep only events whose title
# contains at least one of these (case-insensitive).
POLYMARKET_KEYWORDS = ["healthcare", "telehealth", "medicare", "medicaid",
                       "hospital", "fda", "health policy", "obamacare", "aca"]

# Twitter threshold laddering: try each min_faves floor until enough results.
TWITTER_FAVE_LADDER = [200, 50, 10]
TWITTER_MIN_RESULTS = 5

# Days of history to pull everywhere.
WINDOW_DAYS = 7

# Max items kept per source (after sorting by engagement).
MAX_ITEMS = 15

# ── LLM digestion layer (digest.py) ──────────────────────────────────────────
# Who the "domain relevance" bullets are written for. Be specific.
DOMAIN_CONTEXT = (
    "I'm a candidate for Senior Associate, Partnerships at Spruce Health, a "
    "cloud-based healthcare communications platform (telemedicine, telephony, "
    "secure messaging, team collaboration, workflow automation) serving small- "
    "to medium-sized medical practices. The seat is the operational engine of "
    "a newly formalized partnerships function: outbound prospecting into "
    "Managed Service Providers (MSPs) and Management Service Organizations "
    "(MSOs) as Ideal Partner Profiles, inbound partner triage and "
    "qualification, partner onboarding and collateral, and CRM/pipeline "
    "infrastructure. I built this dashboard to walk into partner "
    "conversations already knowing the week. I need: competitive moves from "
    "other patient-communication and practice-management platforms (Weave, "
    "Klara, Doximity, athenahealth, Podium, Solutionreach, Updox), MSO/MSP "
    "consolidation trends in healthcare (private-equity roll-ups of medical "
    "practices, multi-site group growth, IT/managed-service provider "
    "activity relevant to clinic operations), telehealth and virtual-care "
    "regulatory moves (DEA controlled-substance prescribing rules, state "
    "licensure compacts, telehealth reimbursement policy), HIPAA and health-"
    "data compliance news that affects communications platforms, AI in "
    "healthcare communications (ambient scribing, secure messaging AI, "
    "automation in clinical workflows), and anything that gives me a sharper "
    "opening line with a prospective MSP/MSO partner this week."
)
DIGEST_MODEL = "claude-haiku-4-5-20251001"
