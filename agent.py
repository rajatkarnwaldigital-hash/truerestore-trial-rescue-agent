"""
Stalled Trial Rescue Agent — TrueRestore
=========================================
Purpose:
    Identifies trial users who have been active for 7+ days but completed 0 jobs,
    generates a personalized 1:1 outreach email via Claude, stages it as a draft
    in HubSpot, and posts it to #trial-rescue on Slack for AE review before send.

Trigger:
    GitHub Actions cron job — runs daily at 9am UTC.
    In production, the trigger fetches stalled trial records from HubSpot/Postgres
    instead of using the hardcoded mock below.

Tools used:
    - Origami (MOCKED)     — company enrichment (years in biz, reviews, market notes)
    - Claude API (REAL)    — personalized email generation via claude-sonnet-4-6
    - HubSpot API (MOCKED) — writes draft back to contact record
    - Slack API (MOCKED)   — posts block-kit message to #trial-rescue for human review

Graduation level:
    Draft-Only — no email is sent automatically. Every draft goes to Slack for a
    human AE to review and explicitly click ✅ Send before anything goes out.

Guardrails:
    1. check_not_contacted_recently() — skips contacts touched in the last 14 days
    2. Draft-Only mode — Claude output never reaches an inbox without human approval
    3. Max 1 draft per contact per run (enforced by the guardrail check above)

The one metric that matters:
    Draft-to-Send Rate — the % of Claude-generated drafts that AEs approve and send.
    Target: >60%. If it drops below 40%, the prompt needs tuning. Tracked in HubSpot
    via outreach_sent=true after AE clicks Send in Slack.
"""

import os
import json
from datetime import date
import anthropic

# ─────────────────────────────────────────────
# 0. GUARDRAIL — skip recently contacted users
# ─────────────────────────────────────────────

def check_not_contacted_recently(contact_email: str) -> bool:
    """
    Returns True if it is SAFE to send outreach (not contacted recently).
    Returns False if the contact was touched within the last 14 days — skip them.

    In production: queries HubSpot contact record for `last_outreach_date` property
    and compares it to today's date. If the gap is < 14 days, returns False.
    Here we mock it as always returning True (safe to proceed).
    """
    # Mock: pretend we checked HubSpot and found no recent outreach
    print(f"[GUARDRAIL] Checking last outreach date for {contact_email} ... not contacted recently ✅")
    return True  # True = safe to proceed


# ─────────────────────────────────────────────
# 1. MOCK TRIAL RECORD
# ─────────────────────────────────────────────

TRIAL_RECORD = {
    "company": "Apex Restoration Services",
    "contact_name": "Mike Caruso",
    "title": "Operations Manager",
    "email": "mike@apexrestoration.com",
    "signup_date": "7 days ago",
    "jobs_completed": 0,
    "location": "Phoenix, AZ",
    "company_size": 12,
    "specialty": "Water and fire damage",
    "source": "TrueRestore Restoration Pros Facebook group",
}


# ─────────────────────────────────────────────
# 2. MOCK ENRICHMENT — Origami API
# ─────────────────────────────────────────────

def enrich_with_origami(company_name: str) -> dict:
    """
    Calls Origami's enrichment API to pull firmographic + reputation data.
    In production: POST https://api.origami.com/v1/enrich with company name + location.
    Here we return a hardcoded dict that mirrors a realistic API response shape.
    """
    mock_response = {
        "origami_enrichment": {
            "company": company_name,
            "years_in_business": 9,
            "founded": 2015,
            "employee_count_estimate": 12,
            "revenue_estimate_usd": "1.2M–2.4M",
            "certifications": ["IICRC Water Damage Restoration", "EPA Lead-Safe"],
            "google_rating": 4.7,
            "google_review_count": 63,
            "recent_review_sentiment": "Strongly positive — recurring themes: fast response, thorough drying process, great insurance documentation support",
            "local_market_notes": "Phoenix metro is a high-velocity water damage market; monsoon season (July–Sept) drives 40%+ of annual WD volume. Competition from ServiceMaster and SERVPRO franchises is heavy, but independent operators with strong docs win on adjustor trust.",
            "social_presence": {
                "facebook": "active — posts job-site before/after photos weekly",
                "google_business": "verified",
            },
            "raw_api_status": 200,
        }
    }

    print("\n[ORIGAMI API] Mock response received:")
    print(json.dumps(mock_response, indent=2))
    return mock_response["origami_enrichment"]


# ─────────────────────────────────────────────
# 3. REAL CLAUDE API CALL — generate email draft
# ─────────────────────────────────────────────

def generate_email_draft(record: dict, enrichment: dict) -> tuple[str, str]:
    """
    Calls claude-sonnet-4-6 to write a personalized outreach email.
    Returns (subject_line, email_body).
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "ANTHROPIC_API_KEY is not set. Export it before running: "
            "export ANTHROPIC_API_KEY=your_key"
        )

    client = anthropic.Anthropic(api_key=api_key)

    prompt = f"""You are an Account Executive at TrueRestore, a SaaS platform that helps restoration contractors document jobs and auto-generate Xactimate estimates for insurance claims.

Write a short, human outreach email to the following stalled trial user. Do NOT sound like a drip campaign. Write it like a real person who noticed they signed up and wants to help them get value quickly.

