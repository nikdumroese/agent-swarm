#!/usr/bin/env python3
"""Local observability dashboard — a "LangSmith-lite" over the swarm's own
audit trail. No cloud account, no new dependency: everything it serves
already exists as files in a run directory (events.ndjson, mailboxes,
tensions, proposals, board.md, and — for runs executed via runtime/run.py —
per-activation input/output traces).

Usage: python3 observe/server.py <run_dir> [port]
"""
import http.server
import json
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"
# mimetypes' built-in table is platform-dependent and can miss these on some
# systems (notably .woff2) — pin the ones the built React bundle actually uses.
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("image/svg+xml", ".svg")

SWARM_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SWARM_ROOT / "scripts"))
sys.path.insert(0, str(SWARM_ROOT / "evals"))
from next import activatable, sweep_proposals, sweep_tensions  # noqa: E402
from swarmlib import (  # noqa: E402
    load_events, now_iso, pack_dir_for_run, read_frontmatter, role_names,
    write_frontmatter, write_role_for_pack, write_role_triggers_for_pack, role_watches_for_pack,
)
from report import compute_report  # noqa: E402

URL_RE = re.compile(r"https?://\S+")
TARGET_RE = re.compile(r"^\*\*Target:\*\*\s*(\S+)", re.MULTILINE)


def _clean_url(url: str) -> str:
    return url.rstrip(".,;:)")


def _target_repo_for_run(run_dir: Path) -> Path | None:
    """The target repo a run points at, parsed from its own OBJECTIVE.md
    (`**Target:** /path/to/repo`) rather than passed as a separate CLI flag —
    the run directory is already self-describing, no need to duplicate it."""
    objective = run_dir / "OBJECTIVE.md"
    if not objective.exists():
        return None
    m = TARGET_RE.search(objective.read_text())
    return Path(m.group(1)).expanduser() if m else None


def _applications_index(target_repo: Path | None) -> dict:
    """{posting_id: {company, role, resume, cover_letter}} built from every
    applications/<slug>/manifest.json preparer has written — the manifest is
    the reliable link back to a posting; matching on folder-name text alone
    would be the same fragile guessing build_jobs() already avoids for the
    posting<->draft link."""
    out = {}
    if target_repo is None:
        return out
    apps_dir = target_repo / "applications"
    if not apps_dir.exists():
        return out
    for d in apps_dir.iterdir():
        manifest_path = d / "manifest.json"
        if not manifest_path.exists():
            continue
        try:
            manifest = json.loads(manifest_path.read_text())
        except json.JSONDecodeError:
            continue
        posting_id = manifest.get("posting_id")
        if not posting_id:
            continue
        content = {}
        for f in manifest.get("files", []):
            fp = d / f
            if fp.exists():
                content[f] = fp.read_text()
        out[posting_id] = {
            "company": manifest.get("company"), "role": manifest.get("role"),
            "draft_proposal_id": manifest.get("draft_proposal_id"),
            "path": str(d), "files": content,
        }
    return out

RUN_DIR: Path = None  # set in main()

# ---------- run control: start/stop runtime/run.py as a background subprocess ----------
_run_lock = threading.Lock()
_run_state = {
    "process": None,       # subprocess.Popen | None
    "started_at": None,
    "max_activations": None,
    "roles": None,         # list[str] | None (None = all roles)
    "output": [],           # last N combined stdout/stderr lines
    "returncode": None,
}
_RUN_OUTPUT_CAP = 200


def _venv_python() -> Path:
    p = SWARM_ROOT / ".venv" / "bin" / "python"
    if not p.exists():
        raise RuntimeError(f"no venv Python at {p} — set up agent-swarm/.venv first (see README)")
    return p


def _drain_run_output(proc: subprocess.Popen):
    for line in proc.stdout:
        with _run_lock:
            _run_state["output"].append(line.rstrip("\n"))
            if len(_run_state["output"]) > _RUN_OUTPUT_CAP:
                _run_state["output"] = _run_state["output"][-_RUN_OUTPUT_CAP:]
    proc.wait()
    with _run_lock:
        _run_state["returncode"] = proc.returncode


RUN_CMD_RE = re.compile(r"--max-activations\s+(\d+)")
RUN_ROLES_RE = re.compile(r"--roles\s+(\S+)")


def _line_is_for_run(line: str, run_dir: Path) -> bool:
    """Whether a ps line is a run of this run directory.

    Matching on the absolute path alone missed every run started from a shell,
    because `runtime/run.py runs/job-search-live ...` puts a *relative* path on the
    command line. The dashboard then showed "idle" while a run was plainly going —
    it only ever recognised runs it had spawned itself. Accept the relative form too.
    """
    if str(run_dir) in line:
        return True
    return f"{run_dir.parent.name}/{run_dir.name}" in line


