"""Graph state. A thin per-tick mirror, not an accumulating store — the
run directory's files (mailbox/tensions/proposals/log) remain the sole
source of truth. State exists only to carry Send fan-out/fan-in through
one graph tick.
"""
import operator
from typing import Annotated, TypedDict


class SwarmState(TypedDict):
    run_dir: str
    swarm_root: str
    target_repo: str
    role: str  # only set on a per-activation Send payload, not the top-level state
    results: Annotated[list[dict], operator.add]
    starting_event_count: int  # events.ndjson length when this invocation began
    max_activations: int  # hard stop after this many NEW activations this invocation
    # Subset of roles this invocation may dispatch (None = all). This MUST be
    # declared here: LangGraph drops any state key missing from this TypedDict,
    # so when it was only passed in the initial dict, router.py read it back as
    # None and the --roles flag silently did nothing — every "cheap" run
    # restricted to two roles was in fact running all of them, scout included.
    enabled_roles: set[str] | None
