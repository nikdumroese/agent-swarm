# Activation output contract

Every role activation (one subagent call playing one role, once) must end its final message
with exactly one fenced JSON block matching this shape. Nothing else in the message is
machine-read — `scripts/file_result.py` parses only this block. Free-text reasoning before it
is for the human/log trail, not for the substrate.

```json
{
  "role": "engineer",
  "read": ["mailbox/engineer/inbox/0003-from-designer.md", "board.md"],
  "messages": [
    { "to": "critic", "body": "Implemented proposal P002 (hero window-chrome treatment). Ready for review." }
  ],
  "tensions_filed": [
    { "title": "Pricing section has no visual hierarchy", "body": "All four tiers read identically; nothing signals which plan to pick." }
  ],
  "proposals": [
    { "title": "Highlight the Team tier", "body": "Give Team an inverted dark card + a 'Most teams' badge.", "tension_ref": null }
  ],
  "objections": [
    { "proposal_id": "P004", "reason": "Contradicts brand voice's 'unglamorous-on-purpose' rule — proposal adds a testimonial carousel with no real testimonials yet." }
  ],
  "implemented_proposals": ["P002"],
  "log_summary": "Implemented P002; filed one tension on pricing hierarchy."
}
```

## Field rules

- `role` — must match the role charter that was activated. `file_result.py` rejects a
  mismatch rather than guessing.
- `read` — paths (relative to the run directory) the role actually consulted this
  activation. Informational, goes straight into the log line; not otherwise validated.
- `messages` — each becomes a new file in `mailbox/<to>/inbox/`. `to` must be a role name
  from `roles/index.tsv`. A message to a role that doesn't exist is dropped and logged as an
  error, not silently ignored.
- `tensions_filed` — each becomes a new file in `tensions/open/`. A tension is a gap between
  current and potential reality — anyone can file one, nobody needs permission.
- `dedup_key` (optional, on `tensions_filed`/`proposals` items) — a stable identity for an
  external item (e.g. a job posting's canonical URL) for packs whose roles reprocess a
  stream across repeated runs of the same run directory (a scheduled job-search run,
  a recurring deal-monitoring run). If a key was already seen (`state/seen.json`,
  mechanical, not judgment), `file_result.py` skips filing that item again — logged as a
  dropped duplicate, not an error. Omit it for packs with no repeating-stream concept
  (a proposal to redesign a landing-page section doesn't need one).
- `proposals` — each becomes a new file in `proposals/open/` with an auto-assigned ID
  (`P001`, `P002`, ...). `tension_ref` is optional — a proposal doesn't have to trace back to
  a filed tension, but usually should. `source_proposal` (optional) names the ID of another
  proposal this one is *acting on* (e.g. a drafted application naming the job posting
  proposal it's for) — this is what lets the mechanical substrate know a role has already
  responded to an integrated item, so it stops flagging that role as having outstanding work
  on it. Only meaningful for packs that configure `role_watches` in `config.json`.
- `objections` — references an existing proposal by ID, in `open/` or `integrated/`. An
  objection against an `open/` proposal blocks it from auto-integrating. An objection against
  an `integrated/` (not yet `done/`) proposal mechanically moves it back to `open/` — it has
  to clear a fresh objection window before `engineer` can resume it. `file_result.py` doesn't
  adjudicate whether an objection was "in scope" — it just records which role objected and
  why, and moves the file; the filing role's next activation decides whether to revise.
- `implemented_proposals` — **engineer only.** Proposal IDs from `proposals/integrated/`
  that this activation actually shipped (verification gate passed). Moves them to
  `proposals/done/`, which is what lets a referenced tension resolve.
- `log_summary` — one line, goes verbatim into `log/progress.log`.

## Non-negotiable

`file_result.py` does no judgment. If the JSON doesn't parse, or a referenced role/proposal
doesn't exist, it logs the activation as `error` and stops — it never guesses what was
meant.
