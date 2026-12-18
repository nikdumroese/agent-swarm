"""The one node type: a single role activation. Builds the prompt via
scripts/activate.py's existing bundling logic, shells out to the
already-authenticated `claude` CLI in restricted, schema-validated headless
mode, and files the result via scripts/file_result.py's existing logic.

All judgment (what to propose, what to object to) happens inside the `claude`
subprocess. This function does no judgment of its own — it's the same
mechanical role the manual dispatch loop played earlier, just automated.

Per-role tool/model/budget/restriction settings and which role has write
authority live in each pack's own packs/<name>/config.json — never
hardcoded here as a role-name check (a second pack's write-authority role
won't be named "engineer"; landing-page-iteration's is, job-search's is
"preparer" — a fixed string here would silently be wrong for every pack but
the first one written).
"""
import json
import subprocess
import sys
from pathlib import Path

SWARM_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SWARM_ROOT / "scripts"))
from activate import build_bundle  # noqa: E402
from file_result import file_activation  # noqa: E402
from swarmlib import append_event, now_iso, pack_dir_for_run, verify_cmd_for_run  # noqa: E402

CONTRACT_SCHEMA = (SWARM_ROOT / "schemas" / "contract.schema.json").read_text()

DEFAULT_ROLE_CONFIG = {"tools": "Read,Grep,Glob", "restricted": True,
                        "model": "sonnet", "budget_usd": "1.50"}


def _load_pack_config(pack_dir: Path) -> dict:
    config_path = pack_dir / "config.json"
    if not config_path.exists():
        raise ValueError(f"pack {pack_dir.name} has no config.json (write_role + per-role tool/model/budget settings)")
    return json.loads(config_path.read_text())


def _charter_path(pack_dir: Path, role: str) -> Path:
    with open(pack_dir / "index.tsv") as f:
        next(f)
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            name, _purpose, charter = line.split("\t")
            if name == role:
                return pack_dir / charter
    raise ValueError(f"unknown role: {role}")


def _next_trace_index(run_dir: Path) -> int:
    traces_dir = run_dir / "log" / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    existing = [int(p.name.split("-", 1)[0]) for p in traces_dir.glob("*-input.md")]
    return (max(existing) + 1) if existing else 1