Trial user details:
- Name: {record['contact_name']}
- Title: {record['title']}
- Company: {record['company']}
- Location: {record['location']}
- Specialty: {record['specialty']}
- Signed up: {record['signup_date']}
- Jobs completed in trial: {record['jobs_completed']}
- How they found us: {record['source']}

Company enrichment data:
- Years in business: {enrichment['years_in_business']}
- Google rating: {enrichment['google_rating']} ({enrichment['google_review_count']} reviews)
- Recent review sentiment: {enrichment['recent_review_sentiment']}
- Local market notes: {enrichment['local_market_notes']}

Instructions:
- Write 3–4 sentences max for the email body
- Reference their specialty (water/fire damage) and location (Phoenix) naturally
- Mention the Facebook group only if it fits naturally — don't force it
- End with a soft CTA: offer a 15-minute call OR self-serve first job steps (not both — pick the one that fits the tone)
- Sound warm and specific, not templated
- Do NOT use phrases like "I noticed you signed up" or "I wanted to reach out"

Return ONLY the following, with no extra commentary or labels other than exactly this format:
Subject: <subject line here>

<email body here>"""

    print("\n[CLAUDE API] Sending request to claude-sonnet-4-6 ...")

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt}],
    )

    raw_output = message.content[0].text.strip()
    print("\n[CLAUDE API] Raw response:")
    print(raw_output)

    # Parse subject and body
    lines = raw_output.split("\n", 1)
    subject_line = lines[0].replace("Subject:", "").strip()
    email_body = lines[1].strip() if len(lines) > 1 else ""

    return subject_line, email_body


# ─────────────────────────────────────────────
# 4. MOCK HUBSPOT WRITE-BACK
# ─────────────────────────────────────────────

def update_hubspot_contact(contact_email: str, subject: str, draft_email: str) -> None:
    """
    Updates the HubSpot contact record with the generated draft.
    In production: PATCH https://api.hubapi.com/crm/v3/objects/contacts/{id}
    with a Bearer token from HUBSPOT_API_KEY env var.
    """
    payload = {
        "properties": {
            "outreach_sent": "false",           # AE must approve in Slack first
            "outreach_date": str(date.today()),
            "draft_subject": subject,
            "draft_email_body": draft_email,
        }
    }

    mock_response = {
        "status": 200,
        "message": "Contact updated successfully",
        "contact_email": contact_email,
        "updated_properties": list(payload["properties"].keys()),
    }

    print("\n[HUBSPOT API] Mock POST payload:")
    print(json.dumps(payload, indent=2))
    print("\n[HUBSPOT API] Mock 200 OK response:")
    print(json.dumps(mock_response, indent=2))


# ─────────────────────────────────────────────
# 5. MOCK SLACK POST
# ─────────────────────────────────────────────

def post_to_slack(record: dict, subject: str, draft: str) -> None:
    """
    Posts a block-kit style message to #trial-rescue for AE review.
    In production: POST https://slack.com/api/chat.postMessage
    with SLACK_BOT_TOKEN and channel=#trial-rescue.
    """
    days_stalled = record["signup_date"].replace(" ago", "").strip()

    slack_message = f"""
[SLACK — #trial-rescue] Mock Block-Kit Message
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🔴 *Stalled Trial — Day 7*

*Contact:*   {record['contact_name']} ({record['title']})
*Company:*   {record['company']}
*Location:*  {record['location']}
*Specialty:* {record['specialty']}

*Days stalled:*    {days_stalled}
*Jobs completed:*  {record['jobs_completed']}

─────────────────────────────────
📧 *Draft Email*

*Subject:* {subject}

{draft}
─────────────────────────────────

[ ✅ Send ]   [ ⏭ Skip ]   [ ✏️ Edit ]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
    print(slack_message)


# ─────────────────────────────────────────────
# 8. MAIN FLOW
# ─────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  TrueRestore — Stalled Trial Rescue Agent")
    print("=" * 60)

    # ── Step 1: Guardrail check ──────────────────────────────
    print("\n── STEP 1: Guardrail Check ─────────────────────────────")
    is_safe = check_not_contacted_recently(TRIAL_RECORD["email"])
    if not is_safe:
        print(f"[SKIP] {TRIAL_RECORD['contact_name']} was contacted recently. Exiting.")
        return

    # ── Step 2: Load trial record ────────────────────────────
    print("\n── STEP 2: Trial Record ────────────────────────────────")
    print(json.dumps(TRIAL_RECORD, indent=2))

    # ── Step 3: Enrich with Origami ──────────────────────────
    print("\n── STEP 3: Origami Enrichment ──────────────────────────")
    enrichment = enrich_with_origami(TRIAL_RECORD["company"])

    # ── Step 4: Generate email via Claude ────────────────────
    print("\n── STEP 4: Claude Email Generation ─────────────────────")
    subject, draft = generate_email_draft(TRIAL_RECORD, enrichment)

    # ── Step 5: Update HubSpot ───────────────────────────────
    print("\n── STEP 5: HubSpot Write-Back ──────────────────────────")
    update_hubspot_contact(TRIAL_RECORD["email"], subject, draft)

    # ── Step 6: Post to Slack ────────────────────────────────
    print("\n── STEP 6: Slack Post to #trial-rescue ─────────────────")
    post_to_slack(TRIAL_RECORD, subject, draft)

    print("=" * 60)
    print("  ✅ Run complete. Draft staged — awaiting AE review.")
    print("=" * 60)


if __name__ == "__main__":
    main()
