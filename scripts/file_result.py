#!/usr/bin/env python3
"""Mechanical only: file one role activation's contracted output.

Delivers messages into recipient inboxes, files tensions/proposals/objections,
marks an engineer's implemented proposals done, archives the inbox files that
were consumed, appends the activation to the log, and regenerates board.md.

Does no judgment: if a role/proposal reference is unknown, this logs a
warning and drops just that item rather than guessing what was meant.

`file_activation(run_dir, role, data, swarm_root)` takes an already-parsed
contract dict and is imported directly by the LangGraph node (`langgraph/
nodes.py`), which gets `data` from `claude -p --json-schema`'s
`structured_output` — no text parsing needed there. The CLI wrapper below
still does the older fenced-```json-block extraction, for the file-based
manual-dispatch workflow this replaces.

Usage: python3 file_result.py <run_dir> <role> <raw_output_file>
"""
import json
import re
import subprocess
import sys
from pathlib import Path

from swarmlib import (
    append_event, is_seen, mark_seen, next_id, now_iso, pack_dir_for_run,
    read_frontmatter, role_names, slugify, write_frontmatter,
)

FENCE_RE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def extract_json(text: str):
    matches = FENCE_RE.findall(text)
    if not matches:
        return None
    return json.loads(matches[-1])  # last fenced block wins


