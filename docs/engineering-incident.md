# Engineering Incident: Supabase Multi-Project Routing Bug

**Date:** June 2026  
**Severity:** Production — post held, not corrupted  
**Resolution time:** ~15 minutes from detection to fix  

---

## What broke

The social poster pipeline uploads images to a specific Supabase Storage bucket before firing the Make.com router. During a live posting run, the upload step returned an **HTTP 403**.

The post was held immediately — the pipeline is designed to halt on any non-200 upload response rather than proceed to the router with a broken or missing media URL.

---

## How I diagnosed it

The error was a 403 from Supabase's Storage API on a plain `POST` to the bucket endpoint. Two Supabase connectors are active in my environment (one for a separate project, one for the marketing service). The pipeline had no explicit rule pinning it to the correct project.

I had reached the first available connector, which exposed a **different project** (different project ref in the URL). That project's `sias-social-images` bucket either didn't exist or had no INSERT policy for the anon key — hence the 403.

Confirmed by checking the project URL in the connector response. The SIAS social bucket lives on a specific project (`wadmilgjeiaiofyfpour`). I was hitting a different one.

Key diagnostic steps:
1. Checked the HTTP status and response body — 403, no additional error detail from RLS
2. Checked the project URL returned by the connector — didn't match the known SIAS project ref
3. Verified the correct project URL against the bucket name and anon key
4. Re-ran the upload against the correct connector — HTTP 200, `Content-Type: image/jpeg`, public URL confirmed

---

## What I changed

**Immediate fix:** re-ran the upload explicitly against the correct Supabase connector (scoped to the SIAS project). Post fired successfully.

**Architectural fix:** added an explicit rule to the system — the social poster always confirms the project URL reads the correct project ref before any upload. If two connectors are active, the SIAS connector is identified by its project URL, not by position or availability order.

**Process fix:** documented the rule in the system's configuration notes so it survives across sessions and engines. Any future operator or agent running the pipeline has the project ref to verify against as an explicit constraint, not institutional memory.

---

## What I learned

**Same-service connectors are not interchangeable.** When two instances of the same service (Supabase, in this case) are connected, nothing in the environment guarantees which one gets used. Code that assumes "the Supabase connector" will get "the right Supabase project" will fail silently or with a confusing error when a second connector is present.

The fix pattern generalizes: any pipeline step that depends on a specific external resource (a particular database, bucket, account, or API scope) should verify the resource identity explicitly at the start of that step — not infer it from which connector happens to be available.

**Hold, don't patch.** The right call when the upload 403'd was to stop and diagnose rather than hunt for a service-role key or temporarily relax the bucket's RLS policy. Either of those would have unblocked the immediate post but introduced a larger security surface or masked the root cause. A 15-minute hold for a correct diagnosis beats a 2-minute workaround that creates a new problem.

---

## Prevention

- Project URL verification added as a pre-upload assertion in the pipeline
- Rule ratified in system configuration: SIAS uploads go to the SIAS project only; project ref is confirmed before every upload run
- No service-role keys in the pipeline — anon key + RLS INSERT policy is the correct trust boundary for this use case
