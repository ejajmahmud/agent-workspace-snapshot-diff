"""CLI entrypoint for agent-workspace-snapshot-diff."""
import argparse
import json
import sys
from typing import List, Optional

from .core import (
    SnapshotDiffError,
    build_rollback_plan,
    diff_snapshots,
    snapshot_directory,
    snapshot_mapping,
)


def _run_demo() -> dict:
    before = snapshot_mapping(
        {
            "src/auth.py": (
                "def verify_token(token: str) -> bool:\n"
                "    return len(token) > 8\n\n"
                "class SessionStore:\n"
                "    def get(self, sid: str) -> str:\n"
                "        return sid\n"
            ),
            "README.md": "# Demo Repo\n",
        }
    )
    after = snapshot_mapping(
        {
            "src/auth.py": (
                "def verify_token(token: str, strict: bool = True) -> bool:\n"
                "    return len(token) > 12 if strict else len(token) > 8\n\n"
                "class SessionStore:\n"
                "    def get(self, sid: str) -> str:\n"
                "        return sid.strip()\n"
            ),
            "src/audit.py": "def log_event(name: str) -> str:\n    return name\n",
            "README.md": "# Demo Repo\n",
        }
    )
    diff = diff_snapshots(before, after)
    rollback = build_rollback_plan(diff)
    return {
        "status": "ok",
        "diff": diff.to_dict(),
        "rollback_plan": rollback.to_dict(),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-workspace-snapshot-diff",
        description="Compute Merkle-tree workspace snapshots and Python AST symbol diffs.",
    )
    parser.add_argument("--before-dir", default=None, help="Path to pre-turn workspace directory")
    parser.add_argument("--after-dir", default=None, help="Path to post-turn workspace directory")
    parser.add_argument("--demo", action="store_true", help="Run built-in before/after coding turn diff demo")
    args = parser.parse_args(argv)

    try:
        if args.before_dir and args.after_dir:
            s1 = snapshot_directory(args.before_dir)
            s2 = snapshot_directory(args.after_dir)
            diff = diff_snapshots(s1, s2)
            rollback = build_rollback_plan(diff)
            payload = {"status": "ok", "diff": diff.to_dict(), "rollback_plan": rollback.to_dict()}
        elif args.before_dir or args.after_dir:
            raise SnapshotDiffError("Provide both --before-dir and --after-dir, or use --demo.")
        else:
            payload = _run_demo()
        print(json.dumps(payload, indent=2))
        return 0
    except SnapshotDiffError as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