def _other_swarm_runs(run_dir: Path) -> list[dict]:
    """Swarm runs active on this machine for *other* run directories.

    Two runs against the same directory double-activate every role and double the
    cost, and two runs against different directories still share one session quota.
    Neither is visible from inside a dashboard pinned to a single run, so this
    surfaces them rather than leaving the first sign of trouble to be the bill.
    """
    try:
        out = subprocess.run(["ps", "-axo", "pid=,etime=,command="],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return []
    seen, others = set(), []
    for line in out.splitlines():
        if "runtime/run.py" not in line or "/bin/zsh" in line or " grep " in line:
            continue
        parts = line.strip().split(None, 2)
        if len(parts) < 3 or not parts[0].isdigit():
            continue
        pid, etime, rest = parts
        m = re.search(r"runtime/run\.py\s+(\S+)", rest)
        if not m:
            continue
        name = Path(m.group(1)).name
        if _line_is_for_run(line, run_dir) or (pid, name) in seen:
            continue
        seen.add((pid, name))
        others.append({"pid": int(pid), "run": name, "started_at": _started_at_from_etime(etime)})
    return others


def _line_is_for_run_any(ps_out: str, run_dir: Path) -> bool:
    return any("runtime/run.py" in ln and _line_is_for_run(ln, run_dir)
               for ln in ps_out.splitlines())


def build_fanout(run_dir: Path, limit: int = 60) -> dict:
    """Reconstruct the router's ticks: which roles were dispatched together.

    This is the one thing the activation list can't show. The router fans out to
    every activatable role at once via Send, so a "tick" is a set of roles running
    in parallel — and reading events top to bottom makes that look sequential.

    Grouped by when each activation's input bundle was written, not by the trace
    number. Roles dispatched in one tick usually share a trace number, but not
    always, and the counter restarts across invocations so numbers collide between
    runs. The input file's mtime is the moment the dispatcher actually launched
    that role, which is exactly the thing being visualised.
    """
    traces = run_dir / "log" / "traces"
    if not traces.exists():
        return {"ticks": [], "roles": []}

    dispatched = []
    for p in traces.glob("*-input.md"):
        stem = p.name[: -len("-input.md")]
        n_str, _, role = stem.partition("-")
        if not n_str.isdigit() or not role:
            continue
        try:
            dispatched.append({"n": int(n_str), "role": role, "at": p.stat().st_mtime,
                               "done": (traces / f"{stem}-output.json").exists()})
        except OSError:
            continue
    if not dispatched:
        return {"ticks": [], "roles": []}
    dispatched.sort(key=lambda d: (d["at"], d["n"]))

    # Everything launched inside this window is one fan-out. The dispatcher writes
    # all of a tick's bundles back to back, and the next tick can't start until the
    # slowest role in this one returns (seconds at minimum), so the gap between
    # ticks is far larger than the gap within one.
    # A role appearing twice is proof the window over-merged: the router sends at
    # most one activation per role per tick, so a repeat must belong to the next
    # one. Without this, a dense stretch collapsed into a single "tick" of 14 with
    # fact_checker in it five times — which would have made the whole picture a lie.
    TICK_WINDOW = 2.0
    ticks, current = [], [dispatched[0]]
    for d in dispatched[1:]:
        same_tick = (d["at"] - current[-1]["at"] <= TICK_WINDOW
                     and d["role"] not in {c["role"] for c in current})
        if same_tick:
            current.append(d)
        else:
            ticks.append(current)
            current = [d]
    ticks.append(current)

    by_key = {}
    for e in load_events(run_dir):
        if e.get("trace") is not None and e.get("role"):
            by_key[(e["trace"], e["role"])] = e

    out = []
    for i, tick in enumerate(ticks[-limit:], start=max(1, len(ticks) - limit + 1)):
        acts = []
        for d in tick:
            e = by_key.get((d["n"], d["role"]), {})
            acts.append({
                "role": d["role"], "trace": d["n"],
                "status": e.get("status") or ("running" if not d["done"] else "unknown"),
                "cost_usd": e.get("cost_usd"),
                "summary": (e.get("log_summary") or "")[:200],
                "proposals_filed": e.get("proposals_filed"),
                "objections_filed": e.get("objections_filed"),
            })
        out.append({
            "index": i,
            "at": datetime.fromtimestamp(tick[0]["at"], tz=timezone.utc).isoformat(),
            "width": len(acts),
            "activations": sorted(acts, key=lambda a: a["role"]),
        })

    try:
        roles = role_names(pack_dir_for_run(SWARM_ROOT, run_dir))
    except Exception:  # noqa: BLE001
        roles = sorted({d["role"] for d in dispatched})
    return {"ticks": out, "roles": roles}


def list_packs(runs: list[dict] | None = None) -> list[dict]:
    """Every pack under packs/, with its roles. A pack is the reusable part
    (who the roles are and what they may do); a run is one application of a
    pack to one target.

    `runs` is passed in rather than recomputed per pack: building it shells out
    to `ps` for every run, and this endpoint is polled."""
    packs_dir = SWARM_ROOT / "packs"
    if not packs_dir.exists():
        return []
    runs = _runs_index() if runs is None else runs
    out = []
    for d in sorted(packs_dir.iterdir()):
        if not d.is_dir():
            continue
        try:
            roles = role_names(d)
        except Exception:  # noqa: BLE001 — a malformed pack shouldn't hide the rest
            roles = []
        out.append({"name": d.name, "roles": roles,
                    "runs": [r["id"] for r in runs if r["pack"] == d.name]})
    return out


def _pack_for_run(run_dir: Path) -> str | None:
    try:
        return pack_dir_for_run(SWARM_ROOT, run_dir).name
    except Exception:  # noqa: BLE001
        return None


def _runs_index() -> list[dict]:
    """Every run on disk, with enough to render a picker: which pack it uses,
    what it targets, whether something is running against it right now, and how
    far along it is. Deliberately cheap — no trace parsing, just frontmatter and
    a directory listing, since this is polled."""
    runs_dir = SWARM_ROOT / "runs"
    if not runs_dir.exists():
        return []
    try:
        ps_out = subprocess.run(["ps", "-axo", "command="], capture_output=True,
                                text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        ps_out = ""
    out = []
    for d in sorted(runs_dir.iterdir()):
        if not d.is_dir() or not (d / "OBJECTIVE.md").exists():
            continue
        objective = (d / "OBJECTIVE.md").read_text()
        goal = ""
        m = re.search(r"^##\s*Goal\s*\n+(.+?)(?:\n\n|\Z)", objective, re.S | re.M)
        if m:
            goal = " ".join(m.group(1).split())[:280]
        target = TARGET_RE.search(objective)
        proposals = d / "proposals"
        counts = {sub: len(list((proposals / sub).glob("*.md")))
                  for sub in ("open", "integrated", "done")
                  if (proposals / sub).exists()}
        events = d / "log" / "events.ndjson"
        out.append({
            "id": d.name,
            "path": str(d),
            "pack": _pack_for_run(d),
            "target": target.group(1) if target else None,
            "goal": goal,
            "running": _line_is_for_run_any(ps_out, d),
            "activations": sum(1 for _ in events.open()) if events.exists() else 0,
            "open_tensions": len(list((d / "tensions" / "open").glob("*.md")))
                             if (d / "tensions" / "open").exists() else 0,
            "proposals": counts,
            "last_activity": datetime.fromtimestamp(
                max((p.stat().st_mtime for p in (events, d / "board.md") if p.exists()), default=d.stat().st_mtime),
                tz=timezone.utc).isoformat(),
        })
    return sorted(out, key=lambda r: r["last_activity"], reverse=True)


def create_run(run_id: str, pack: str, target: str, objective: str) -> Path:
    """Scaffold a new run via the existing scripts/init_run.py rather than
    reimplementing the skeleton here — that script already knows how to seed
    the entry role's inbox and render the first board, and it stays the single
    definition of what a run directory is."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,63}", run_id or ""):
        raise ValueError("run id must be lowercase letters, numbers and dashes")
    if (SWARM_ROOT / "runs" / run_id).exists():
        raise ValueError(f"run '{run_id}' already exists")
    if not (SWARM_ROOT / "packs" / pack).is_dir():
        raise ValueError(f"no pack named '{pack}'")
    target_path = Path(target).expanduser()
    if not target_path.is_dir():
        raise ValueError(f"target directory does not exist: {target_path}")
    if not (objective or "").strip():
        raise ValueError("objective is required")

    proc = subprocess.run(
        [sys.executable, str(SWARM_ROOT / "scripts" / "init_run.py"), run_id,
         "--target", str(target_path.resolve()), "--objective", objective.strip(), "--pack", pack],
        capture_output=True, text=True, cwd=SWARM_ROOT)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "init_run.py failed").strip()[-500:])
    return SWARM_ROOT / "runs" / run_id


def create_pack(name: str, copy_from: str) -> Path:
    """A new pack is a copy of an existing one, not a blank directory.

    A pack is only meaningful if its roles have real charters, a coherent
    division of authority and a write role wired into config.json. Generating
    that from a name would produce something that looks like a pack and doesn't
    work. Copying a known-good pack gives a runnable starting point to edit.
    """
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,63}", name or ""):
        raise ValueError("pack name must be lowercase letters, numbers and dashes")
    dest = SWARM_ROOT / "packs" / name
    if dest.exists():
        raise ValueError(f"pack '{name}' already exists")
    src = SWARM_ROOT / "packs" / copy_from
    if not src.is_dir():
        raise ValueError(f"no pack named '{copy_from}' to copy from")
    shutil.copytree(src, dest)
    readme = dest / "PACK_NOTES.md"
    readme.write_text(
        f"# {name}\n\nCopied from the `{copy_from}` pack on {now_iso()[:10]}.\n\n"
        f"Before running this, edit for the new purpose:\n\n"
        f"- Each role's `.md` charter: purpose, domain, authority, hard limits.\n"
        f"- `config.json`: which role holds write authority (`write_role`), what\n"
        f"  triggers it (`write_role_triggers`), `role_watches`, and each role's\n"
        f"  tools/model/budget.\n"
        f"- `HARDSTOPS.md`: the constraints that apply to every role here.\n\n"
        f"The roles are still {copy_from}'s until you change them. Running it as-is\n"
        f"will do {copy_from}'s job against your new target.\n")
    return dest


def _find_run_process(run_dir: Path):
    """The runtime/run.py process for this run directory, found by scanning
    process command lines rather than trusting this server's own in-memory
    handle. A run is spawned with start_new_session=True so it deliberately
    outlives the dashboard — meaning after a dashboard restart the in-memory
    handle is gone while the run is very much still going. Reading the real
    process (and its --max-activations, straight off the command line) is the
    only way to report honest progress in that case."""
    try:
        out = subprocess.run(["ps", "-axo", "pid=,etime=,command="], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001 — ps missing/blocked shouldn't take the endpoint down
        return None
    for line in out.splitlines():
        if "runtime/run.py" not in line or not _line_is_for_run(line, run_dir):
            continue
        parts = line.strip().split(None, 2)
        if len(parts) < 3 or not parts[0].isdigit():
            continue
        pid_str, etime, rest = parts
        max_m = RUN_CMD_RE.search(rest)
        roles_m = RUN_ROLES_RE.search(rest)
        started = _started_at_from_etime(etime)
        return {
            "pid": int(pid_str),
            "max_activations": int(max_m.group(1)) if max_m else None,
            "roles": roles_m.group(1).split(",") if roles_m else None,
            "started_at": started,
        }
    return None


def _started_at_from_etime(etime: str):
    """ps elapsed time ([[dd-]hh:]mm:ss) back into a start timestamp. Used
    only for an adopted run, where this server has no start time of its own
    to work from — and without one, every stale trace file from an older run
    would look like it's in flight right now."""
    try:
        days = 0
        if "-" in etime:
            d, _, etime = etime.partition("-")
            days = int(d)
        bits = [int(x) for x in etime.split(":")]
        while len(bits) < 3:
            bits.insert(0, 0)
        hours, mins, secs = bits[-3], bits[-2], bits[-1]
        elapsed = days * 86400 + hours * 3600 + mins * 60 + secs
    except ValueError:
        return None
    return datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - elapsed, tz=timezone.utc).isoformat()


def _in_flight_activations(run_dir: Path, since_iso: str | None, roles: list[str] | None = None):
    """Activations dispatched but not yet finished. runtime/nodes.py writes
    each activation's input bundle to log/traces/ before launching `claude -p`
    and its output only once the call returns — so an input file with no
    matching output is a role that is running right now. Nothing else on disk
    records this; events.ndjson only gets an entry after an activation ends."""
    traces = run_dir / "log" / "traces"
    if not traces.exists():
        return []
    cutoff = 0.0
    if since_iso:
        try:
            cutoff = datetime.fromisoformat(since_iso).timestamp() - 5  # small clock-skew margin
        except ValueError:
            cutoff = 0.0
    out = []
    for p in traces.glob("*-input.md"):
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        # Stale inputs from an earlier crashed run would otherwise show as
        # permanently "in flight".
        if mtime < cutoff:
            continue
        stem = p.name[: -len("-input.md")]
        if (traces / f"{stem}-output.json").exists():
            continue
        n_str, _, role = stem.partition("-")
        # The dispatcher writes an input bundle for every activatable role, then
        # `--roles` drops the ones this invocation isn't running. Those dropped
        # roles never produce an output file, so without this they'd read as
        # in-flight forever — a run restricted to two roles would permanently
        # claim the other three were working.
        if roles and role not in roles:
            continue
        out.append({
            "n": int(n_str) if n_str.isdigit() else None,
            "role": role,
            "started_at": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat(),
        })
    return sorted(out, key=lambda x: x["n"] or 0)


def start_run(run_dir: Path, max_activations: int, roles: list | None):
    with _run_lock:
        if _run_state["process"] is not None and _run_state["process"].poll() is None:
            raise RuntimeError("a run is already in progress — stop it first")
        target_repo = _target_repo_for_run(run_dir)
        if target_repo is None:
            raise RuntimeError(f"{run_dir}/OBJECTIVE.md has no '**Target:**' line — can't determine the target repo")
        cmd = [str(_venv_python()), "runtime/run.py", str(run_dir),
               "--target", str(target_repo), "--max-activations", str(max_activations)]
        if roles:
            cmd += ["--roles", ",".join(roles)]
        # A new session/process group, not just a new process — so Stop can
        # kill the whole tree (run.py plus any in-flight `claude -p` it
        # spawned), not just the orchestrator while a real subprocess keeps
        # running (and billing) in the background. Same class of problem as
        # the rate-limit runaway found earlier this session, avoided here by
        # construction instead of relying on someone noticing.
        proc = subprocess.Popen(cmd, cwd=SWARM_ROOT, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, start_new_session=True)
        _run_state.update(process=proc, started_at=now_iso(), max_activations=max_activations,
                           roles=roles, output=[], returncode=None)
    threading.Thread(target=_drain_run_output, args=(proc,), daemon=True).start()


def stop_run():
    with _run_lock:
        proc = _run_state["process"]
        if proc is None or proc.poll() is not None:
            raise RuntimeError("no run is currently in progress")
        pgid = os.getpgid(proc.pid)
    os.killpg(pgid, signal.SIGTERM)


def run_status(run_dir: Path):
    rate_limited_marker = run_dir / "state" / "rate_limited.json"
    rate_limited = None
    if rate_limited_marker.exists():
        try:
            rate_limited = json.loads(rate_limited_marker.read_text())
        except json.JSONDecodeError:
            pass
    with _run_lock:
        proc = _run_state["process"]
        owned_running = proc is not None and proc.poll() is None
        started_at = _run_state["started_at"]
        max_activations = _run_state["max_activations"]
        roles = _run_state["roles"]
        returncode = _run_state["returncode"]
        recent_output = list(_run_state["output"][-40:])

    # A run outlives this server by design (start_new_session), so "is one
    # running" is a question about the machine, not about our own handle.
    external = None if owned_running else _find_run_process(run_dir)
    running = owned_running or external is not None
    if external is not None:
        max_activations = max_activations or external["max_activations"]
        roles = roles or external["roles"]
        started_at = started_at or external["started_at"]

    in_flight = _in_flight_activations(run_dir, started_at, roles) if running else []
    # Activations are append-only with ISO timestamps, so "how far in is this
    # run" is just how many landed after it started — no separate counter to
    # keep in sync, and it stays correct across a dashboard restart.
    completed = None
    if started_at:
        completed = sum(1 for e in load_events(run_dir) if (e.get("ts") or "") >= started_at)

    return {
        "running": running,
        "adopted": external is not None,  # found on the machine, not started by this server
        "started_at": started_at,
        "max_activations": max_activations,
        "roles": roles,
        "returncode": returncode,
        "recent_output": recent_output,
        "rate_limited": rate_limited,
        "completed": completed,
        "in_flight": in_flight,
        "other_runs": _other_swarm_runs(run_dir),
    }


def _proposals_summary(run_dir: Path):
    out = {"open": [], "integrated": [], "done": []}
    for sub in out:
        d = run_dir / "proposals" / sub
        if not d.exists():
            continue
        for p in sorted(d.glob("*.md")):
            fm, body = read_frontmatter(p)
            out[sub].append({**fm, "body": body})
    return out


def _tensions_summary(run_dir: Path):
    out = {"open": [], "resolved": []}
    for sub in out:
        d = run_dir / "tensions" / sub
        if not d.exists():
            continue
        for t in sorted(d.glob("*.md")):
            fm, body = read_frontmatter(t)
            out[sub].append({**fm, "body": body})
    return out


def _inbox_depths(run_dir: Path, roles):
    depths = {}
    for r in roles:
        inbox = run_dir / "mailbox" / r / "inbox"
        depths[r] = len(list(inbox.glob("*.md"))) if inbox.exists() else 0
    return depths


def build_state(run_dir: Path):
    pack_dir = pack_dir_for_run(SWARM_ROOT, run_dir)
    roles = role_names(pack_dir)
    act = activatable(run_dir, roles, write_role_for_pack(pack_dir), write_role_triggers_for_pack(pack_dir),
                       role_watches_for_pack(pack_dir))
    objective_path = run_dir / "OBJECTIVE.md"
    return {
        "run_id": run_dir.name,
        "objective": objective_path.read_text() if objective_path.exists() else None,
        "roles": roles,
        "activatable": act,
        "proposals": _proposals_summary(run_dir),
        "tensions": _tensions_summary(run_dir),
        "inbox_depths": _inbox_depths(run_dir, roles),
    }


def build_events(run_dir: Path):
    return load_events(run_dir)


def _all_proposals(run_dir: Path):
    """Every proposal across open/integrated/done, plus which subdir it's
    currently in — a job's own posting proposal and its downstream draft
    proposal can be in different subdirs at once."""
    out = []
    for sub in ("open", "integrated", "done"):
        d = run_dir / "proposals" / sub
        if not d.exists():
            continue
        for p in sorted(d.glob("*.md")):
            fm, body = read_frontmatter(p)
            out.append({**fm, "body": body, "status": sub})
    return out


def _objections_for(run_dir: Path, pid: str):
    d = run_dir / "proposals" / "objections" / pid
    if not d.exists():
        return []
    out = []
    for f in sorted(d.glob("*.md")):
        fm, body = read_frontmatter(f)
        # proposal_id rides along so the UI can offer a per-objection override
        # without having to work out which proposal (posting or draft) it belongs to.
        out.append({"role": fm.get("role"), "at": fm.get("at"), "reason": body.strip(),
                    "proposal_id": pid})
    return out


POSTING_SECTION_RE = re.compile(
    r"^(?:posting\s+text|posting|description)\b[^:]*:\s*", re.I)
WHY_SECTION_RE = re.compile(r"^why\s+(?:it\s+)?(?:looked\s+)?worth\s+screening\b[^:]*:\s*", re.I)
COMP_RE = re.compile(
    r"(?:€|EUR\s?|\$|£)\s?\d[\d,.]*\s?[kK]?"
    r"(?:\s*[–\-—]\s*(?:€|EUR\s?|\$|£)?\s?\d[\d,.]*\s?[kK]?)?")
# A figure followed by M/bn is funding, not salary. "$28M Series A" was being
# reported as a $28 comp band, which is worse than reporting nothing.
FUNDING_SUFFIX_RE = re.compile(r"^\s*(?:M\b|m\b|bn\b|B\b|million|billion)", re.I)


def _salary_like(body: str):
    """The first figure in `body` that plausibly names a salary.

    Deliberately conservative: a wrong comp figure on screen is worse than a
    blank, because comp is a hard screening criterion and the reader would act
    on it. Requires a range, a `k` suffix, or at least five digits — and skips
    anything trailed by M/bn, which is a funding round.
    """
    for m in COMP_RE.finditer(body or ""):
        text = m.group(0)
        if FUNDING_SUFFIX_RE.match(body[m.end():]):
            continue
        digits = re.sub(r"[^\d]", "", text.split("–")[0].split("-")[0])
        has_range = bool(re.search(r"[–\-—]", text))
        has_k = bool(re.search(r"[kK]", text))
        if has_range or has_k or len(digits) >= 5:
            return text.strip()
    return None


# Phrases that only ever appear in scout's own sourcing/verification narration,
# never in a job ad: file names from this repo, and the vocabulary of checking a
# posting is live. Matching on these rather than on sentence position, because
# the narration isn't always first.
SOURCING_MARKERS = re.compile(
    r"TARGET_COMPANIES\.md|ATS_BOARDS\.json|board\.md|applied-companies|"
    r"PROFILE\.md|dedup|aggregator|verified live|confirmed live|"
    r"not previously on|re-verified|own (?:ashby|greenhouse|lever|personio|recruitee|workable)|"
    r"posting api|ats api|careers page, not",
    re.I)

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(])")


