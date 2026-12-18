#!/usr/bin/env python3
"""Generate <target>/PROFILE.md from nik-context's real chunks.

The job-search pack's charters expect a flat PROFILE.md so the pack itself stays
generic/reusable, not hardcoded to one person's knowledge-base structure. This is
the one-time sync step from the actual source of truth (nik-context) — re-run
whenever current-role or job-search-criteria changes there.

Usage: python3 sync_profile.py --context-repo <path> --target <path>
"""
import sys
from pathlib import Path

CHUNKS = ["current-role", "job-search-criteria", "agent-swarm-project", "applied-companies"]


def main():
    context_repo = Path(sys.argv[sys.argv.index("--context-repo") + 1]).resolve()
    target = Path(sys.argv[sys.argv.index("--target") + 1]).resolve()
    target.mkdir(parents=True, exist_ok=True)

    parts = ["# Profile\n\n_Generated from nik-context. Do not hand-edit; re-run "
             "sync_profile.py after updating the source chunks instead._\n"]
    for chunk in CHUNKS:
        src = context_repo / "_summaries" / f"{chunk}.md"
        if not src.exists():
            sys.exit(f"missing chunk: {src}")
        parts.append(src.read_text())

    (target / "PROFILE.md").write_text("\n---\n\n".join(parts))
    print(f"wrote {target / 'PROFILE.md'} from {len(CHUNKS)} nik-context chunks")


if __name__ == "__main__":
    main()