def activate_role(state: dict) -> dict:
    run_dir = Path(state["run_dir"]).resolve()
    swarm_root = Path(state["swarm_root"]).resolve()
    target_repo = state["target_repo"]
    role = state["role"]

    pack_dir = pack_dir_for_run(swarm_root, run_dir)
    pack_config = _load_pack_config(pack_dir)
    role_config = pack_config["roles"].get(role, DEFAULT_ROLE_CONFIG)
    write_role = pack_config.get("write_role")

    prompt = build_bundle(run_dir, role, swarm_root)
    charter_text = _charter_path(pack_dir, role).read_text()

    # Persist the input bundle for the observability dashboard's trace
    # drill-down (bundle in vs. contract out) — separate from events.ndjson,
    # which only records the output summary.
    trace_n = _next_trace_index(run_dir)
    traces_dir = run_dir / "log" / "traces"
    (traces_dir / f"{trace_n:04d}-{role}-input.md").write_text(prompt)

    cwd = target_repo if role == write_role else str(run_dir)

    cmd = ["claude", "-p", prompt, "--append-system-prompt", charter_text]
    if role_config.get("restricted", True):
        cmd += ["--restricted", "--tools", role_config["tools"], "--add-dir", target_repo]
        if "Write" in role_config["tools"] or "Edit" in role_config["tools"]:
            # --restricted alone leaves Write/Edit gated behind an interactive
            # permission prompt — with no human present in a headless `claude
            # -p` call, every such prompt is silently denied (confirmed
            # empirically: a Write to a path already inside --add-dir still
            # showed up in permission_denials). --permission-mode acceptEdits
            # auto-approves file edits while --restricted's other protections
            # stay intact (Bash/WebFetch still absent unless named, still
            # refuses bypassPermissions, still confined to the working/add-dir
            # paths — verified). Without this, no write-authority role could
            # ever actually finalize anything through this automated path: a
            # real, severe bug — applications/ stayed empty and
            # proposals/done/ stayed at 0 for every run this session, and it
            # was never the objection-window logic's fault.
            cmd += ["--permission-mode", "acceptEdits"]
        if role == write_role:
            # The write role's cwd is target_repo (so relative writes land in
            # e.g. applications/<slug>/), but build_bundle() never inlines a
            # proposal's actual body — it only lists titles in board.md. The
            # write role has to Read the real integrated proposal file itself,
            # which lives under run_dir, not target_repo. Without this, that
            # Read is impossible under --restricted and the role silently (and
            # incorrectly) concludes there's "nothing to finalize" or a
            # "state mismatch" — a real bug found from a live run: preparer
            # claimed P008/P009 weren't on disk when they plainly were,
            # because it had no filesystem access to see them at all.
            cmd += ["--add-dir", str(run_dir)]
        if role == write_role and "Bash" in role_config["tools"]:
            # acceptEdits auto-approves file edits but NOT arbitrary Bash
            # invocations — confirmed empirically: under --restricted +
            # acceptEdits, `echo hi` ran with zero denials, but the run's own
            # verify command (`npm run verify`) still showed up in
            # permission_denials every time, with no human to answer the
            # prompt. This is the same silent-block shape as the Write/Edit
            # gotcha above, just for Bash: engineer's activations kept
            # reporting "npm run verify blocked" and could never actually
            # verify a change, only guess. Fix, empirically verified: naming
            # the exact verify command via --allowedTools alongside
            # --restricted/acceptEdits auto-approves that one command without
            # loosening anything else (no bare Bash access, no other command
            # gains approval). Scoped to the write role's own verify command
            # only — never a blanket Bash allow, never bypassPermissions.
            verify_cmd = verify_cmd_for_run(run_dir)
            if verify_cmd:
                cmd += ["--allowedTools", f"Bash({verify_cmd})"]
    else:
        # --restricted blocks WebSearch/WebFetch outright even when named in
        # --tools (verified empirically — see plan doc) — a role that needs
        # them runs in default permission mode + --allowedTools instead, the
        # same tradeoff audit-swarm's own run-swarm.sh already accepts.
        cmd += ["--allowedTools", role_config["tools"]]
    cmd += [
        "--json-schema", CONTRACT_SCHEMA,
        "--output-format", "json",
        "--max-budget-usd", role_config.get("budget_usd", "1.50"),
        "--model", role_config.get("model", "sonnet"),
    ]

    output_path = traces_dir / f"{trace_n:04d}-{role}-output.json"

    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired as e:
        # An uncaught TimeoutExpired here crashes the whole LangGraph process,
        # not just this one activation — the same failure shape as the
        # documented 429 incident (an error path that never reached
        # events.ndjson, so --max-activations never saw it and the graph died
        # instead of logging a clean failure and moving on). A real trigger:
        # the write role's own `npm run verify` (tsc + vitest + next build +
        # smoke + e2e) can run long, especially if a concurrent activation is
        # also building against the same target repo (see the documented
        # Next.js .next/ collision gotcha — this is the same contention,
        # self-inflicted by two engineer activations instead of engineer vs.
        # a live `next dev`). Log it as a normal failed activation and let the
        # router's own retry/backoff handle it, instead of taking the whole
        # run down.
        log_summary = f"claude -p timed out after 900s (role={role})"
        output_path.write_text(json.dumps({
            "raw_stdout": e.stdout or "", "raw_stderr": e.stderr or "",
            "returncode": None, "result": {"status": "error", "log_summary": log_summary},
        }, indent=2))
        append_event(run_dir, {"ts": now_iso(), "role": role, "status": "error",
                                "log_summary": log_summary, "trace": trace_n})
        return {"results": [{"status": "error", "log_summary": log_summary,
                              "role": role, "trace": trace_n}]}

    def finish(result: dict) -> dict:
        output_path.write_text(json.dumps({
            "raw_stdout": proc.stdout, "raw_stderr": proc.stderr,
            "returncode": proc.returncode, "result": result,
        }, indent=2))
        return {"results": [{**result, "role": role, "trace": trace_n}]}

    def fail(log_summary: str, rate_limited: bool = False) -> dict:
        # Every attempt must land in events.ndjson, not just successes — this
        # is what --max-activations actually counts (runtime/router.py reads
        # load_events(), nothing else). Found from a real incident: a 429
        # ("session limit" rate-limit) response was only ever written to a
        # trace file, never logged here, so the graph retried it forever with
        # zero backoff and zero cap enforcement — over 18,000 failed attempts
        # in a few hours before a human had to kill the process by hand.
        append_event(run_dir, {"ts": now_iso(), "role": role, "status": "error",
                                "log_summary": log_summary, "trace": trace_n})
        if rate_limited:
            # Retrying an active rate limit is guaranteed to fail again —
            # don't just count it toward --max-activations and keep trying;
            # tell the router to stop the whole run now. See router.py.
            state_dir = run_dir / "state"
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / "rate_limited.json").write_text(json.dumps(
                {"ts": now_iso(), "role": role, "log_summary": log_summary}, indent=2))
        return finish({"status": "error", "log_summary": log_summary})

    # Try to parse stdout regardless of returncode — claude -p can exit
    # non-zero while still printing a valid result event with real
    # diagnostics (e.g. a 429 arrives as returncode 1, empty stderr, but a
    # fully-formed is_error/api_error_status result on stdout).
    result_event = None
    try:
        events = json.loads(proc.stdout)
        items = events if isinstance(events, list) else [events]
        result_event = next((i for i in items if i.get("type") == "result"), None)
    except json.JSONDecodeError:
        pass

    if result_event is None:
        if proc.returncode != 0:
            return fail(f"claude -p exited {proc.returncode}: {proc.stderr[:500]}")
        return fail("could not parse claude -p output: no result event found")

    if result_event.get("is_error"):
        rate_limited = result_event.get("api_error_status") == 429
        return fail(f"claude -p reported an error: {result_event.get('result')}",
                    rate_limited=rate_limited)

    if proc.returncode != 0:
        return fail(f"claude -p exited {proc.returncode}: {proc.stderr[:500]}")

    data = result_event.get("structured_output")
    if data is None:
        return fail("no structured_output in result (schema validation may have failed)")

    try:
        warnings = file_activation(run_dir, role, data, swarm_root, extra_event_fields={
            "cost_usd": result_event.get("total_cost_usd"),
            "num_turns": result_event.get("num_turns"),
            "trace": trace_n,
        })
    except ValueError as e:
        return finish({"status": "error", "log_summary": str(e)})

    return finish({
        "status": "ok" if not warnings else "ok_with_warnings",
        "log_summary": data.get("log_summary", ""),
        "cost_usd": result_event.get("total_cost_usd"),
        "warnings": warnings,
    })
