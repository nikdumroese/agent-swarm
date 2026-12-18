# agent-swarm — CLAUDE.md

Holocracy-inspired multi-agent swarm. See `README.md` for the concept and quickstart,
`CONTRACT.md`/`schemas/contract.schema.json` for the output schema, `packs/<name>/*.md` for
role charters.

---

## Architecture in one paragraph

`scripts/*.py` (stdlib-only Python, no dependencies) is the mechanical substrate: it
delivers messages between mailboxes, promotes proposals from `open/` to `integrated/` once
their objection window clears (or back to `open/` on a post-integration objection), and
regenerates `board.md`. It makes zero creative or judgment calls — role-specific logic never
belongs here, only in `packs/<name>/<role>.md`. `runtime/` wraps this in a LangGraph graph
(`runtime/router.py` imports `scripts/next.py`'s functions directly — not a reimplementation)
so the same mechanics run automatically instead of by hand.

---

## Dispatch model

Two equivalent paths, same files, same mechanical substrate underneath:

- **Automated**: `.venv/bin/python runtime/run.py runs/<id> --target <repo>`. A LangGraph
  `StateGraph` with one node (`activate_role`) and one conditional-edge router
  (`runtime/router.py`, a direct port of `next.py`'s `sweep_proposals`/`sweep_tensions`/
  `activatable`) that fans out to every currently-activatable role via `Send` and loops
  until nothing's left. No LangGraph checkpointer — the run directory's files are the
  durable state; re-running against the same `run_dir` after an interruption just works.
- **Manual**: `next.py` → pick a role → `activate.py` → dispatch however you like (e.g.
  Claude Code's `Agent` tool) → `file_result.py`. Useful for one-off inspection or when you
  want to read/adjust a bundle by hand before dispatching it.

## Permission model (each role's `claude -p` invocation, `runtime/nodes.py`)

Empirically verified on this machine before adoption — do not assume CLI flag behavior,
test it (see plan history for the specific tests run):

- **Default: `--restricted --tools "<role's list>" --add-dir <target-repo>`.** `--restricted`
  ignores the permissive user-level `~/.claude/settings.json` default, removes command-running
  tools unless named, confines file tools to the working directory (+ `--add-dir`), and
  refuses `--dangerously-skip-permissions`/`bypassPermissions` outright. Confirmed: a call
  with only `Read` in `--tools` could not run `Bash` at all (not denied — not even offered).
- **Any role whose tools include `Write` or `Edit` also gets `--permission-mode acceptEdits`.**
  `--restricted` alone leaves file mutation behind an interactive prompt with no human to
  answer it in headless mode — confirmed empirically, a real "known gotcha (critical)"
  below: no write-authority role could actually write anything through the automated path
  until this was added. `acceptEdits` auto-approves Write/Edit specifically without
  loosening anything else `--restricted` enforces (Bash/WebFetch still absent unless named,
  `bypassPermissions` still refused). The write role additionally gets `--add-dir <run_dir>`
  (not just `target_repo`) so it can actually Read the proposal it's implementing — see the
  gotcha below for the full three-part story.
- **Exception: `research`** runs in default permission mode with `--allowedTools` instead —
  confirmed `--restricted` blocks `WebSearch`/`WebFetch` unconditionally, even when named in
  `--tools` (no CLI flag grants network-egress tools under `--restricted`). This matches
  `audit-swarm/scripts/run-swarm.sh`'s own existing `--allowedTools` pattern for its
  Claude-backed agent option — not a new risk, the same one already accepted there.
  `research`'s no-Bash/no-Edit boundary is therefore charter-enforced, not CLI-enforced.
- **Never `bypassPermissions`.** Confirmed both that `--restricted` explicitly refuses it and
  that `--allowedTools` alone (the initially-assumed-safe option) does *not* actually restrict
  anything on this machine — always verify a permission claim before relying on it for safety.
- `--max-budget-usd` per activation as a hard spending ceiling (`runtime/nodes.py`'s
  `BUDGET_USD_BY_ROLE`).
- `--json-schema schemas/contract.schema.json` + `--output-format json` →
  `structured_output` is an already-parsed object in the result envelope's last array item
  (`type: "result"`) — no fenced-block regex parsing in the automated path.

---

## Model cascade (per-role `model` in each pack's `config.json`)

Per the dev-root cascade convention (cheapest for classification/grading, default for
writing/analysis/code, extended only for genuine deep synthesis) — verified `--model haiku`
resolves correctly, including under `--restricted` with a scoped `--tools` list, before
adopting it:

- **`job-search/screener`** → `haiku`. Its entire job is a pass/fail check against explicit,
  already-stated criteria (comp floor, location, must-haves) — textbook classification, not
  generation.
- **`job-search/preparer`** → `haiku`. By the time a proposal reaches `preparer`, fit and
  factual accuracy are already settled; its job is packaging already-approved text into a
  file, not judgment.
- **Every other role stays `sonnet`** (the default tier): `scout` and `research` synthesize
  real search results against criteria, not just classify; `drafter`/`copywriter` generate
  tailored prose; `designer`/`critic` make visual/consistency judgment calls; `engineer`
  writes and debugs real code — the cascade table puts code and writing/analysis at the
  default tier, not below it.
- **`fact_checker` deliberately stays `sonnet`, not `haiku`**, despite looking
  classification-shaped (claim-traces-to-PROFILE.md, yes/no). Its charter calls it "the
  single highest-credibility-risk failure mode" in the pack and says its objections are
  "never optional or negotiable" — that's the one role where saving cost isn't worth trading
  away reliability, so it's pinned to the reasoning-capable tier on purpose, not left at the
  default by oversight.
- `landing-page-iteration`'s roles are unchanged (all writing/analysis/code, i.e. already at
  the tier the table says they belong at) — a pack doesn't get a cascade split just to have
  one; only classification/reformatting-shaped work moves down.
- `runtime/nodes.py`'s `DEFAULT_ROLE_CONFIG` fallback stays `sonnet` — the safe default for
  any role without an explicit `model` in its pack's `config.json`.

---

## Human-in-the-loop (observe/ dashboard's Approvals view)

A human is just another objector as far as the mechanical substrate is concerned —
`observe/server.py`'s `/api/reject` writes to `proposals/objections/<id>/` exactly like
`file_result.py` does for a role, with `role: human` in the frontmatter. No special-casing
in `next.py`'s sweep/routing logic was needed for this to work correctly. Use this pattern
for any future human-intervention feature — write to the same files roles write to, don't
add a parallel state machine.

## Verification

- `python3 scripts/next.py runs/<id>` and `status.py` must run clean (no traceback) against
  any run directory, including a freshly-`init_run`'d one with zero activations.
- `file_activation()` (`scripts/file_result.py`) must reject (not guess through) a role
  mismatch, and drop-with-warning an unknown role/proposal reference rather than filing it —
  check `log/events.ndjson` for `"status": "error"`/`"ok_with_warnings"` after a run.
- `runtime/run.py` should drain to `__end__` with zero manual intervention on a trivial
  objective before trusting it on a real one.
- For any run touching a real target repo: the run's own `--verify-cmd` is the gate on
  whether `engineer`'s change counts as implemented — never eyeball it as "probably fine."
- `observe/server.py runs/<id>` should render a real historical run's board/timeline
  correctly (works even for runs with no saved traces — those show a graceful fallback, not
  a broken drill-down).
- `evals/report.py runs/<id>` is pure computation over existing files — no API cost, so
  run it after every real run, not just when something looks off. Cost fields report
  `null`/"unknown" for pre-cost-tracking runs rather than a fabricated 0.

---

## Known gotcha (critical): no write-authority role could ever actually write, in any automated run

The most consequential bug found this session, only surfaced by actually exercising the
dashboard's new Run panel against live data (a single, cheap `preparer`-only activation) —
not found by code review or by running the mechanical scripts in isolation, both of which
looked correct. Three separate, compounding causes, all in the automated `runtime/` path
(the manual/`Agent`-tool dispatch path used earlier this session never had any of them):

1. **`--restricted` alone leaves Write/Edit gated behind an interactive permission
   prompt.** With no human present in a headless `claude -p` call, that prompt is silently
   denied — confirmed empirically: a `Write` to a path already inside `--add-dir` still
   showed up in `permission_denials`, even though `--restricted`'s own help text says file
   tools are merely "confined to" the working/add-dir paths, which reads as if that alone
   were sufficient. It isn't for a mutating tool. Fixed: `runtime/nodes.py` now also passes
   `--permission-mode acceptEdits` whenever a role's tool list includes `Write` or `Edit` —
   verified this doesn't loosen anything else `--restricted` protects (Bash still absent
   unless named, `bypassPermissions` still refused, confinement still enforced).