def _split_sourcing_notes(text: str) -> tuple[str, str]:
    """Separate 'here's the job' from 'here's how I checked it was real'.

    Scout's proposals open with verification narration — which company lists it
    checked, that the posting was confirmed on the company's own ATS rather than
    an aggregator. That's genuinely useful provenance and completely uninteresting
    when you're deciding whether you want the job, and it was the first thing on
    screen for every posting.

    Demoted, never dropped: it moves behind a toggle so the provenance is still
    one click away. Only sentences carrying an unambiguous marker move, so a
    borderline sentence stays with the job description where it can't be missed.
    """
    content, notes = [], []
    for para in (text or "").split("\n\n"):
        for sentence in SENTENCE_SPLIT.split(para):
            if not sentence.strip():
                continue
            (notes if SOURCING_MARKERS.search(sentence) else content).append(sentence.strip())
    return " ".join(content).strip(), " ".join(notes).strip()


def _posting_digest(body: str) -> dict:
    """Pull the readable parts out of a scout posting proposal.

    Everything here is already in the proposal body — scout quotes the posting
    when it files. The approvals view just never showed it, so judging a posting
    meant opening the source link and reading the whole ad. No inference and no
    model call: this only splits text scout already wrote, so it can't invent a
    detail the posting didn't state.

    Scout's section headings vary a little between activations ("Posting text
    (as fetched):", "Posting text (verbatim excerpt):"), so the match is on the
    leading label rather than an exact string.
    """
    lines = (body or "").splitlines()
    posting, why, context = [], [], []
    bucket = context
    for line in lines:
        stripped = line.strip()
        if POSTING_SECTION_RE.match(stripped):
            bucket = posting
            rest = POSTING_SECTION_RE.sub("", stripped)
            if rest:
                bucket.append(rest)
            continue
        if WHY_SECTION_RE.match(stripped):
            bucket = why
            rest = WHY_SECTION_RE.sub("", stripped)
            if rest:
                bucket.append(rest)
            continue
        bucket.append(line)

    def clean(parts):
        return "\n".join(parts).strip()

    # The lines before any heading carry the facts scout leads with: location,
    # comp, company one-liner. Worth keeping separate from the ad copy.
    head = clean(context)
    description = clean(posting)

    # Scout doesn't always use a "Posting text:" heading — about two thirds of
    # proposals just write prose. Falling back to the body means every posting
    # shows something readable instead of only the ones that happened to be
    # formatted the expected way.
    if not description:
        description, head = head, ""

    description, sourcing = _split_sourcing_notes(description)

    # If the split leaves nothing, the proposal was *entirely* verification
    # narration. Better to show that than an empty card.
    if not description and sourcing:
        description, sourcing = sourcing, ""

    return {
        "context": head,
        "description": description,
        "sourcing": sourcing,
        "why": clean(why),
        "comp_hint": _salary_like(head) or _salary_like(description) or _salary_like(sourcing),
    }


