#!/usr/bin/env python3
"""Scaffold a new run directory and seed the first activation.

Creates runs/<run-id>/ with the mailbox/tensions/proposals/log skeleton for
every role in the chosen pack, writes the immutable OBJECTIVE.md, seeds the
pack's entry role's inbox with the objective (every run starts by looking
outward before anyone proposes anything), and renders the initial board.md.

Roles are per-run, not global: --pack names a directory under packs/ whose
index.tsv + role charter files this run uses. Hard stops are per-pack too
(packs/<name>/HARDSTOPS.md) — never hardcoded here, since different packs
have entirely different write-authority roles and constraints (a landing-page
pack's "engineer" vs a job-search pack's "preparer" that must never submit
anything, for instance).

Usage: python3 init_run.py <run-id> --target <path> --objective "..." --pack <name>
       [--verify-cmd "npm run verify:pre"] [--entry-role <name>]
"""
import argparse
import subprocess
import sys
from pathlib import Path

from swarmlib import list_roles, now_iso, write_frontmatter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    ap.add_argument("--target", required=True, help="absolute path to the target directory/repo")
    ap.add_argument("--objective", required=True)
    ap.add_argument("--pack", required=True, help="name of a directory under packs/")
    ap.add_argument("--verify-cmd", default=None,
                     help="optional: a command the pack's write-authority role runs to verify a change (e.g. a build/test command). Not every pack has one.")
    ap.add_argument("--entry-role", default=None,
                     help="role whose inbox gets seeded with the objective (default: first role in the pack's index.tsv)")
    args = ap.parse_args()

    swarm_root = Path(__file__).resolve().parent.parent
    pack_dir = swarm_root / "packs" / args.pack
    if not (pack_dir / "index.tsv").exists():
        sys.exit(f"no such pack: {pack_dir} (expected {pack_dir / 'index.tsv'})")

    run_dir = swarm_root / "runs" / args.run_id
    if run_dir.exists():
        sys.exit(f"run already exists: {run_dir}")

    roles = list_roles(pack_dir)
    if not roles:
        sys.exit(f"pack {args.pack} has no roles in its index.tsv")
    entry_role = args.entry_role or roles[0]["name"]
    if entry_role not in [r["name"] for r in roles]:
        sys.exit(f"entry role '{entry_role}' not in pack {args.pack}")

    for r in roles:
        for sub in ("inbox", "sent", "consumed"):
            (run_dir / "mailbox" / r["name"] / sub).mkdir(parents=True, exist_ok=True)
    for d in ("tensions/open", "tensions/resolved", "proposals/open",
              "proposals/integrated", "proposals/done", "proposals/objections", "log",
              "state"):
        (run_dir / d).mkdir(parents=True, exist_ok=True)

    (run_dir / ".pack").write_text(args.pack + "\n")
    if args.verify_cmd:
        (run_dir / ".verify_cmd").write_text(args.verify_cmd + "\n")

    hardstops_path = pack_dir / "HARDSTOPS.md"
    hardstops = hardstops_path.read_text().strip() if hardstops_path.exists() else (
        "(this pack defines no HARDSTOPS.md — add one before running unattended)"
    )
    verify_line = f"\n**Verification command:** `{args.verify_cmd}`\n" if args.verify_cmd else ""

    (run_dir / "OBJECTIVE.md").write_text(f"""# Objective — {args.run_id}

**Target:** {args.target}
**Pack:** {args.pack}
{verify_line}
## Goal

{args.objective}

## Hard stops

{hardstops}
""")

    write_frontmatter(
        run_dir / "mailbox" / entry_role / "inbox" / "0001-from-init.md",
        {"from": "init", "to": entry_role, "at": now_iso()},
        f"Run objective:\n\n{args.objective}\n\nStart here — find the evidence other roles will propose from.",
    )

    subprocess.run([sys.executable, str(swarm_root / "scripts" / "status.py"), str(run_dir)], check=True)
    print(f"initialized run at {run_dir} (pack: {args.pack}, entry role: {entry_role})")


if __name__ == "__main__":
    main()
