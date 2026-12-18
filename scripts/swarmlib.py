"""Shared mechanical helpers for the swarm substrate.

Everything here is pure bookkeeping: parsing/writing the frontmatter+body file
format used for messages/tensions/proposals/objections, reading the roster,
reading the append-only log, and computing "has role X been activated since
timestamp Y" from that log. Nothing here makes a creative or judgment call —
that only happens inside a role activation (a subagent call), never here.
"""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path


def now_iso():
    # microsecond precision: activated_since() does a strict-greater-than comparison,
    # so two activations filed within the same wall-clock second (fast succession, or
    # scripted testing) must still sort correctly.
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def slugify(title, max_words=6):
    words = re.findall(r"[a-z0-9]+", title.lower())
    return "-".join(words[:max_words]) or "untitled"


def read_frontmatter(path):
    """Parse a `---\\nkey: val\\n---\\nbody` file. Returns (dict, body_str)."""
    text = Path(path).read_text()
    if text.startswith("---\n"):
        parts = text.split("---\n", 2)
        if len(parts) == 3:
            fm_text, body = parts[1], parts[2]
            fm = {}
            for line in fm_text.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    fm[k.strip()] = v.strip()
            return fm, body.lstrip("\n")
    return {}, text


def write_frontmatter(path, fm: dict, body: str):
    """Atomic write: build the file content, write to a tmp path, then rename."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fm_lines = "\n".join(f"{k}: {v}" for k, v in fm.items())
    content = f"---\n{fm_lines}\n---\n{body.rstrip()}\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content)
    os.replace(tmp, path)


def list_roles(pack_dir: Path):
    """Read the role roster from a pack directory's index.tsv. Every run picks
    one pack at init time (see pack_dir_for_run) — roles are per-run, not a
    fixed global set, so a run can be any shape of work, not just one kind."""
    roles = []
    with open(Path(pack_dir) / "index.tsv") as f:
        header = next(f)
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            name, purpose, charter = line.split("\t")
            roles.append({"name": name, "purpose": purpose, "charter": charter})
    return roles


def role_names(pack_dir: Path):
    return [r["name"] for r in list_roles(pack_dir)]


def pack_name_for_run(run_dir: Path) -> str:
    pack_file = Path(run_dir) / ".pack"
    if not pack_file.exists():
        raise SystemExit(f"{run_dir} has no .pack file — was it created with init_run.py?")
    return pack_file.read_text().strip()


def pack_dir_for_run(swarm_root: Path, run_dir: Path) -> Path:
    return Path(swarm_root) / "packs" / pack_name_for_run(run_dir)


def verify_cmd_for_run(run_dir: Path) -> str | None:
    """The run's own verification command (e.g. "npm run verify"), as passed
    to init_run.py's --verify-cmd — persisted per-run, not per-pack, since two
    runs of the same pack can target different repos with different verify
    commands (or none). Only meaningful for the write role's own Bash
    invocation (see runtime/nodes.py's --allowedTools use)."""
    verify_file = Path(run_dir) / ".verify_cmd"
    return verify_file.read_text().strip() if verify_file.exists() else None


def write_role_for_pack(pack_dir: Path) -> str | None:
    """The one role a pack designates as having write/execute authority (e.g.
    "engineer" for landing-page-iteration, "preparer" for job-search) — read
    from the pack's own config.json, never hardcoded as a literal role name.
    A hardcoded "engineer" check here would silently be wrong for every pack
    but the first one written (this was a real bug, caught after job-search's
    non-"engineer" write role — preparer — was incorrectly NOT excluded from
    objection-window duty on every single proposal, causing repeated
    pointless activations)."""
    config_path = Path(pack_dir) / "config.json"
    if not config_path.exists():
        return None
    return json.loads(config_path.read_text()).get("write_role")


def write_role_triggers_for_pack(pack_dir: Path) -> list[str] | None:
    """Which roles' *integrated* proposals actually warrant the write role's
    attention — read from config.json's optional "write_role_triggers" list.
    None means "every role's integrated proposals count" (the historical
    behavior, still correct for a pack like landing-page-iteration where
    every proposal type genuinely becomes an engineer task).

    Needed because a pack's integrated/ folder can hold more than one *kind*
    of proposal — job-search's write role (preparer) only ever acts on a
    drafter's finished draft, never on a scout's raw posting sitting in
    integrated/ as an intermediate marker for drafter to notice. Without this,
    activatable() has no way to tell those apart and marks the write role
    activatable on every single tick for as long as that posting sits there
    with nothing to do — a real bug found from a live run: `preparer` fired
    three times in five seconds, each activation finding nothing to finalize,
    burning real subprocess/API cost for zero progress until a human killed
    the process by hand."""
    config_path = Path(pack_dir) / "config.json"
    if not config_path.exists():
        return None
    return json.loads(config_path.read_text()).get("write_role_triggers")


def role_watches_for_pack(pack_dir: Path) -> dict[str, list[str]] | None:
    """Optional "role_watches" map from config.json: {role: [roles whose
    integrated proposals `role` should act on]}. Generalizes the write-role's
    own "pending in integrated/" trigger to any role — needed because a role
    whose real trigger is "a proposal of a certain kind just integrated" has
    no other way to learn that: it's not new mail (nobody addressed it a
    message) and it's not an open-proposal objection-window duty (it already
    passed on that proposal while it was still open, before it integrated).

    Found from a real gap: job-search's `drafter` only ever learned a posting
    had integrated because `preparer` happened to message it as an aside —
    not a mechanical guarantee, and it stopped happening once `preparer`'s own
    spurious every-tick firing (a different bug) was fixed. `drafter` needs
    its own real trigger: an integrated posting from `scout` with no
    `source_proposal`-referencing draft yet."""
    config_path = Path(pack_dir) / "config.json"
    if not config_path.exists():
        return None
    return json.loads(config_path.read_text()).get("role_watches")


def load_events(run_dir: Path):
    log_path = Path(run_dir) / "log" / "events.ndjson"
    if not log_path.exists():
        return []
    out = []
    for line in log_path.read_text().splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def append_event(run_dir: Path, event: dict):
    """Atomic-ish append: ndjson line + a matching human-readable progress.log line.
    Single-writer usage (one activation processed at a time) so plain append is safe."""
    run_dir = Path(run_dir)
    log_dir = run_dir / "log"
    log_dir.mkdir(parents=True, exist_ok=True)
    with open(log_dir / "events.ndjson", "a") as f:
        f.write(json.dumps(event) + "\n")
    with open(log_dir / "progress.log", "a") as f:
        f.write(f"[{event.get('ts', now_iso())}] {event.get('role', '?')}: {event.get('log_summary', '')}\n")


def activated_since(run_dir: Path, role: str, since_iso: str) -> bool:
    if not since_iso:
        return False
    return any(e.get("role") == role and e.get("ts", "") > since_iso and e.get("status") == "ok"
               for e in load_events(run_dir))


def next_id(dirs, prefix):
    """Scan the given directories for `<prefix>NNN-*.md` files and return the next id."""
    highest = 0
    pat = re.compile(rf"^{prefix}(\d+)-")
    for d in dirs:
        d = Path(d)
        if not d.exists():
            continue
        for p in d.glob(f"{prefix}*.md"):
            m = pat.match(p.name)
            if m:
                highest = max(highest, int(m.group(1)))
    return f"{prefix}{highest + 1:03d}"


def is_seen(run_dir: Path, dedup_key: str) -> bool:
    """Mechanical dedup ledger for packs whose roles process a stream of
    external items (job postings, deals, articles) across repeated
    invocations of the same run — a scout shouldn't re-propose the same
    item every time a recurring run fires. Not judgment: a plain seen/unseen
    set, keyed by whatever stable identity (e.g. a posting URL) the role
    itself supplies."""
    seen_path = Path(run_dir) / "state" / "seen.json"
    if not seen_path.exists():
        return False
    return dedup_key in set(json.loads(seen_path.read_text()))


def mark_seen(run_dir: Path, dedup_key: str):
    seen_path = Path(run_dir) / "state" / "seen.json"
    seen_path.parent.mkdir(parents=True, exist_ok=True)
    seen = set(json.loads(seen_path.read_text())) if seen_path.exists() else set()
    seen.add(dedup_key)
    tmp = seen_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(sorted(seen), indent=2))
    os.replace(tmp, seen_path)
