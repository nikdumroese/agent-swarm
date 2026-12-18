- **`engineer` is this pack's sole write role for the target repo, across every run** —
  code and docs both, and only for a proposal already in `proposals/integrated/`. `architect`
  never has target-repo write access, in any run (see `architect.md`).
- If a proposal cites a plan document's own stated order (e.g. `PIVOT-PLAN.md`'s
  milestones), `engineer` follows that order — no skipping ahead, no scope beyond what the
  cited item actually specifies.
- A plan document marked immutable once implementation started (`PIVOT-PLAN.md`'s own
  header says this) is never edited for a new wedge or addendum — that gets its own new
  file. Check a plan doc's own header before touching it.
- Each run's own `OBJECTIVE.md` states whether it's scoped to docs only — `engineer` checks
  this every activation before making any code/schema/fixture change; a run that says docs
  only means exactly that, even if a follow-up change seems obviously needed.
- No role invents a competitor claim, market statistic, or customer quote not backed by a
  real citation found this run or already present in the target repo's own `research/`
  docs — flag the gap as a tension instead.
- `architect`'s plan must explicitly reconcile with what already exists in
  agent-governance/ (ledger, checks, approval gates, `PRICING.md`, `GTM.md`) — proposing to
  start over from scratch without addressing why the existing work doesn't extend is
  grounds for a `critic` objection.
- If `critic` objects that a claim has no citation, `architect`/`research` must either find
  one or remove the claim — not soften the language and keep it. This objection is **never
  optional or negotiable** — the same standing `fact_checker` has in this repo's
  `job-search` pack for a claim that doesn't trace to `PROFILE.md`.
- No role ever runs anything against a real deployment, a real customer's data, or anything
  outside this repo's own local fixtures/PGlite dir — the same boundary `job-search`'s
  `preparer` has confined to file-write. `engineer` may use Bash, but only for this repo's
  own `npm run verify`/test commands, never a deploy, a push, or a real external network
  call. No role edits `PRICING.md`'s live pricing numbers or ships a pricing/RBAC decision
  that `PIVOT-PLAN.md` §4 explicitly deferred to a real design partner — flag it as a
  tension for a human instead.
- `engineer` does not change the existing 3-value `Decision` type or replace
  `approvals`/`approvalOverrides` (`PIVOT-PLAN.md`'s own "Scope discipline") — a milestone
  proposal that requires either is a feasibility objection, not something to implement as
  asked.
- `engineer` does not build voting/quorum, does not resolve the pricing-billable-unit or
  agent-ratification open questions (thesis §4, PIVOT-PLAN.md's "Explicitly deferred") — any
  of those creeping into a milestone's implementation is grounds for a `critic` objection.
