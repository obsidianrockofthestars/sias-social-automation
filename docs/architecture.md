# Architecture — SIAS Social Automation

## Overview

The system has four logical layers: content generation, approval gate, media pipeline, and distribution. Each layer is independently replaceable; the Make.com router is the only piece that touches multiple downstream platforms.

---

## Content generation layer

A Claude AI agent runs on a daily schedule. Its job is to produce a human-readable approval queue — not to publish.

**Inputs:**
- Content calendar (a markdown file with pending post IDs, captions, associated image filenames, target accounts, and post type)
- Post ledger (to check which IDs are already PUBLISHED or PENDING)
- Voice profile config (per-account tone, style constraints, OPSEC rules)

**Outputs:**
- Formatted approval queue listing: post ID, platform, caption draft, image filename, target account, recommended slot
- Flag for any post that fails OPSEC review (holds for human edit before it can be approved)

The agent does not call Make.com, does not upload images, and does not write to the ledger. It only reads and drafts.

---

## Approval gate

Manual. The operator reviews the queue output, edits any flagged items, then explicitly calls the media pipeline and router for each approved post. There is no timer or auto-advance that can bypass this gate.

This is a deliberate architectural choice, not a missing feature. Autonomous publishing of content for third-party business clients carries compliance, brand, and relationship risk that outweighs the convenience of full automation.

---

## Media pipeline

Before a post reaches the router, its image (if any) must be in cloud storage with a verified public URL.

**Steps:**
1. Source image (PNG from AI generation or curated library) is converted to JPEG
2. File size is checked — must be under the platform upload cap (8 MB)
3. Image is uploaded to Supabase Storage via a plain HTTP POST to the bucket's object endpoint
   - Uses anon key + RLS INSERT policy (no service role key in the pipeline)
   - No `x-upsert` header — INSERT only, to avoid hitting a missing UPDATE policy
4. Returned URL is fetched to confirm HTTP 200 and `Content-Type: image/jpeg`
5. If any step fails, pipeline halts and reports — the router is never called

The public URL is passed as a parameter to the Make.com router call.

---

## Make.com router (distribution layer)

A single Make.com scenario receives a webhook POST from the operator with:

```json
{
  "post_type": "fb-photo",
  "target_account": "account-slug",
  "message": "Caption text here",
  "media_url": "https://storage.example.com/bucket/path/image.jpg"
}
```

The router reads `post_type` and dispatches to the appropriate child scenario via `StartSubscenario`. Each child scenario is responsible for exactly one platform call.

**Why a router instead of one scenario per post type?**
- Single webhook endpoint simplifies the operator's firing step
- Adding a new platform (e.g., Threads, LinkedIn) only requires a new child scenario and a new router branch — the upstream pipeline does not change
- Execution history is centralized at the router, making idempotency checks easier

**Child scenarios (current):**
- `fb-photo` — Facebook Graph API `/{page-id}/photos`, POST with `url` + `message`
- `fb-text` — Facebook Graph API `/{page-id}/feed`, POST with `message`
- `ig-photo` — Instagram Graph API `/{ig-user-id}/media` (create container) → `/{ig-user-id}/media_publish`

---

## Post ledger

A simple append-only log (markdown table + Supabase rows) tracking:

| Field | Purpose |
|---|---|
| post_id | Unique identifier from the content calendar |
| status | PENDING / PUBLISHED / FAILED |
| platform | fb-photo, ig-photo, etc. |
| execution_id | Make.com execution ID (from router response) |
| fired_at | ISO 8601 timestamp |

Before any post is approved for firing, the agent checks the ledger for the post ID. Before the router is called, the operator confirms the ID is not already PUBLISHED. This two-layer check prevents duplicate posts across retries and catch-up runs.

---

## Failure modes and handling

| Failure | Detection | Response |
|---|---|---|
| Image upload 403 (wrong project / RLS miss) | HTTP status check | Halt, report project URL + status; do not proceed to router |
| Image upload 200 but wrong MIME type | Content-Type header check | Halt, re-convert and retry |
| Router returns no body | Known Make behavior | Confirm via Make execution history (status field), not response body |
| FB video description flagged by community standards | Platform error | Caption re-write: avoid numeric strings in video descriptions |
| Make FB connection expiry (OAuth 90-day token) | Calendar reminder | Reauthorize in Make Connections before expiry |
| Duplicate post risk | Ledger check + execution ID confirm | Block re-fire; require manual ledger override |

---

## What I would change if scaling this

1. **Replace the markdown ledger with a proper database table** — flat file works for one operator, breaks with concurrency
2. **Add a staging environment** — currently tested against the live Make.com free tier; a sandbox scenario set would allow blue/green deploys of prompt or scenario changes
3. **Structured logging to a sink** — right now execution tracking lives in Make's history UI and a markdown file; a structured log to Supabase or a logging service would enable alerting and trend analysis
4. **Webhook auth** — the router webhook currently relies on obscurity (unguessable URL); adding an HMAC signature header would be the right production hardening step
