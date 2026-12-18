---
id: P003
filed_by: designer
at: 2026-09-15T11:16:15.922696+00:00
title: Honest live early-access counter, conditionally shown near the lead form
tension_ref: None
---
Section: id="lead" (05, Early access), in app/(marketing)/page.tsx. Insert directly after the existing intro <p> (the one starting 'Tell us which agent tool...') and before the `submitted === "1"` conditional block. Render only when a server-known count is nonzero (data source: the /admin-tracked early-access signups mentioned in .agents/product-marketing.md — pass as a prop/query result into the page, e.g. `earlyAccessCount`). No synthetic number, no fallback placeholder count — if 0 or unknown, render nothing (matches research finding: honest framing only, no faked social proof).

Exact markup:
```tsx
{earlyAccessCount > 0 && (
  <p
    role="status"
    aria-atomic="true"
    className="mt-4 inline-flex items-center gap-2 rounded-full border border-hairline bg-white px-3 py-1 font-mono text-xs text-muted-line"
  >
    <span className="h-1.5 w-1.5 rounded-full bg-verified" aria-hidden="true" />
    <span className="tabular-nums">{earlyAccessCount}</span>{" "}
    {earlyAccessCount === 1 ? "team" : "teams"} already on the list
  </p>
)}
```
Rationale for exact values: reuses the identical pill shape already established by the hero's category badge (`rounded-full border border-hairline bg-white px-3 py-1 font-mono text-xs`) for visual-language consistency, but swaps `text-signal` for `text-muted-line` so it reads as a quiet, secondary signal rather than the page's primary accent (the signal blue is already overloaded — hero badge, section eyebrows, check icons — so a second unrelated use of it here would blur the accent's meaning). The `bg-verified` green dot deliberately reuses the exact color already meaning 'pass' in the FindingCard/CHECKS UI elsewhere on this page, so a visitor who's scrolled past those already reads the dot as 'good/clear' before reading the text. `tabular-nums` matches the number-formatting convention already used on the three Proof-section stats. `role="status" aria-atomic="true"` follows the ui-ux-pro-max ux-guidelines rule `contextual-live-badge-updates`: announce async count changes as one complete contextual phrase ('N teams already on the list'), never a bare `aria-live` number.
