# Objective — landing-page-round2

**Target repo:** /Users/nik/Documents/dev/agent-governance
**Verification command (run by `engineer` in the target repo before a proposal counts as implemented):** `npm run verify:pre`

## Goal

Round 2 of iterating on the marketing landing page at app/(marketing)/page.tsx. Round 1 (done manually, not by this swarm) fixed the type system (serif->IBM Plex Sans), added window-chrome product mockups, numbered Swiss-style sections, and a highlighted pricing tier. Find and propose further research-backed copy and design improvements. Read .agents/product-marketing.md for brand voice and audience before proposing copy. Engineer implements only what clears the objection window.

## Hard stops

- `engineer` is the only role that may write to the target repo, and only for a proposal
  already in `proposals/integrated/`.
- No role invents a customer quote, metric, or testimonial not already present in the
  target repo's own source material — flag the gap instead.
- If the verification command fails after an edit and can't be fixed by a minimal follow-up,
  `engineer` objects to reopen the proposal rather than shipping a broken build.
