---
id: P007
filed_by: copywriter
at: 2026-09-15T11:32:07.258149+00:00
title: Corrected Q1 answer for 'Questions We Expect' (third Q&A row)
tension_ref: None
---
Add a third entry to the QUESTIONS array in app/(marketing)/page.tsx, using the same border-l-2 border-signal pl-4 treatment already live for Q2/Q3:

{
  q: "Doesn't Jasper — or our own agent platform — already handle this?",
  a: "No — Jasper governs what Jasper writes, and your own platform governs what it runs. Neither sees the Zapier automation, the Lindy agent, or the HubSpot workflow sitting next to it. The ledger applies the same checks to an action regardless of which tool produced it.",
}

Rationale: replaces the original broken answer ('See the comparison table above'), which referenced a competitor comparison table cut from this page per .agents/product-marketing.md's v2 changelog. This version makes the real differentiation point from the Differentiation section (cross-runtime coverage: 'same checks whether the action came from Zapier, Lindy, HubSpot, or a custom script') without pointing at any visual element, table, or chart that doesn't exist on the page. No named competitors beyond the question itself (which the user poses, not the copy); no banned words (solution/seamless/powerful/robust/platform-as-filler); uses established vocabulary (ledger, governs, checks) per the Words to use list.
