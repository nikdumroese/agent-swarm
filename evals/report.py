#!/usr/bin/env python3
"""Evals over vibes: compute real metrics from a run's own structured log,
not eyeballing the timeline. Pure computation over files already on disk —
no new claude -p calls, no cost to run this.

Metrics, all honestly derived from what's actually recorded (no metric here
is invented for a run whose data doesn't support it):
  - per-role activation volume, status mix, and cost (cost only for runs
    executed via runtime/nodes.py — manual-dispatch runs never recorded it,
    reported as null rather than 0)
  - proposal lifecycle counts (open/integrated/done) and dead proposals
    (objected against and never integrated)
  - the objection matrix: which role objected to which other role's
    proposals, and how often — a real per-role quality signal
  - dedup effectiveness: how many duplicate items the mechanical substrate
    dropped via dedup_key
  - cost per done proposal, when cost data exists

Usage: python3 evals/report.py <run_dir> [--json]
"""
import json
import sys
from pathlib import Path

SWARM_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SWARM_ROOT / "scripts"))
from swarmlib import load_events, pack_dir_for_run, read_frontmatter, role_names  # noqa: E402


def _proposal_status_by_id(run_dir: Path) -> dict[str, str]:
    status = {}
    for sub in ("open", "integrated", "done"):
        d = run_dir / "proposals" / sub
        if not d.exists():
            continue
        for p in d.glob("*.md"):
            fm, _ = read_frontmatter(p)
            status[fm.get("id", p.stem)] = sub
    return status


def _dead_proposal_ids(run_dir: Path, known_ids: set[str]) -> list[str]:
    """A proposal with a standing objection that's never in open/integrated/done
    on disk anymore isn't tracked as "dead" by id — the objections/ directory
    persists even for ids that got fully superseded by a differently-numbered
    proposal. Report objected ids that are still sitting in open/ (blocked)
    rather than guessing at supersession chains the data model doesn't track."""
    obj_dir = run_dir / "proposals" / "objections"
    if not obj_dir.exists():
        return []
    return sorted(p.name for p in obj_dir.iterdir() if p.is_dir())


def compute_report(run_dir: Path) -> dict:
    run_dir = Path(run_dir).resolve()
    events = load_events(run_dir)
    roles = role_names(pack_dir_for_run(SWARM_ROOT, run_dir))

    per_role = {r: {"activations": 0, "ok": 0, "ok_with_warnings": 0, "error": 0,
                     "cost_usd_total": 0.0, "cost_usd_count": 0,
                     "tensions_filed": 0, "proposals_filed": 0, "objections_filed": 0}
                for r in roles}
    total_cost = 0.0
    cost_known = False
    duplicate_drops = 0

    for e in events:
        r = e.get("role")
        if r not in per_role:
            per_role[r] = {"activations": 0, "ok": 0, "ok_with_warnings": 0, "error": 0,
                            "cost_usd_total": 0.0, "cost_usd_count": 0,
                            "tensions_filed": 0, "proposals_filed": 0, "objections_filed": 0}
        pr = per_role[r]
        pr["activations"] += 1
        pr[e.get("status", "error")] = pr.get(e.get("status", "error"), 0) + 1
        pr["tensions_filed"] += e.get("tensions_filed", 0)
        pr["proposals_filed"] += e.get("proposals_filed", 0)
        pr["objections_filed"] += e.get("objections_filed", 0)
        if e.get("cost_usd") is not None:
            pr["cost_usd_total"] += e["cost_usd"]
            pr["cost_usd_count"] += 1
            total_cost += e["cost_usd"]
            cost_known = True
        for w in e.get("warnings", []):
            if "duplicate" in w:
                duplicate_drops += 1

    status_by_id = _proposal_status_by_id(run_dir)
    lifecycle_counts = {"open": 0, "integrated": 0, "done": 0}
    for s in status_by_id.values():
        lifecycle_counts[s] += 1

    objected_ids = _dead_proposal_ids(run_dir, set(status_by_id))
    blocked_open = [pid for pid in objected_ids if status_by_id.get(pid) == "open"]

    objection_matrix = []  # [{objector, proposal_id, proposal_owner, reason_excerpt}]
    obj_root = run_dir / "proposals" / "objections"
    if obj_root.exists():
        for pid_dir in obj_root.iterdir():
            if not pid_dir.is_dir():
                continue
            owner = None
            for sub in ("open", "integrated", "done"):
                candidates = list((run_dir / "proposals" / sub).glob(f"{pid_dir.name}-*.md"))
                if candidates:
                    fm, _ = read_frontmatter(candidates[0])
                    owner = fm.get("filed_by")
                    break
            for obj_file in sorted(pid_dir.glob("*.md")):
                fm, body = read_frontmatter(obj_file)
                objection_matrix.append({
                    "objector": fm.get("role"), "proposal_id": pid_dir.name,
                    "proposal_owner": owner, "reason_excerpt": body[:120],
                })

    done_count = lifecycle_counts["done"]
    cost_per_done = (total_cost / done_count) if (cost_known and done_count) else None

    return {
        "run_id": run_dir.name,
        "total_activations": len(events),
        "total_cost_usd": total_cost if cost_known else None,
        "per_role": per_role,
        "proposal_lifecycle": lifecycle_counts,
        "proposals_blocked_by_open_objection": blocked_open,
        "duplicate_items_dropped": duplicate_drops,
        "objection_matrix": objection_matrix,
        "cost_per_done_proposal_usd": cost_per_done,
    }


def print_human(report: dict):
    print(f"=== Evals — {report['run_id']} ===")
    print(f"Total activations: {report['total_activations']}")
    cost = report["total_cost_usd"]
    print(f"Total cost: {'$%.4f' % cost if cost is not None else 'unknown (pre-cost-tracking run)'}")
    print()
    print("Per-role:")
    for role, s in report["per_role"].items():
        cost_str = (f"$%.4f avg" % (s["cost_usd_total"] / s["cost_usd_count"])) if s["cost_usd_count"] else "no cost data"
        print(f"  {role:14s} {s['activations']:3d} activations  "
              f"ok={s.get('ok',0)} warn={s.get('ok_with_warnings',0)} err={s.get('error',0)}  "
              f"{cost_str}")
    print()
    lc = report["proposal_lifecycle"]
    print(f"Proposals: {lc['open']} open, {lc['integrated']} integrated, {lc['done']} done")
    if report["proposals_blocked_by_open_objection"]:
        print(f"Blocked by standing objection: {', '.join(report['proposals_blocked_by_open_objection'])}")
    print(f"Duplicate items dropped (dedup_key): {report['duplicate_items_dropped']}")
    cpd = report["cost_per_done_proposal_usd"]
    if cpd is not None:
        print(f"Cost per done proposal: ${cpd:.4f}")
    if report["objection_matrix"]:
        print("\nObjection matrix:")
        for o in report["objection_matrix"]:
            print(f"  {o['objector']:14s} objected to {o['proposal_owner']}'s {o['proposal_id']}: {o['reason_excerpt']}")


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: python3 evals/report.py <run_dir> [--json]")
    report = compute_report(Path(sys.argv[1]))
    if "--json" in sys.argv:
        print(json.dumps(report, indent=2))
    else:
        print_human(report)


if __name__ == "__main__":
    main()