2. **The write role couldn't even Read the proposal it was supposed to implement.** Its
   `--add-dir` only ever pointed at `target_repo` (needed for its writes), never at
   `run_dir` (where `proposals/integrated/` actually lives) — so under `--restricted` that
   Read was structurally impossible. Fixed: `nodes.py` also adds `--add-dir <run_dir>` for
   the write role specifically.
3. **Even with real filesystem access, the write role's charter never told it *where* to
   look.** `build_bundle()` (`scripts/activate.py`) never states that `run_dir` is a
   different absolute path from the role's own working directory — a role reading its
   charter's relative-sounding `proposals/integrated/<id>-*.md` reasonably resolves that
   against its own cwd (`target_repo`), where it doesn't exist. Fixed: `build_bundle()` now
   tells the write role explicitly, with the real absolute `run_dir` path, whenever it's
   the one being activated.

Compounded, these three meant `preparer` (and by the same code path, `landing-page-iteration`'s
`engineer`) had been silently unable to finalize *anything* through `runtime/run.py` all
session — `applications/` stayed empty and `proposals/done/` stayed at 0 the entire time,
and every one of `preparer`'s own activation summaries ("no integrated proposals found",
"state mismatch: files not found") was a confident, coherent-sounding, **completely wrong**
diagnosis of a permission/path problem it had no way to see, not a real state finding. All
three fixed and verified end-to-end: a live `preparer` activation correctly read P008/P009,
wrote `resume.md`/`cover_letter.md`/`manifest.json` into `applications/`, and moved both
proposals to `proposals/done/` — the first successful automated finalization all session.

