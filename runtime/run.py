#!/usr/bin/env python3
"""Run the swarm graph against an already-init_run'd run directory until
nothing is activatable, or until --max-activations is reached. Replaces
manually cycling next.py -> dispatch -> file_result.py by hand.

--max-activations is a real, mechanical bound — not "watch it closely."
Default is intentionally small (5): a bounded supervised test should stop on
its own well before it could repeat a runaway-cost incident, not rely on a
human noticing in time. Pass a larger number (or omit deliberately — there
is no unbounded default) once a pack/objective's real activation volume per
tick is understood.

Usage: .venv/bin/python runtime/run.py runs/<run-id> --target /path/to/target-repo
       [--max-activations N] [--roles role1,role2,...]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from graph import build_graph  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from swarmlib import load_events  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--target", required=True, help="absolute path to the target repo")
    ap.add_argument("--max-activations", type=int, default=5,
                     help="hard stop after this many NEW activations this invocation (default 5 — "
                          "deliberately small; raise it explicitly once you trust the volume)")
    ap.add_argument("--roles", default=None,
                     help="comma-separated subset of roles to actually dispatch this invocation "
                          "(e.g. 'scout,screener') — everything else stays untouched even if "
                          "activatable. Omit to run every activatable role, the normal behavior.")
    args = ap.parse_args()

    swarm_root = Path(__file__).resolve().parent.parent
    run_dir = Path(args.run_dir).resolve()
    if not run_dir.exists():
        sys.exit(f"no such run: {run_dir} (run scripts/init_run.py first)")

    rate_limited_marker = run_dir / "state" / "rate_limited.json"
    if rate_limited_marker.exists():
        rate_limited_marker.unlink()  # a fresh invocation means "try again now"

    starting_count = len(load_events(run_dir))
    roles_note = f" (roles limited to: {args.roles})" if args.roles else ""
    print(f"starting at {starting_count} prior activations; hard-stopping after "
          f"{args.max_activations} new ones this invocation.{roles_note}")

    graph = build_graph()
    initial_state = {
        "run_dir": str(run_dir),
        "swarm_root": str(swarm_root),
        "target_repo": args.target,
        "role": "",
        "results": [],
        "starting_event_count": starting_count,
        "max_activations": args.max_activations,
        "enabled_roles": set(args.roles.split(",")) if args.roles else None,
    }

    final_state = graph.invoke(initial_state, config={"recursion_limit": 500})

    for r in final_state.get("results", []):
        status = r.get("status", "?")
        marker = "OK " if status == "ok" else ("!! " if status == "error" else "?? ")
        print(f"{marker}{r.get('role')}: {r.get('log_summary', '')}")
        for w in r.get("warnings", []):
            print(f"      warning: {w}")

    print(f"\ndone. see {run_dir / 'board.md'} for the final state.")


if __name__ == "__main__":
    main()
