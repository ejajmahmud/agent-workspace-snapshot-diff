"""Agent Workspace Snapshot Diff: Merkle-tree directory snapshots & Python AST symbol diffs."""
from .core import (
    FileEntry,
    RollbackPlan,
    SnapshotDiff,
    SnapshotDiffError,
    SymbolChange,
    WorkspaceSnapshot,
    build_rollback_plan,
    diff_snapshots,
    extract_python_symbols,
    snapshot_directory,
    snapshot_mapping,
)

__version__ = "0.1.0"
__all__ = [
    "FileEntry",
    "RollbackPlan",
    "SnapshotDiff",
    "SnapshotDiffError",
    "SymbolChange",
    "WorkspaceSnapshot",
    "build_rollback_plan",
    "diff_snapshots",
    "extract_python_symbols",
    "snapshot_directory",
    "snapshot_mapping",
]