def file_activation(run_dir: Path, role: str, data: dict, swarm_root: Path,
                     extra_event_fields: dict | None = None) -> list[str]:
    """File one already-parsed contract dict. Returns a list of warning strings
    (empty if nothing was dropped). Raises ValueError on a role mismatch —
    that's a caller bug (wrong role activated), not a warning-level issue.

    extra_event_fields merges into the event.ndjson record this call appends —
    e.g. cost_usd, which the caller (runtime/nodes.py) only knows after the
    claude -p subprocess returns, before file_activation is invoked. Events
    are append-only (never rewritten), so this is the only point a caller can
    attach data like cost to the structured log rather than leaving it
    queryable only from a per-activation trace file."""
    run_dir = Path(run_dir)
    roles = role_names(pack_dir_for_run(swarm_root, run_dir))
    ts = now_iso()

    if data.get("role") != role:
        append_event(run_dir, {"ts": ts, "role": role, "status": "error",
                                "log_summary": f"role mismatch: activated {role}, output claims {data.get('role')}"})
        raise ValueError(f"role mismatch (activated {role}, output says {data.get('role')})")

    errors = []

    for m in data.get("messages", []):
        to = m.get("to")
        if to not in roles:
            errors.append(f"message to unknown role '{to}' dropped")
            continue
        inbox = run_dir / "mailbox" / to / "inbox"
        n = len(list(inbox.glob("*.md"))) + 1 if inbox.exists() else 1
        write_frontmatter(
            inbox / f"{n:04d}-from-{role}.md",
            {"from": role, "to": to, "at": ts},
            m.get("body", ""),
        )

    for t in data.get("tensions_filed", []):
        dedup_key = t.get("dedup_key")
        if dedup_key and is_seen(run_dir, dedup_key):
            errors.append(f"duplicate tension (dedup_key={dedup_key!r}), skipped")
            continue
        title = t.get("title", "untitled")
        tid = next_id([run_dir / "tensions" / "open", run_dir / "tensions" / "resolved"], "T")
        write_frontmatter(
            run_dir / "tensions" / "open" / f"{tid}-{slugify(title)}.md",
            {"id": tid, "filed_by": role, "at": ts, "title": title},
            t.get("body", ""),
        )
        if dedup_key:
            mark_seen(run_dir, dedup_key)

    filed_source_proposals = set()
    for p in data.get("proposals", []):
        dedup_key = p.get("dedup_key")
        if dedup_key and is_seen(run_dir, dedup_key):
            errors.append(f"duplicate proposal (dedup_key={dedup_key!r}), skipped")
            continue
        # A role filing several proposals against the same source_proposal in
        # one activation is always redundant, not a judgment call any role
        # ever actually needs to make — a posting gets exactly one draft per
        # revision round by design (see drafter.md's "file exactly one
        # proposal per posting"), and a single activation can only have read
        # one state of the world, so a second proposal for the same source
        # here is a hedge, not a second real finding. Caught on a real run:
        # one activation filed six near-identical drafts for the same
        # posting within 18 seconds, each then needing its own full
        # fact_checker pass. Keep only the first; this is a generic
        # structural cap, not role-specific judgment.
        source_proposal = p.get("source_proposal")
        if source_proposal and source_proposal.lower() != "none":
            if source_proposal in filed_source_proposals:
                errors.append(
                    f"second proposal for source_proposal={source_proposal!r} in the same "
                    f"activation, skipped — file one proposal per source per activation"
                )
                continue
            filed_source_proposals.add(source_proposal)
        title = p.get("title", "untitled")
        pid = next_id(
            [run_dir / "proposals" / "open", run_dir / "proposals" / "integrated",
             run_dir / "proposals" / "done"],
            "P",
        )
        write_frontmatter(
            run_dir / "proposals" / "open" / f"{pid}-{slugify(title)}.md",
            {"id": pid, "filed_by": role, "at": ts, "title": title,
             "tension_ref": p.get("tension_ref") or "None",
             "source_proposal": p.get("source_proposal") or "None"},
            p.get("body", ""),
        )
        if dedup_key:
            mark_seen(run_dir, dedup_key)

    for o in data.get("objections", []):
        pid = o.get("proposal_id")
        found = None
        found_in = None
        for sub in ("open", "integrated"):
            candidates = list((run_dir / "proposals" / sub).glob(f"{pid}-*.md")) if (run_dir / "proposals" / sub).exists() else []
            if candidates:
                found = candidates[0]
                found_in = sub
                break
        if not found:
            errors.append(f"objection to unknown/already-done proposal '{pid}' dropped")
            continue
        obj_dir = run_dir / "proposals" / "objections" / pid
        n = len(list(obj_dir.glob("*.md"))) + 1 if obj_dir.exists() else 1
        write_frontmatter(
            obj_dir / f"{n:02d}-{role}.md",
            {"role": role, "at": ts, "proposal_id": pid},
            o.get("reason", ""),
        )
        # Notify the proposal's original filer — without this, an objection is
        # invisible to the one role that could act on it: it sits in
        # proposals/objections/ forever with nothing ever prompting a revision.
        # (Found from a real stuck run: fact_checker objected to a job-search
        # draft three times; drafter never knew, since nothing told it to look.)
        proposal_fm, _ = read_frontmatter(found)
        filed_by = proposal_fm.get("filed_by")
        if filed_by and filed_by in roles and filed_by != role:
            inbox = run_dir / "mailbox" / filed_by / "inbox"
            n2 = len(list(inbox.glob("*.md"))) + 1 if inbox.exists() else 1
            write_frontmatter(
                inbox / f"{n2:04d}-from-{role}.md",
                {"from": role, "to": filed_by, "at": ts},
                f"Objection filed against your proposal {pid}: {o.get('reason', '')}",
            )
        # An objection against an already-integrated (but not yet done) proposal
        # reopens it per engineer's charter authority — move it back to open/ so
        # it has to clear a fresh objection window rather than silently staying
        # "integrated" with an unresolved objection sitting against it.
        if found_in == "integrated":
            found.rename(run_dir / "proposals" / "open" / found.name)

    for pid in data.get("implemented_proposals", []):
        candidates = list((run_dir / "proposals" / "integrated").glob(f"{pid}-*.md"))
        if not candidates:
            errors.append(f"marked unknown/non-integrated proposal '{pid}' as implemented")
            continue
        done_dir = run_dir / "proposals" / "done"
        done_dir.mkdir(parents=True, exist_ok=True)
        candidates[0].rename(done_dir / candidates[0].name)

    inbox_dir = run_dir / "mailbox" / role / "inbox"
    consumed_dir = run_dir / "mailbox" / role / "consumed"
    if inbox_dir.exists():
        consumed_dir.mkdir(parents=True, exist_ok=True)
        for f in list(inbox_dir.glob("*.md")):
            f.rename(consumed_dir / f.name)

    append_event(run_dir, {
        "ts": ts, "role": role, "status": "ok" if not errors else "ok_with_warnings",
        "read": data.get("read", []),
        "messages_sent": len(data.get("messages", [])),
        "tensions_filed": len(data.get("tensions_filed", [])),
        "proposals_filed": len(data.get("proposals", [])),
        "objections_filed": len(data.get("objections", [])),
        "log_summary": data.get("log_summary", ""),
        "warnings": errors,
        **(extra_event_fields or {}),
    })

    subprocess.run([sys.executable, str(swarm_root / "scripts" / "status.py"), str(run_dir)], check=True)
    return errors


def main():
    run_dir = Path(sys.argv[1]).resolve()
    role = sys.argv[2]
    raw_path = Path(sys.argv[3])
    swarm_root = Path(__file__).resolve().parent.parent
    ts = now_iso()

    raw = raw_path.read_text()
    try:
        data = extract_json(raw)
    except json.JSONDecodeError as e:
        append_event(run_dir, {"ts": ts, "role": role, "status": "error",
                                "log_summary": f"unparseable JSON contract: {e}"})
        sys.exit(f"error: could not parse JSON contract from {raw_path}: {e}")

    if data is None:
        append_event(run_dir, {"ts": ts, "role": role, "status": "error",
                                "log_summary": "no fenced json block found in output"})
        sys.exit(f"error: no fenced ```json block found in {raw_path}")

    try:
        errors = file_activation(run_dir, role, data, swarm_root)
    except ValueError as e:
        sys.exit(f"error: {e}")

    if errors:
        print("filed with warnings:")
        for e in errors:
            print(f"  - {e}")
    else:
        print("filed cleanly.")


if __name__ == "__main__":
    main()