def _screener_assessments(run_dir: Path) -> dict:
    """The real reasoning `screener` already wrote about each posting — not a
    score, the actual sentence. screener.md requires naming the specific hard
    criterion a posting passes or fails, and that sentence already exists in
    every activation's own `log_summary`; this just finds, per posting id,
    the most recent one that actually read that posting's file. No model
    call, nothing invented — same "only split text a role already wrote"
    rule `_posting_digest` follows. One real limitation, not hidden: a
    single screener activation often screens several postings in one pass,
    so the matched sentence can mention a sibling posting too, not only
    this one — it's still the real text, just not always scoped to just
    one job."""
    out: dict[str, str] = {}
    for e in load_events(run_dir):
        if e.get("role") != "screener":
            continue
        summary = e.get("log_summary", "")
        if not summary:
            continue
        for path in e.get("read") or []:
            m = re.match(r"(P\d+)-", Path(path).name)
            if m:
                out[m.group(1)] = summary  # later (more recent) events overwrite earlier ones
    return out


def build_jobs(run_dir: Path):
    """Scout's posting proposals, each merged with its downstream draft
    proposal's status (if one exists) — a job-search-domain view over the
    generic proposal data, not a new data model. Links a draft back to its
    posting via the structured `source_proposal` field when present (set by
    `drafter` per its charter); falls back to a title-text match only for
    older drafts filed before that field existed."""
    proposals = _all_proposals(run_dir)
    postings = [p for p in proposals if p.get("filed_by") == "scout"]
    drafts = [p for p in proposals if p.get("filed_by") == "drafter"]
    target_repo = _target_repo_for_run(run_dir)
    applications = _applications_index(target_repo)
    assessments = _screener_assessments(run_dir)

    jobs = []
    for p in postings:
        pid = p.get("id")
        title = p.get("title", "")
        company, _, role = title.partition(" — ")
        url_match = URL_RE.search(p.get("body", ""))
        objections = _objections_for(run_dir, pid)

        # A posting can have more than one draft on file (a revision filed
        # after fact_checker objected to the original) — both carry the same
        # source_proposal, so take the most recently filed one, not just the
        # first match. Picking the first (e.g. a superseded original) would
        # show its old, since-fixed objections instead of the current draft's
        # real state — a real bug caught by actually using this view against
        # live data, not a hypothetical.
        matching = [d for d in drafts if pid and d.get("source_proposal") == pid]
        if not matching:
            matching = [d for d in drafts if pid and pid in d.get("title", "")]
        draft = max(matching, key=lambda d: d.get("at", "")) if matching else None
        # A standing objection against the POSTING itself always wins, even if a
        # draft already exists — rejecting the posting after drafting started
        # (e.g. via the dashboard) must show as rejected, not silently keep
        # showing whatever stage the draft was in when the objection landed.
        if objections and p.get("status") != "integrated":
            stage = "rejected"
        elif draft:
            draft_objections = _objections_for(run_dir, draft.get("id"))
            if draft.get("status") == "done":
                stage = "finalized"
            elif draft_objections:
                stage = "draft_needs_revision"
            elif draft.get("status") == "integrated":
                stage = "draft_ready_to_finalize"
            else:
                stage = "drafting"
        elif p.get("status") == "integrated":
            stage = "passed_screening"
        else:
            stage = "sourced"

        jobs.append({
            "id": pid, "company": company or title, "role": role or "",
            "source_url": _clean_url(url_match.group(0)) if url_match else None,
            "stage": stage,
            "objections": objections,
            "draft_id": draft.get("id") if draft else None,
            "draft_objections": _objections_for(run_dir, draft.get("id")) if draft else [],
            "at": p.get("at"),
            "application": applications.get(pid),
            "screener_assessment": assessments.get(pid),
            "posting": _posting_digest(p.get("body", "")),
        })
    return jobs


