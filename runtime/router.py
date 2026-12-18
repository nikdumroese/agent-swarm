"""The conditional-edge routing function. A direct import of scripts/next.py's
three functions — sweep_proposals, sweep_tensions, activatable — unchanged.
This is the mechanical substrate: it never picks a winner, never resolves a
disagreement, never edits target-repo files. It just computes, from files on
disk, which roles are activatable right now and fans out to all of them via
Send. No LLM, human, or agent decides who goes next.
"""
import subprocess
import sys
from pathlib import Path

from langgraph.types import Send

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from next import activatable, sweep_proposals, sweep_tensions  # noqa: E402
from swarmlib import (  # noqa: E402
    load_events, pack_dir_for_run, role_names, write_role_for_pack, write_role_triggers_for_pack,
    role_watches_for_pack,
)


def route(state):
    run_dir = Path(state["run_dir"]).resolve()
    swarm_root = Path(state["swarm_root"]).resolve()

    rate_limited_marker = run_dir / "state" / "rate_limited.json"
    if rate_limited_marker.exists():
        print(f"[router] hard stop: a role hit a rate limit this invocation "
              f"({rate_limited_marker.read_text()}). Retrying now would just fail again — "
              f"wait for the limit to reset, then re-run (this clears the marker).")
        return "__end__"

    new_activations = len(load_events(run_dir)) - state.get("starting_event_count", 0)
    max_activations = state.get("max_activations")
    if max_activations is not None and new_activations >= max_activations:
        print(f"[router] hard stop: {new_activations} new activations reached "
              f"--max-activations={max_activations}. Re-run to continue past this bound.")
        return "__end__"

    pack_dir = pack_dir_for_run(swarm_root, run_dir)
    roles = role_names(pack_dir)
    write_role = write_role_for_pack(pack_dir)

    moved_p = sweep_proposals(run_dir, roles, write_role)
    moved_t = sweep_tensions(run_dir)
    if moved_p or moved_t:
        subprocess.run(
            [sys.executable, str(swarm_root / "scripts" / "status.py"), str(run_dir)],
            check=True,
        )

    act = activatable(run_dir, roles, write_role, write_role_triggers_for_pack(pack_dir),
                       role_watches_for_pack(pack_dir))
    enabled_roles = state.get("enabled_roles")
    if enabled_roles is not None:
        # A human chose to run only a subset of roles this invocation (e.g. from
        # the dashboard's Run panel) — still compute the real activatable set
        # above (so sweeps/board.md stay correct), just don't dispatch anything
        # outside the chosen subset. A role left out this tick is still
        # genuinely activatable and will show up next time it's included.
        act = {r: reasons for r, reasons in act.items() if r in enabled_roles}
    if not act:
        return "__end__"

    # The check above bounds how many ticks happen, not how many activations:
    # one tick fans out to every activatable role at once, so at 19/20 with five
    # roles ready it would dispatch all five and finish at 24. Observed in the
    # wild at --max-activations=20 producing 53. Trim the fan-out to whatever
    # budget is actually left so the cap means what it says.
    #
    # Ordered by the pack's own role order rather than dict order, so which
    # roles get the remaining slots is deterministic and reproducible from the
    # pack definition — not an artefact of iteration order. A role dropped here
    # is still genuinely activatable and comes back on the next invocation.
    if max_activations is not None:
        remaining = max_activations - new_activations
        if remaining <= 0:
            return "__end__"
        if len(act) > remaining:
            ordered = [r for r in roles if r in act][:remaining]
            print(f"[router] {len(act)} roles activatable but only {remaining} "
                  f"activation(s) left under --max-activations={max_activations}; "
                  f"dispatching {', '.join(ordered)} this tick.")
            act = {r: act[r] for r in ordered}

    return [Send("activate_role", {**state, "role": r}) for r in act]
