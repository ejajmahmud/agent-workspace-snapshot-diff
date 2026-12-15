"""Unit tests for agent_workspace_snapshot_diff."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from agent_workspace_snapshot_diff import (
    SnapshotDiffError,
    build_rollback_plan,
    diff_snapshots,
    snapshot_directory,
    snapshot_mapping,
)
from agent_workspace_snapshot_diff.cli import main


class TestAgentWorkspaceSnapshotDiff(unittest.TestCase):
    def test_ast_signature_body_and_merkle_diff(self) -> None:
        s1 = snapshot_mapping(
            {
                "pkg/mod.py": "def fn(x: int) -> int:\n    return x + 1\n\ndef keep():\n    return 1\n",
                "notes.txt": "hello\n",
            }
        )
        s2 = snapshot_mapping(
            {
                "pkg/mod.py": "def fn(x: int, y: int = 0) -> int:\n    return x + y\n\ndef keep():\n    return 2\n",
                "pkg/extra.py": "def added_fn():\n    pass\n",
                "notes.txt": "hello\n",
            }
        )
        diff = diff_snapshots(s1, s2)
        self.assertTrue(diff.root_changed)
        self.assertEqual(diff.added_files, ("pkg/extra.py",))
        self.assertEqual(diff.modified_files, ("pkg/mod.py",))
        self.assertEqual(diff.unchanged_files, ("notes.txt",))

        changes = {(c.symbol, c.change_type) for c in diff.symbol_changes}
        self.assertIn(("fn", "modified_signature"), changes)
        self.assertIn(("keep", "modified_body"), changes)
        self.assertIn(("added_fn", "added"), changes)

        rb = build_rollback_plan(diff)
        self.assertFalse(rb.is_noop)
        self.assertEqual(rb.delete_paths, ("pkg/extra.py",))
        self.assertEqual(rb.restore_paths, ("pkg/mod.py",))

    def test_directory_snapshot_and_noop_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "core.py"
            p.write_text("def alpha():\n    return 42\n", encoding="utf-8")
            snap_a = snapshot_directory(tmp)
            snap_b = snapshot_directory(tmp)
            diff = diff_snapshots(snap_a, snap_b)
            self.assertFalse(diff.root_changed)
            self.assertTrue(build_rollback_plan(diff).is_noop)

    def test_errors(self) -> None:
        with self.assertRaises(SnapshotDiffError):
            snapshot_directory("/nonexistent/path/for/snapshot_test_12345")
        with self.assertRaises(SnapshotDiffError):
            snapshot_mapping({"": "data"})

    def test_cli_demo_and_error(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["status"], "ok")
        self.assertTrue(out["diff"]["root_changed"])

        err = io.StringIO()
        with redirect_stderr(err):
            bad_rc = main(["--before-dir", "."])
        self.assertEqual(bad_rc, 1)


if __name__ == "__main__":
    unittest.main()