def build_analytics(run_dir: Path):
    """Job-search funnel metrics, computed purely from build_jobs()'s own
    output — no separate data model, no new state to keep in sync. Real
    numbers only: a rejection reason is the actual objection text on file
    (never summarized/categorized, which would be judgment this mechanical
    endpoint has no business doing), and a "finalized at" date comes from
    manifest.json's real filesystem mtime — the only actual timestamp that
    exists for finalization, since preparer's own output has none."""
    jobs = build_jobs(run_dir)

    funnel = {"sourced": 0, "passed_screening": 0, "drafting": 0,
              "draft_ready_to_finalize": 0, "finalized": 0, "rejected": 0}
    # "sourced" is every posting ever proposed, rejected ones included — that's
    # the real top of the funnel. Every stage after that only counts jobs that
    # both reached it AND weren't later rejected — a rejection drops a job out
    # of every downstream bucket, not just its own stage. A job's every
    # passed-through stage still counts toward every earlier one too (a
    # finalized job was also sourced, screened, and drafted).
    ORDER = ["sourced", "passed_screening", "drafting", "draft_ready_to_finalize", "finalized"]
    for j in jobs:
        funnel["sourced"] += 1
        stage = j["stage"]
        if stage == "rejected":
            funnel["rejected"] += 1
            continue
        if stage == "draft_needs_revision":
            stage = "drafting"  # mid-revision is still past the "drafting" gate
        idx = ORDER.index(stage) if stage in ORDER else 0
        for s in ORDER[1: idx + 1]:
            funnel[s] += 1

    rejections = []
    for j in jobs:
        if j["stage"] != "rejected":
            continue
        all_obj = j["objections"] + j["draft_objections"]
        reason = all_obj[0]["reason"] if all_obj else None
        rejections.append({"company": j["company"], "role": j["role"], "reason": reason, "at": j["at"]})

    def _date_only(ts):
        return ts[:10] if ts else None

    sourced_by_day = {}
    for j in jobs:
        d = _date_only(j["at"])
        if d:
            sourced_by_day[d] = sourced_by_day.get(d, 0) + 1

    finalized_by_day = {}
    for j in jobs:
        if not j.get("application"):
            continue
        manifest_path = Path(j["application"]["path"]) / "manifest.json"
        if manifest_path.exists():
            d = datetime.fromtimestamp(manifest_path.stat().st_mtime, tz=timezone.utc).date().isoformat()
            finalized_by_day[d] = finalized_by_day.get(d, 0) + 1

    return {
        "funnel": funnel,
        "rejections": rejections,
        "sourced_by_day": sourced_by_day,
        "finalized_by_day": finalized_by_day,
    }


