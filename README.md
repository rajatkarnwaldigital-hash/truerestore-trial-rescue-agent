# TrueRestore — Stalled Trial Rescue Agent

A single-file Python agent that identifies stalled trial users, generates a personalized outreach email via Claude, and stages it for human AE review before anything is sent.

---

## What it does

TrueRestore's core insight: trial users who complete **2 real jobs within 7 days** convert to paid at ~99%. This agent targets users who signed up 7+ days ago and completed 0 jobs.

### Flow (top to bottom)

```
1. Guardrail check      → skip anyone contacted in the last 14 days
2. Load trial record    → hardcoded mock (production: HubSpot/Postgres query)
3. Origami enrichment   → pulls years in biz, reviews, local market notes
4. Claude API call      → writes a 3–4 sentence personalized email
5. HubSpot write-back   → stages draft on the contact record
6. Slack post           → sends block-kit message to #trial-rescue for AE review
```

No email is ever sent automatically. **Every draft requires explicit AE approval** via the ✅ Send button in Slack.

---

## What's mocked vs real

| Component | Status | Notes |
|-----------|--------|-------|
| Trial record | **Mocked** | Hardcoded dict; production reads from HubSpot or Postgres |
| Origami enrichment | **Mocked** | Returns hardcoded dict; production calls `api.origami.com/v1/enrich` |
| Claude API | **Real** | Live call to `claude-sonnet-4-6` |
| HubSpot write-back | **Mocked** | Prints payload; production PATCHes HubSpot CRM API |
| Slack post | **Mocked** | Prints block-kit structure; production calls `slack.com/api/chat.postMessage` |

---

## Running locally

```bash
# 1. Clone the repo
git clone https://github.com/rajatkarnwal316/truerestore-trial-rescue-agent.git
cd truerestore-trial-rescue-agent

# 2. Install the only dependency
pip install anthropic

# 3. Export your API key
export ANTHROPIC_API_KEY=your_key_here

# 4. Run it
python agent.py
```

---

## Running in production via GitHub Actions

The agent runs automatically every day at **9am UTC** via `.github/workflows/daily_rescue.yml`.

To set up:
1. Go to your repo → **Settings → Secrets and variables → Actions**
2. Add a secret named `ANTHROPIC_API_KEY` with your Anthropic API key
3. The cron job handles the rest

You can also trigger a manual run anytime from **Actions → Daily Trial Rescue → Run workflow**.

---

## The one metric that matters: Draft-to-Send Rate

**Definition:** The percentage of Claude-generated drafts that an AE approves and actually sends.

```
Draft-to-Send Rate = (Emails Sent) / (Drafts Generated) × 100
```

**Target:** > 60%
**Warning threshold:** < 40% — means the prompt is generating emails that feel off-tone or irrelevant. Tune the prompt or enrichment data.

Tracked in HubSpot: `outreach_sent=true` is set only when an AE clicks ✅ Send in Slack.

---

## Graduation path

| Level | What changes |
|-------|-------------|
| **Draft-Only** (current) | Every draft reviewed by AE in Slack before send |
| **Semi-auto** | AE reviews only emails flagged low-confidence by Claude |
| **Full-auto** | Emails send directly; AE sees a daily digest instead |

Graduation is gated on Draft-to-Send Rate staying above 60% for 30 days.

---

## Only dependency

```
anthropic
```
