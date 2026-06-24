# SIAS Social Automation

**A multi-channel AI-powered social media automation system for a local business marketing service.**

Built and operated independently on personal time. Live in production — posts fire daily to Facebook and Instagram pages managed on behalf of local business clients.

---

## What it does

1. **Generates content** — a scheduled Claude AI agent drafts platform-specific social posts each morning based on configurable voice profiles and content calendars
2. **Enforces an approval gate** — posts are surfaced as a human-review queue; nothing publishes without explicit operator sign-off
3. **Handles media** — AI-generated or curated images are converted, size-validated, and uploaded to cloud storage; public URLs are injected into the post payload before firing
4. **Routes to the right channel** — a Make.com webhook router dispatches each approved post to the correct platform scenario (Facebook Page post, Instagram photo post, etc.) based on post type and target account
5. **Tracks idempotency** — a post ledger prevents duplicate publishes across retries, rescheduled posts, and catch-up runs

---

## Stack

| Layer | Tool |
|---|---|
| AI content generation | Claude API (Anthropic) |
| Orchestration & platform calls | Make.com (scenarios) |
| Image storage | Supabase Storage (public bucket) |
| Post tracking / ledger | Markdown flat-file ledger + Supabase |
| Scheduling | Make.com scheduler + Claude scheduled tasks |

---

## System architecture

```
  ┌─────────────────────────────────────┐
  │          Scheduled trigger          │
  │        (daily, ~8 AM CDT)           │
  └──────────────┬──────────────────────┘
                 │
                 ▼
  ┌─────────────────────────────────────┐
  │         Claude AI agent             │
  │  - Selects next post from content   │
  │    calendar (avoids ledger dupes)   │
  │  - Drafts caption per voice profile │
  │  - Runs built-in OPSEC review       │
  │  - Outputs approval queue, NOT post │
  └──────────────┬──────────────────────┘
                 │  (human reviews & approves)
                 ▼
  ┌─────────────────────────────────────┐
  │         Media pipeline              │
  │  - PNG → JPG conversion (< 8 MB)   │
  │  - Upload to Supabase Storage       │
  │  - Verify public URL (HTTP 200)     │
  └──────────────┬──────────────────────┘
                 │
                 ▼
  ┌─────────────────────────────────────┐
  │    Make.com router (webhook)        │
  │  Dispatches by post_type field:     │
  │  ├── fb-photo  → FB Graph API       │
  │  ├── ig-photo  → IG Graph API       │
  │  └── fb-text   → FB Graph API       │
  └──────────────┬──────────────────────┘
                 │
                 ▼
  ┌─────────────────────────────────────┐
  │         Post ledger update          │
  │  - Mark post PUBLISHED              │
  │  - Record execution ID, timestamp   │
  └─────────────────────────────────────┘
```

---

## Key design decisions

### Never auto-publish
The hardest constraint in the system: the AI agent **never posts directly**. It produces a structured approval queue. The operator fires the post after review. This rule is enforced at three layers — the agent's system prompt, the scheduled task configuration, and the Make.com scenario design (trigger is a webhook call from the operator, not a timer).

### Idempotency via post ledger
Each post has a unique ID. Before firing, the agent checks the ledger; before staging a Make.com run, execution IDs are confirmed against Make's execution history. A post that lands in the ledger as PUBLISHED cannot be re-fired without manual override, even if the scheduler runs twice.

### OPSEC review as a pipeline stage
Content for client-managed pages goes through a structured checklist before it reaches the approval queue: no real names, no internal project codenames, no file paths, no stack details, no revenue figures, no calendar-tethered claims that would read wrong if the post fires a day late.

### Hard stop on pricing discrepancy
Image uploads go to a specific Supabase project and bucket. If the upload returns anything other than HTTP 200 + correct MIME type, the pipeline halts and reports — it does not continue to the Make.com router with a broken media URL.

---

## Repo structure

```
sias-social-automation/
  README.md                    — this file
  docs/
    architecture.md            — deeper technical design notes
    engineering-incident.md    — Supabase routing incident + root cause + fix
  make/
    router-blueprint.json      — sanitized Make.com router scenario blueprint
    fb-photo-blueprint.json    — sanitized Make.com Facebook photo post scenario
  scripts/
    upload_image.py            — Supabase image upload + validation script
```

---

## Engineering incident

See [`docs/engineering-incident.md`](docs/engineering-incident.md) for a write-up of the Supabase multi-project routing bug that hit in production, how it was diagnosed, and the architectural rule added to prevent recurrence.

---

## Status

Live. Posts fire to Facebook and Instagram on a daily cadence. The system is managed by a single operator (me) and has been running continuously since June 2026.

---

*Built independently on personal time as part of a local business marketing service venture.*
