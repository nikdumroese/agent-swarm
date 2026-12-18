---
id: P006
filed_by: designer
at: 2026-09-15T11:23:38.637786+00:00
title: Early-access counter - real count only, hard stub ban, or don't ship
tension_ref: None
---
Supersedes P003 (blocked/superseded, not edited in place). Resolves critic's objection 0001: product-marketing.md's Current Metrics section states 0 real leads exist today, and its Honesty guardrail bars presenting fixture/placeholder numbers as real social proof. P003 left an opening ("may need a stub/TODO") that engineer could fill with a workaround. This proposal closes that opening explicitly.

Spec for engineer, binding:

1. earlyAccessCount MUST be derived, at render/request time, from the real leads table that src/leads.ts already exposes via listLeads() (the same table /admin reads, per README.md:129 and HANDOFF.md:67-70 — this is live signup data, not a fixture). Do not introduce a new data source, config flag, env var, or seed value for this number.
2. It is FORBIDDEN to render any placeholder, stub, hardcoded, seeded, rounded-up, or 'coming soon' number in the counter's place — including 0 dressed up as a friendly copy string, and including any TODO-marked literal. There is no acceptable stub. If the real count is unavailable to the component for any reason (query fails, listLeads/count helper doesn't exist yet, page is statically rendered without DB access at request time, etc.), the counter and its surrounding UI (heading, label, container) MUST NOT render at all — no fallback text, no skeleton implying a pending number, nothing. Prefer literally shipping no counter over shipping a wrong one.
3. Concretely: if adding a count() (or equivalent COUNT query) against the leads table is not trivially reachable from the marketing page component in this pass — i.e. it requires new plumbing beyond a small addition alongside the existing listLeads() call — engineer must NOT implement this feature this round. Skip it entirely and report back that it's deferred, rather than approximating with any workaround (client-side fake increment, cached/stale number presented as live, copy that implies a count without a number, etc.). This instruction is deliberately unambiguous so there is no workaround left for engineer to invent.
4. If/when a real count is wired: label it exactly for what it is (e.g. '<N> teams signed up for early access') and never round, floor-pad, or offset it — display the true integer, including 0 or 1, with no minimum-looks-good threshold.
5. Secondary, non-blocking note from critic (bg-verified reuse): I agree it's worth avoiding a third meaning for bg-verified green (already used for 'check passed' on FindingCard/proof bar and 'form submitted' on the lead-form success message). If/when this counter ships, style it with a neutral/informational token (e.g. existing muted or accent color), not bg-verified, so green stays a single semantic signal across the page. This is a style note only and does not block or gate the count-sourcing rules above — engineer may address it whenever the counter is actually implemented, including in a later round.