## Known gotcha (severe): a failed activation was invisible to `--max-activations`

The actual root cause of the original runaway-cost incidents this session (a run that ate
25% of a session limit, then a later one the user had to kill by hand for eating real CPU):
`runtime/nodes.py`'s `activate_role` wrote a trace file for every attempt, but only called
`append_event` (via `file_result.py`'s `file_activation`) on the **success** path. Every
failure — including a `claude -p` call that hit the account's own rate limit (a 429,
`"result": "You've hit your session limit"`) — was logged to a trace file and nowhere else.
`runtime/router.py`'s hard stop reads `len(load_events(run_dir))`, i.e. only
`events.ndjson` — so a failing activation never counted toward `--max-activations`, and the
graph just retried it again next tick, forever, with zero backoff. Confirmed directly: one
`job-search-live` run generated **over 20,000 failed activations** (all the identical 429),
consuming ~395MB of trace files, before a human had to kill the process by hand — the
"hard, mechanical bound" was never actually engaged for this entire incident.

Fixed in `runtime/nodes.py`: every failure path now calls `append_event` too (a new `fail()`
helper), so `--max-activations` genuinely counts every attempt, not just successes. Also
added a specific hard-stop for a detected rate limit (`api_error_status == 429`) via a
`run_dir/state/rate_limited.json` marker `router.py` checks first thing — retrying an active
rate limit is guaranteed to fail again, so the run stops immediately instead of burning
through the whole cap on guaranteed failures. `runtime/run.py` clears the marker at the
start of a fresh invocation (a new run = "try again now"). Each event also now carries the
real `trace` number (`"trace": trace_n`), which incidentally fixed a second, related bug:
`observe/index.html` had been *guessing* a trace number from an event's position in the
list (`events.length - i`), which only worked if every trace file had a matching event —
once thousands of untracked failures broke that 1:1 correspondence, clicking almost any
timeline item in the dashboard showed the same wrong error. Now the frontend uses the
recorded `trace` field directly instead of guessing.

## Known gotcha: write role re-firing forever on a proposal it can't act on

