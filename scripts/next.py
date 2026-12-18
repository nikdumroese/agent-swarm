#!/usr/bin/env python3
"""Mechanical only: which roles are activatable right now, and why.

Also performs the two mechanical sweeps that are pure bookkeeping and don't
belong inside any role's judgment:
  - promote a proposal from open/ to integrated/ once every other non-engineer
    role has been activated since it was filed, with no open objection
  - resolve a tension once a proposal referencing it has reached done/

This script never picks a winner, never resolves a disagreement, never edits
target-repo files. Run it before every activation.

Usage: python3 next.py <run_dir>
"""
import json
import subprocess
import sys
from pathlib import Path

from swarmlib import (
    read_frontmatter, role_names, activated_since, pack_dir_for_run, write_role_for_pack,
    write_role_triggers_for_pack, role_watches_for_pack,
)


def _has_standing_objection(run_dir: Path, pid: str) -> bool:
    obj_dir = run_dir / "proposals" / "objections" / pid
    return obj_dir.exists() and any(obj_dir.iterdir())


def sweep_proposals(run_dir: Path, roles, write_role: str | None = None):
    open_dir = run_dir / "proposals" / "open"
    integrated_dir = run_dir / "proposals" / "integrated"
    integrated_dir.mkdir(parents=True, exist_ok=True)
    if not open_dir.exists():
        return []
    moved = []
    for p in sorted(open_dir.glob("*.md")):
        fm, _ = read_frontmatter(p)
        filed_by = fm.get("filed_by")
        at = fm.get("at", "")
        pid = fm.get("id", p.stem)
        # A role can object to pid itself, or — for a proposal derived from
        # another one, e.g. a draft filed against a posting — to the thing
        # it's derived from. Checking only pid's own objections let a draft
        # outrace an objection filed against its source posting moments
        # later: the draft had no objection of its own and sailed through
        # to integrated/done even though the posting it was drafted against
        # was rejected. source_proposal is re-checked at sweep time (not
        # filing time), so an objection landing after the draft was filed
        # still blocks it on the next sweep.
        source_proposal = fm.get("source_proposal")
        if _has_standing_objection(run_dir, pid):
            continue  # blocked by a standing objection
        if source_proposal and source_proposal.lower() != "none" and _has_standing_objection(run_dir, source_proposal):
            continue  # the item this proposal is derived from is itself objected to
        others = [r for r in roles if r != filed_by and r != write_role]
        if others and all(activated_since(run_dir, r, at) for r in others):
            p.rename(integrated_dir / p.name)
            moved.append(pid)
    return moved


def sweep_tensions(run_dir: Path):
    open_dir = run_dir / "tensions" / "open"
    resolved_dir = run_dir / "tensions" / "resolved"
    resolved_dir.mkdir(parents=True, exist_ok=True)
    done_dir = run_dir / "proposals" / "done"
    if not open_dir.exists():
        return []
    done_refs = set()
    if done_dir.exists():
        for p in done_dir.glob("*.md"):
            fm, _ = read_frontmatter(p)
            ref = fm.get("tension_ref")
            if ref and ref.lower() != "none":
                done_refs.add(ref)
    moved = []
    for t in sorted(open_dir.glob("*.md")):
        fm, _ = read_frontmatter(t)
        tid = fm.get("id", t.stem)
        if tid in done_refs:
            t.rename(resolved_dir / t.name)
            moved.append(tid)
    return moved


def _addressed_source_proposals(run_dir: Path):
    """Every value ever set as a proposal's `source_proposal` field, across
    open/integrated/done — i.e. every posting (etc.) some other proposal
    already claims to be acting on."""
    addressed = set()
    for sub in ("open", "integrated", "done"):
        d = run_dir / "proposals" / sub
        if not d.exists():
            continue
        for p in d.glob("*.md"):
            fm, _ = read_frontmatter(p)
            src = fm.get("source_proposal")
            if src and src != "None":
                addressed.add(src)
    return addressed


def activatable(run_dir: Path, roles, write_role: str | None = None, write_role_triggers=None,
                 role_watches=None):
    result = {}
    integrated_dir = run_dir / "proposals" / "integrated"
    open_dir = run_dir / "proposals" / "open"
    addressed = _addressed_source_proposals(run_dir) if role_watches else set()
    for role in roles:
        reasons = []
        inbox = sorted((run_dir / "mailbox" / role / "inbox").glob("*.md")) if (run_dir / "mailbox" / role / "inbox").exists() else []
        if inbox:
            reasons.append(f"unread mail: {len(inbox)} message(s)")
        watched = (role_watches or {}).get(role)
        if watched and integrated_dir.exists():
            for p in integrated_dir.glob("*.md"):
                fm, _ = read_frontmatter(p)
                pid = fm.get("id", p.stem)
                if fm.get("filed_by") in watched and pid not in addressed:
                    reasons.append(f"ready to act on: {pid} (from {fm.get('filed_by')})")
        if role == write_role:
            pending = list(integrated_dir.glob("*.md")) if integrated_dir.exists() else []
            if write_role_triggers is not None:
                # Only proposals of a kind the write role actually acts on count
                # as "ready to implement" — e.g. job-search's preparer only ever
                # finalizes a drafter's draft, never a scout's raw posting that's
                # sitting in integrated/ purely as a marker for drafter to notice.
                # Without this, a posting with no matching draft yet marks the
                # write role activatable on every single tick forever, with
                # nothing to actually implement each time.
                pending = [p for p in pending if read_frontmatter(p)[0].get("filed_by") in write_role_triggers]
            if pending:
                reasons.append(f"ready to implement: {', '.join(p.stem for p in pending)}")
        elif open_dir.exists():
            for p in open_dir.glob("*.md"):
                fm, _ = read_frontmatter(p)
                if fm.get("filed_by") == role:
                    continue
                if not activated_since(run_dir, role, fm.get("at", "")):
                    reasons.append(f"objection window: {fm.get('id', p.stem)} awaiting your pass")
        if reasons:
            result[role] = reasons
    return result


def main():
    run_dir = Path(sys.argv[1]).resolve()
    swarm_root = Path(__file__).resolve().parent.parent
    pack_dir = pack_dir_for_run(swarm_root, run_dir)
    roles = role_names(pack_dir)
    write_role = write_role_for_pack(pack_dir)
    moved_p = sweep_proposals(run_dir, roles, write_role)
    moved_t = sweep_tensions(run_dir)
    act = activatable(run_dir, roles, write_role, write_role_triggers_for_pack(pack_dir),
                       role_watches_for_pack(pack_dir))
    if moved_p or moved_t:
        # the sweep mutated proposal/tension state; board.md must reflect it
        # immediately, not just after the next role activation is filed.
        subprocess.run([sys.executable, str(swarm_root / "scripts" / "status.py"), str(run_dir)], check=True)
    print(json.dumps({
        "integrated_this_sweep": moved_p,
        "resolved_this_sweep": moved_t,
        "activatable": act,
    }, indent=2))


if __name__ == "__main__":
    main()
