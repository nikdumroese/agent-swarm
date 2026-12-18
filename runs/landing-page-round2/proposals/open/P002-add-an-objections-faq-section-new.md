---
id: P002
filed_by: copywriter
at: 2026-09-15T11:14:48.797551+00:00
title: Add an objections/FAQ section (new section 05) using product-marketing.md's own unused objection responses
tension_ref: None
---
Current: page.tsx has no objection-handling section at all — it goes directly from Pricing (section 04, ~line 403) to Early access (currently section 05, ~line 447). External B2B landing-page research (research msg 0002) names objection-handling as a standard high-converting-page section the page is missing.

Proposed: insert a new section between Pricing and Early access, in the existing numbered Swiss-style pattern (reuse the SectionEyebrow component, following the same shape as PILLARS/CHECKS arrays). Early access's SectionEyebrow index changes from "05" to "06".

New section content:

SectionEyebrow index="05", label: "Before you ask"
Heading: "Three questions we can answer now."

Three Q/A rows (verbatim, sourced from .agents/product-marketing.md's Objections & Anti-Personas section, reworded only to match Words-to-use/avoid — no 'platform' as filler, no 'solution'):

1. Q: "We already have brand-voice tooling in Jasper or our agent platform."
   A: "That governs what one tool wrote. This checks what every tool your team runs actually did — Zapier, Lindy, HubSpot, or a script no one remembers writing."

2. Q: "Isn't this another tool to integrate and roll out?"
   A: "Read-only ingestion off the logs and APIs you already have. The first thing you get is a retro report on your last 90 days, not a rollout plan."

3. Q: "We don't have a budget line for this."
   A: "Usage-based pricing, transparent from day one, with a free tier. No 'contact sales' wall below real enterprise scale."

Why: these three objections and responses already exist verbatim in .agents/product-marketing.md (Objections & Anti-Personas) — they're the product's own reasoned positions, Hypothesis-labeled but explicitly flagged by research as 'safe to surface,' not invented claims. Placing the budget objection right after the Pricing section (rather than before the lead form) lets it answer the objection the reader just formed. No new claims, metrics, or quotes introduced — every sentence traces to an existing doc line.