A live `job-search` run needed manual killing (repeated `claude -p` subprocesses eating real
CPU) even though `--max-activations` hadn't been reached. Root cause: `activatable()`'s
write-role check only asked "is anything sitting in `proposals/integrated/`", with no
concept of *kind* — `preparer` (job-search's write role) fired on every single tick, forever,
because a scout-filed posting (`filed_by: scout`) sat in `integrated/` as an intermediate
marker for `drafter`, not something `preparer` could ever finalize. Confirmed in
`log/events.ndjson`: `preparer` activated three times in five seconds, each finding nothing
to do. Fixed with an optional `write_role_triggers` list in a pack's `config.json`
(`swarmlib.write_role_triggers_for_pack`) — only an integrated proposal *filed by* one of
those roles counts as "ready to implement" for the write role. `job-search` sets
`"write_role_triggers": ["drafter"]` since `preparer` only ever finalizes a drafter's draft.
`landing-page-iteration` is unaffected (left unset = every role's proposals count, matching
its actual behavior where everything integrated genuinely becomes an `engineer` task).

## Known gotcha: non-write roles have no mechanical "act on this integrated item" trigger

Fixing the gotcha above surfaced a second, related gap. `job-search`'s `drafter` only ever
learned a posting had integrated because `preparer` happened to message it as a side effect
of its own (buggy) every-tick firing — not a real mechanical guarantee. Once that bug was
fixed, `drafter` stopped being notified of new postings at all: `activatable()` only knew
"new mail" and "objection-window duty on an *open* proposal" as triggers, neither of which
fires once a proposal has already integrated and the role already had its one open-window
pass on it. Fixed generically with an optional `role_watches` map in `config.json`
(`swarmlib.role_watches_for_pack`) — `{"drafter": ["scout"]}` means `drafter` is activatable
for any `scout`-filed integrated proposal that no other proposal's `source_proposal` field
(new optional field, mirrors `tension_ref`) yet references. A role sets `source_proposal` on
the proposal it files to mark that item as handled — see `drafter.md`'s "Marking a draft as
belonging to a posting". `landing-page-iteration` doesn't set `role_watches` (unneeded there
— `engineer` is the only role that ever acts on an integrated item, and it's already covered
by the write-role check above).

## Known gotcha: `build_jobs()` linked a posting to its *first* matching draft, not its latest

A revision draft (filed after `fact_checker` objects to the original) carries the same
`source_proposal` as the draft it supersedes — a posting can genuinely have more than one
draft on file at once. `observe/server.py`'s `build_jobs()` picked
`next(d for d in drafts if d.get("source_proposal") == pid)`, which returns whichever draft
sorts first, not the newest — for `P001` this meant the dashboard showed the *superseded*
draft's three stale objections as if they were still live, even though the real current
draft (`P008`) had already cleared with zero objections and was sitting integrated, ready
for `preparer`. Caught by actually using the rebuilt dashboard against live data, not a
hypothetical — the exact reason `run: python <ui-change>` + look at it before calling it
done matters. Fixed: gather every matching draft, take the one with the latest `at`
timestamp.

## Known gotcha: Next.js target repos

If the target repo's verify command includes `next build` (e.g. `verify:pre`) AND a `next
dev` server is running concurrently for visual verification (critic's job), the build and
the dev server's Fast Refresh both write to the same `.next/` directory and corrupt each
other — symptom is a whitescreen with a webpack module-not-found runtime error that has
nothing to do with the actual code change. Fix: `pkill -f "next dev"`, `rm -rf .next`,
restart `next dev`, before any visual verification pass that follows an `engineer`
activation. Not a swarm design bug — a real Next.js dev/build output-directory collision,
worth restarting for rather than debugging as if the code broke.

## Constraints

- Only `engineer` edits target-repo files, and only for a proposal in `proposals/integrated/`.
- `scripts/*.py` and `runtime/*.py` never contain role-specific judgment (no "if role ==
  designer, prefer X") — that belongs in `packs/<name>/<role>.md`, not the substrate.
- Never hand-edit `board.md` — `status.py` owns it and overwrites it every activation.
- No role invents a customer quote, metric, or testimonial not already in the target repo's
  own source material — flag the gap as a tension instead.
- Roles are per-run (`packs/<name>/`, recorded in the run's `.pack` file), never a single
  global roster — don't reintroduce a top-level `roles/` directory.
- Prefer editing existing files to creating new ones; don't add abstractions beyond what a
  run actually needs.