def _reviewed_path(run_dir: Path) -> Path:
    return run_dir / "state" / "reviewed.json"


def get_reviewed(run_dir: Path) -> dict:
    p = _reviewed_path(run_dir)
    return json.loads(p.read_text()) if p.exists() else {}


def mark_reviewed(run_dir: Path, job_id: str):
    p = _reviewed_path(run_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    reviewed = get_reviewed(run_dir)
    reviewed[job_id] = now_iso()
    p.write_text(json.dumps(reviewed, indent=2))


def file_human_objection(run_dir: Path, proposal_id: str, reason: str):
    """Same mechanism any role uses to object — a human is just another
    objector as far as the mechanical substrate is concerned. Works whether
    the proposal is currently open or integrated (reopens it, same as a
    role's post-integration objection)."""
    found = None
    for sub in ("open", "integrated"):
        candidates = list((run_dir / "proposals" / sub).glob(f"{proposal_id}-*.md"))
        if candidates:
            found = (candidates[0], sub)
            break
    if not found:
        raise ValueError(f"no open/integrated proposal {proposal_id}")
    path, sub = found

    obj_dir = run_dir / "proposals" / "objections" / proposal_id
    n = len(list(obj_dir.glob("*.md"))) + 1 if obj_dir.exists() else 1
    ts = now_iso()
    write_frontmatter(obj_dir / f"{n:02d}-human.md",
                       {"role": "human", "at": ts, "proposal_id": proposal_id}, reason)

    if sub == "integrated":
        path.rename(run_dir / "proposals" / "open" / path.name)

    subprocess.run([sys.executable, str(SWARM_ROOT / "scripts" / "status.py"), str(run_dir)], check=True)


def withdraw_objection(run_dir: Path, proposal_id: str, role: str, reason: str):
    """A human overruling a role's objection — the inverse of file_human_objection.

    A role can object on grounds that are a fair reading of the written criteria and
    still be wrong, because the criteria were too narrow. Only the person doing the
    actual job can settle that, so this is deliberately a human-only action; no role
    can withdraw another's objection.

    The objection file is moved to `objections/_withdrawn/`, never deleted, with the
    reason appended. Deleting it would erase a decision from the audit log the whole
    governance model rests on. The leading underscore keeps the directory from ever
    colliding with a proposal id, so the sweep doesn't read it as a live objection.
    """
    obj_dir = run_dir / "proposals" / "objections" / proposal_id
    if not obj_dir.exists():
        raise ValueError(f"no objections on {proposal_id}")

    matches = [f for f in sorted(obj_dir.glob("*.md"))
               if (read_frontmatter(f)[0].get("role") or "") == role]
    if not matches:
        raise ValueError(f"no objection by {role} on {proposal_id}")

    withdrawn = run_dir / "proposals" / "objections" / "_withdrawn"
    withdrawn.mkdir(parents=True, exist_ok=True)
    ts = now_iso()
    for f in matches:
        dest = withdrawn / f"{proposal_id}-{f.name}"
        f.rename(dest)
        note = (f"\n\n---\n**Withdrawn {ts} by the human operator.**\n\n"
                f"Preserved rather than deleted: it was filed in good faith and is part "
                f"of the record.\n\nReason given for overruling: {reason.strip() or '(none given)'}\n")
        dest.write_text(dest.read_text() + note)

    # An objection directory left empty still reads as "blocked" to anything that
    # checks for the directory rather than its contents, so remove it when it empties.
    if not any(obj_dir.iterdir()):
        obj_dir.rmdir()

    subprocess.run([sys.executable, str(SWARM_ROOT / "scripts" / "status.py"), str(run_dir)], check=True)


def resolve_tension(run_dir: Path, swarm_root: Path, tension_id: str, note: str):
    """A human reading a tension and deciding it's handled — no role will
    ever write a proposals/done/ entry referencing a pure informational
    flag (a skill-gap tension like 'posting wants X not in PROFILE.md' isn't
    something any role can "fix", only something a human can acknowledge).
    Without this, that kind of tension would sit in tensions/open/ forever,
    even after a human has actually read and decided on it — found from a
    real gap: Home surfaces open tensions but had no way to ever clear one."""
    candidates = list((run_dir / "tensions" / "open").glob(f"{tension_id}-*.md"))
    if not candidates:
        raise ValueError(f"no open tension {tension_id}")
    path = candidates[0]
    fm, body = read_frontmatter(path)
    fm["resolved_by"] = "human"
    fm["resolved_at"] = now_iso()
    if note:
        fm["resolution_note"] = note
    resolved_dir = run_dir / "tensions" / "resolved"
    resolved_dir.mkdir(parents=True, exist_ok=True)
    write_frontmatter(resolved_dir / path.name, fm, body)
    path.unlink()
    subprocess.run(
        [sys.executable, str(swarm_root / "scripts" / "status.py"), str(run_dir)],
        check=True,
    )


def build_trace(run_dir: Path, n: int):
    traces_dir = run_dir / "log" / "traces"
    input_files = list(traces_dir.glob(f"{n:04d}-*-input.md"))
    output_files = list(traces_dir.glob(f"{n:04d}-*-output.json"))
    if not input_files:
        return None
    out = {"input": input_files[0].read_text()}
    if output_files:
        out["output"] = json.loads(output_files[0].read_text())
    return out


class Handler(http.server.BaseHTTPRequestHandler):
    def _send_json(self, obj, status=200):
        body = json.dumps(obj, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str):
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass  # quiet — the dashboard polls every few seconds, no need to spam stdout

    def _send_static(self, path: str) -> bool:
        """Serve a file from the built React frontend (frontend/dist/), falling
        back to the legacy vanilla index.html if the frontend hasn't been built
        (npm run build in observe/frontend/) — keeps this server usable without
        a Node toolchain. Only called for non-/api/ paths. Returns True if it
        handled the request."""
        if FRONTEND_DIST.exists():
            rel = path.lstrip("/") or "index.html"
            candidate = (FRONTEND_DIST / rel).resolve()
            if candidate.is_relative_to(FRONTEND_DIST) and candidate.is_file():
                content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
                self._send_file(candidate, content_type)
            else:
                # SPA-style fallback for any other non-API path (e.g. a refresh
                # on a client route) — the app has no client routing today, but
                # this is harmless and cheap insurance against a 404 on "/".
                self._send_file(FRONTEND_DIST / "index.html", "text/html")
            return True
        if path == "/" or path == "/index.html":
            self._send_file(Path(__file__).parent / "index.html", "text/html")
            return True
        return False

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if not path.startswith("/api/") and self._send_static(path):
                pass
            elif path == "/api/state":
                self._send_json(build_state(RUN_DIR))
            elif path == "/api/events":
                self._send_json(build_events(RUN_DIR))
            elif path == "/api/evals":
                self._send_json(compute_report(RUN_DIR))
            elif path == "/api/jobs":
                self._send_json({"jobs": build_jobs(RUN_DIR), "reviewed": get_reviewed(RUN_DIR)})
            elif path == "/api/analytics":
                self._send_json(build_analytics(RUN_DIR))
            elif path == "/api/fanout":
                self._send_json(build_fanout(RUN_DIR))
            elif path == "/api/runs":
                runs = _runs_index()
                self._send_json({"runs": runs, "packs": list_packs(runs),
                                 "current": str(RUN_DIR)})
            elif path == "/api/run/status":
                self._send_json(run_status(RUN_DIR))
            elif path.startswith("/api/trace/"):
                n = int(path.rsplit("/", 1)[-1])
                trace = build_trace(RUN_DIR, n)
                if trace is None:
                    self._send_json({"error": "no such trace"}, status=404)
                else:
                    self._send_json(trace)
            else:
                self._send_json({"error": "not found"}, status=404)
        except Exception as e:  # noqa: BLE001 — this is a local debug server, surface the error
            self._send_json({"error": str(e)}, status=500)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length)) if length else {}
        except json.JSONDecodeError:
            self._send_json({"error": "invalid JSON body"}, status=400)
            return
        try:
            if path == "/api/reject":
                pid = payload.get("proposal_id")
                reason = payload.get("reason", "").strip()
                if not pid or not reason:
                    self._send_json({"error": "proposal_id and reason are required"}, status=400)
                    return
                file_human_objection(RUN_DIR, pid, reason)
                self._send_json({"ok": True})
            elif path == "/api/withdraw_objection":
                pid = payload.get("proposal_id")
                role = payload.get("role")
                if not pid or not role:
                    self._send_json({"error": "proposal_id and role are required"}, status=400)
                    return
                withdraw_objection(RUN_DIR, pid, role, payload.get("reason") or "")
                self._send_json({"ok": True})
            elif path == "/api/runs/create":
                try:
                    created = create_run(payload.get("run_id", ""), payload.get("pack", ""),
                                         payload.get("target", ""), payload.get("objective", ""))
                except (ValueError, RuntimeError) as e:
                    self._send_json({"error": str(e)}, status=400)
                    return
                self._send_json({"ok": True, "run_dir": str(created)})
            elif path == "/api/packs/create":
                try:
                    created = create_pack(payload.get("name", ""), payload.get("copy_from", ""))
                except (ValueError, RuntimeError) as e:
                    self._send_json({"error": str(e)}, status=400)
                    return
                self._send_json({"ok": True, "pack_dir": str(created)})
            elif path == "/api/resolve_tension":
                tid = payload.get("tension_id")
                if not tid:
                    self._send_json({"error": "tension_id is required"}, status=400)
                    return
                resolve_tension(RUN_DIR, SWARM_ROOT, tid, (payload.get("note") or "").strip())
                self._send_json({"ok": True})
            elif path == "/api/mark_reviewed":
                job_id = payload.get("job_id")
                if not job_id:
                    self._send_json({"error": "job_id is required"}, status=400)
                    return
                mark_reviewed(RUN_DIR, job_id)
                self._send_json({"ok": True})
            elif path == "/api/run/start":
                max_activations = int(payload.get("max_activations", 5))
                roles = payload.get("roles") or None
                start_run(RUN_DIR, max_activations, roles)
                self._send_json({"ok": True})
            elif path == "/api/run/stop":
                stop_run()
                self._send_json({"ok": True})
            else:
                self._send_json({"error": "not found"}, status=404)
        except RuntimeError as e:
            self._send_json({"error": str(e)}, status=409)
        except ValueError as e:
            self._send_json({"error": str(e)}, status=400)
        except Exception as e:  # noqa: BLE001
            self._send_json({"error": str(e)}, status=500)


def main():
    global RUN_DIR
    if len(sys.argv) < 2:
        sys.exit("usage: python3 observe/server.py <run_dir> [port]")
    RUN_DIR = Path(sys.argv[1]).resolve()
    if not RUN_DIR.exists():
        sys.exit(f"no such run: {RUN_DIR}")
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8765

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"watching {RUN_DIR}")
    print(f"open http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
