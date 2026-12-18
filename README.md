# agent-swarm

A holocracy-inspired multi-agent swarm: independent roles, async file-based communication,
full audit-trail logging, **no central orchestrator**. Point it at a target repo and an
objective; it produces a stream of research findings, proposals, objections, and (once a
proposal clears its objection window) real code changes.

## What "no orchestrator" means here

Two layers, kept deliberately apart:

- **The mechanical substrate** (`scripts/*.py`, stdlib-only Python) does bookkeeping only —
  delivers messages to inboxes, tracks which roles are activatable, promotes a proposal from
  `open/` to `integrated/` once its objection window clears (or back to `open/` if objected
  to post-integration), appends every activation to the log, regenerates `board.md`. It
  never picks a winner or resolves a disagreement.
- **Role activations** are the actual judgment/creative work — each one is a fresh, isolated
  `claude -p` call that sees only its own charter, its unread inbox, and the current board
  snapshot. Nothing decides whose idea is better except the objection/integration process
  itself, computed purely from timestamps in `log/events.ndjson`.

## Two ways to run it

**Automated (recommended)** — `runtime/` wraps the mechanical substrate in a small
LangGraph graph: one node per activation, one deterministic conditional-edge router (a
direct import of `scripts/next.py`'s own functions — not a rewrite) that fans out to every
currently-activatable role via `Send` and loops until nothing's left. No LLM ever decides
who goes next. Nodes shell out to the already-authenticated `claude` CLI, not a separate
Anthropic API key — see `CLAUDE.md`'s Permission model section for exactly how each role is
scoped.

```bash
.venv/bin/python scripts/init_run.py my-run \
  --target /path/to/target-repo --objective "..." --pack landing-page-iteration
.venv/bin/python runtime/run.py runs/my-run --target /path/to/target-repo
```

**Manual** — dispatch one activation at a time yourself (e.g. via Claude Code's own `Agent`
tool, as the first real run of this swarm was driven):

```bash
python3 scripts/next.py runs/my-run                    # who's activatable, and why
python3 scripts/activate.py runs/my-run <role>          # bundle that role's isolated context
# → dispatch the bundle however you like; save its raw final message
python3 scripts/file_result.py runs/my-run <role> <raw_output_file>
# repeat until next.py reports no activatable roles
```

Both paths write the exact same files — `runtime/nodes.py` imports `activate.py` and
`file_result.py`'s logic directly rather than reimplementing it. `runs/my-run/board.md` is
the human-readable snapshot at any point — auto-generated, never hand-edited.

## Observability dashboard

A local "LangSmith-lite" over the swarm's own audit trail — no cloud account, since
everything it shows already exists as files:

```bash
.venv/bin/python observe/server.py runs/my-run
# open http://127.0.0.1:8765
```

Or as a real desktop app (no browser tab, no terminal to leave open) — see "Desktop app"
below.

The UI itself is a React + shadcn/ui app (`observe/frontend/`) built to
`observe/frontend/dist/`, which `server.py` serves as static files alongside its own
`/api/*` JSON routes — same server, same port, one process. If `dist/` doesn't exist (the
frontend hasn't been built yet), `server.py` falls back to serving the legacy vanilla
`index.html` so the tool still works with zero Node toolchain required:

```bash
cd observe/frontend && npm install && npm run build
```

Six views, navigated from a persistent left sidebar (not top tabs — the sidebar also
carries the app/run identity, so a page's own header can be a real title instead of
fighting for space with navigation), **Home** first and default: run controls
(`RunPanel`, moved here from Overview — not duplicated) plus a "Needs your attention"
queue — the same shape as Linear's Triage/Priority pattern, a holding view of exactly what
needs a human decision, separate from the full lists. Computed entirely from data the API
already served (no new data model): open tensions (`state.tensions.open` — previously
real, filed data that had no UI surface at all, and no way to clear one either — a pure
informational flag like "posting wants a skill not in PROFILE.md" is something only a
human can act on, no role will ever write a `proposals/done/` entry that references it, so
`scripts/next.py`'s automatic `sweep_tensions()` would never resolve it; `POST
/api/resolve_tension` → `resolve_tension()` in `server.py` is the human-initiated
equivalent — moves the file to `tensions/resolved/` with an optional note, same file-based
mechanism any role's own resolution path uses, just triggered by a person instead of a
proposal), unreviewed in-flight items, unreviewed finalized applications, and a rate-limit
warning (`/api/run/status`'s new `rate_limited` field, reading `state/rate_limited.json`)
— a positive "you're all caught up" empty state when there's genuinely nothing to do, not
a blank page. **Overview** (timeline, board,
evals — the technical/audit view now that Home owns the personal one), **Jobs** (every
posting a scout-shaped role has filed, one compact expandable row each —
`JobRow`/`JobDetailBody`, shared with Applications — grouped into Finalized (top) / In
progress / Rejected (bottom) via `groupJobs()` in `lib/jobDisplay.ts`, most-recent-first
within each group; generic across any pack whose entry role files proposals the same way
scout does), **Approvals** — in-flight items with two real actions: "Looks good" (marks
reviewed, tracked in `state/reviewed.json`, purely a UI convenience — doesn't change the
pipeline) and "Reject" (files a human objection via the exact same mechanism any role uses
— `proposals/objections/<id>/`, mechanically stopping further work on it, including
reopening an already-integrated proposal), **Applications** — just the finalized jobs,
pre-expanded (the whole point of that view is reading the application, so it doesn't make
you click twice), each file rendered as real formatted text (`MarkdownContent`,
`react-markdown`) instead of raw `# heading` / `- bullet` syntax in a `<pre>` block, with a
"Download as PDF" button when running inside the desktop app (`window.api.exportPdf` →
`preload.js` → `main.js`'s `export-pdf` IPC handler: converts the markdown to a print-ready
HTML document — `lib/resumeHtml.ts`, `marked` — renders it in a hidden offscreen
`BrowserWindow`, calls `webContents.printToPDF()`, writes the result to wherever a native
save dialog says; hidden entirely in a plain browser tab, where `window.api` doesn't
exist) — and **Analytics** (`/api/analytics`,
`build_analytics()` in `server.py`): a job-search funnel (sourced → passed screening →
drafted → finalized, with rejected as a separate dropped-out bucket, computed by folding
`build_jobs()`'s own per-job stage — no separate data model), the real objection text for
every rejection (never summarized/categorized — that would be judgment a mechanical
endpoint has no business doing), and sourced/finalized-per-day bars (a single day of data
renders as a stat tile instead of a degenerate one-bar "chart" — see
`references/choosing-a-form.md`'s rule in the `dataviz` skill). A click-through trace view
(input bundle vs. real output, including cost) works for any activation run via
`runtime/run.py`; manual dispatch activations show a graceful "no trace saved" instead of a
blank/broken view.

### Desktop app

`dashboard-app/` wraps the same dashboard in a real Electron window — no cloud backend, no
public URL, no auth to manage: the swarm's data lives as local files and only your machine
ever needs to see it. It does no rendering of its own; on launch it spawns
`observe/server.py` as a child process against the most recently modified run under
`runs/` (or `File > Open Run…` to pick another), waits for it to come up on an
automatically chosen free port, and loads it into the window. Killed on quit.

```bash
cd dashboard-app && npm install && npm start
```

`npm run dist` (electron-builder, mac target) builds a real unsigned `.app`/`.dmg` — right-click
→ Open the first time to get past Gatekeeper, since it isn't code-signed.

**Start/stop the swarm from the dashboard.** The Overview view's Run panel (`POST
/api/run/start` — `max_activations`, optional `roles` subset — and `POST /api/run/stop`,
both in `observe/server.py`) shells out to `runtime/run.py` as a tracked background
subprocess, same as running it from a terminal yourself — nothing about the mechanical
substrate changes, this is just a second way to invoke it. `Stop` kills the whole process
group (the orchestrator plus any in-flight `claude -p` subprocess), not just the parent.
`main.js` polls run status independently of the dashboard's own UI and fires a native OS
notification the moment a run you started this way finishes — click it to bring the window
forward.

## Roles are per-run, not global — "packs"

`packs/<name>/` holds one role roster (`index.tsv`) + one charter per role. A run picks its
pack at `init_run.py` time (`--pack <name>`, recorded in the run's own `.pack` file) — the
mechanical substrate reads roles from the run's pack, never a single global set. This is
what makes the swarm reusable across different kinds of work: `packs/landing-page-iteration/`
(research/copywriter/designer/engineer/critic) is one pack among however many you define,
not "the" roles.

## The objection window

A proposal auto-integrates once every other non-`engineer` role has been activated at least
once since it was filed, with no standing objection against it. No one decides a proposal is
"good enough"; the absence of a filed objection after everyone's had a turn *is* the
decision. An objection filed against an already-integrated (but not yet `done/`) proposal
mechanically reopens it — moves it back to `open/` for a fresh objection window.

## Evals

`evals/report.py runs/<id> [--json]` — real metrics computed purely from the run's own
structured log (`log/events.ndjson` + proposal/tension file state), zero API cost to run:
per-role activation volume/status/cost, the proposal lifecycle (open/integrated/done),
proposals still blocked by a standing objection, duplicate items the `dedup_key`
mechanism dropped, and the full objection matrix (who objected to whose proposal and
why) — a real per-role quality signal, not a vibe. Also served at `/api/evals` in the
`observe/` dashboard, in an "Evals" section under the board. Cost fields are `null` for
runs from before `nodes.py` started recording `cost_usd`/`num_turns` on each event —
reported honestly as unknown, never backfilled with a guess.

## Output contract

Every activation's output is validated against `schemas/contract.schema.json` (a JSON
Schema translation of `CONTRACT.md`) via `claude -p --json-schema` — no fenced-code-block
regex parsing. `file_result.py` files only what the schema allows; an unknown role/proposal
reference is dropped with a warning, not guessed at.
