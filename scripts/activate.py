#!/usr/bin/env python3
"""Mechanical only: bundle exactly what one role activation is allowed to see.

This is the enforcement point for isolation: a role gets its own charter, the
current board snapshot, its unread inbox, and the shared contract's field
semantics — nothing else. It does not see other roles' reasoning, other
roles' inboxes, or the dispatcher's own context.

`build_bundle()` is imported directly by the LangGraph node (`langgraph/nodes.py`)
as well as this file's CLI wrapper — one implementation, two callers.

Usage: python3 activate.py <run_dir> <role>
"""
import sys
from pathlib import Path

from swarmlib import pack_dir_for_run, write_role_for_pack


def build_bundle(run_dir: Path, role: str, swarm_root: Path) -> str:
    run_dir = Path(run_dir)
    pack_dir = pack_dir_for_run(swarm_root, run_dir)

    charter_path = None
    with open(pack_dir / "index.tsv") as f:
        next(f)
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            name, purpose, charter = line.split("\t")
            if name == role:
                charter_path = pack_dir / charter
    if charter_path is None:
        raise ValueError(f"unknown role: {role} (not in {pack_dir / 'index.tsv'})")

    objective_path = run_dir / "OBJECTIVE.md"
    board_path = run_dir / "board.md"
    contract_path = swarm_root / "CONTRACT.md"
    inbox_dir = run_dir / "mailbox" / role / "inbox"
    inbox_files = sorted(inbox_dir.glob("*.md")) if inbox_dir.exists() else []

    parts = []
    parts.append(f"# Activation: role `{role}`\n")
    parts.append(
        "You are being activated once, as this role, in isolation. You do not see any "
        "other role's internal reasoning or this dispatcher's own context — only what "
        "follows. Act within your charter's Authority section. Your reply is validated "
        "against a fixed output schema (field semantics below) — you don't need to wrap "
        "it in a code block yourself, just answer with the fields it describes.\n"
    )
    parts.append(f"## Run objective\n\n{objective_path.read_text() if objective_path.exists() else '(none yet)'}\n")
    parts.append(f"## Your charter\n\n{charter_path.read_text()}\n")

    if role == write_role_for_pack(pack_dir):
        # The write role's working directory is the TARGET repo, not this run
        # directory — but proposals/tensions/mailboxes all live under the run
        # directory. Without this, "read the integrated proposal" has no
        # actual path to resolve against, and the role either can't find it
        # or (worse) guesses a wrong path relative to its own cwd and
        # concludes — incorrectly — that the file doesn't exist. Found from a
        # real activation: preparer looked for proposals/integrated/ inside
        # the target repo, reported a false "state mismatch," and messaged
        # drafter to "restore" files that were never missing.
        parts.append(
            f"## Where things actually live\n\nYour working directory is the target "
            f"repo. This run's own files (`board.md`, `proposals/`, `tensions/`, "
            f"`mailbox/`) are NOT under your working directory — they're at the "
            f"absolute path `{run_dir}`. To read an integrated proposal, look at "
            f"`{run_dir}/proposals/integrated/<id>-*.md`, not a relative "
            f"`proposals/integrated/` path (that resolves inside the target repo, "
            f"where it doesn't exist).\n"
        )

    parts.append(f"## Current board snapshot\n\n{board_path.read_text() if board_path.exists() else '(empty — this is the first activation of this run)'}\n")

    if inbox_files:
        parts.append("## Your unread inbox\n")
        for f in inbox_files:
            parts.append(f"### {f.name}\n\n{f.read_text()}\n")
        parts.append(
            f"(These {len(inbox_files)} message file(s) will be archived once you're "
            "processed — list them in `read` in your output.)\n"
        )
    else:
        parts.append("## Your unread inbox\n\n(empty)\n")

    parts.append(f"## Output field semantics\n\n{contract_path.read_text()}\n")

    return "\n".join(parts)


def main():
    run_dir = Path(sys.argv[1]).resolve()
    role = sys.argv[2]
    swarm_root = Path(__file__).resolve().parent.parent
    print(build_bundle(run_dir, role, swarm_root))


if __name__ == "__main__":
    main()
