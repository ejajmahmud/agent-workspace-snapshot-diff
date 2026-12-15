"""Core Merkle-tree workspace snapshotter, Python AST symbol differ, and rollback planner."""
import ast
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple


DEFAULT_IGNORES: Tuple[str, ...] = (".git", "__pycache__", ".venv", "venv", ".pytest_cache")


class SnapshotDiffError(ValueError):
    """Raised when snapshot paths do not exist or inputs are malformed."""


@dataclass(frozen=True)
class SymbolSignature:
    """Extracted AST symbol metadata for a Python module."""

    qualname: str
    kind: str
    signature_hash: str
    body_hash: str
    start_line: int
    end_line: int


@dataclass(frozen=True)
class FileEntry:
    """Snapshot record for one tracked workspace file."""

    rel_path: str
    sha256: str
    size_bytes: int
    content_text: Optional[str] = None
    symbols: Tuple[SymbolSignature, ...] = ()


@dataclass(frozen=True)
class WorkspaceSnapshot:
    """Immutable Merkle-tree snapshot of a workspace directory or file mapping."""

    merkle_root: str
    dir_hashes: Dict[str, str]
    files: Dict[str, FileEntry]

    def to_dict(self) -> Dict[str, object]:
        return {
            "merkle_root": self.merkle_root,
            "file_count": len(self.files),
            "dir_count": len(self.dir_hashes),
            "files": {
                path: {
                    "sha256": entry.sha256,
                    "size_bytes": entry.size_bytes,
                    "symbol_count": len(entry.symbols),
                }
                for path, entry in sorted(self.files.items())
            },
        }


@dataclass(frozen=True)
class SymbolChange:
    """AST-level semantic symbol change inside a Python file."""

    rel_path: str
    symbol: str
    kind: str
    change_type: str
    old_lines: Optional[Tuple[int, int]]
    new_lines: Optional[Tuple[int, int]]

    def to_dict(self) -> Dict[str, object]:
        return {
            "rel_path": self.rel_path,
            "symbol": self.symbol,
            "kind": self.kind,
            "change_type": self.change_type,
            "old_lines": list(self.old_lines) if self.old_lines else None,
            "new_lines": list(self.new_lines) if self.new_lines else None,
        }


@dataclass(frozen=True)
class SnapshotDiff:
    """Complete file-level and AST-symbol diff between two workspace snapshots."""

    before_root: str
    after_root: str
    root_changed: bool
    added_files: Tuple[str, ...]
    removed_files: Tuple[str, ...]
    modified_files: Tuple[str, ...]
    unchanged_files: Tuple[str, ...]
    symbol_changes: Tuple[SymbolChange, ...]

    def to_dict(self) -> Dict[str, object]:
        return {
            "before_root": self.before_root,
            "after_root": self.after_root,
            "root_changed": self.root_changed,
            "added_files": list(self.added_files),
            "removed_files": list(self.removed_files),
            "modified_files": list(self.modified_files),
            "unchanged_files": list(self.unchanged_files),
            "symbol_changes": [s.to_dict() for s in self.symbol_changes],
        }


@dataclass(frozen=True)
class RollbackPlan:
    """Action plan to revert post-turn workspace back to pre-turn Merkle root."""

    target_merkle_root: str
    delete_paths: Tuple[str, ...]
    restore_paths: Tuple[str, ...]
    is_noop: bool

    def to_dict(self) -> Dict[str, object]:
        return {
            "target_merkle_root": self.target_merkle_root,
            "delete_paths": list(self.delete_paths),
            "restore_paths": list(self.restore_paths),
            "is_noop": self.is_noop,
        }


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _format_args(args: ast.arguments) -> str:
    parts: List[str] = []
    pos_only = getattr(args, "posonlyargs", [])
    for a in pos_only:
        parts.append(a.arg)
    if pos_only:
        parts.append("/")
    for a in args.args:
        ann = ast.dump(a.annotation) if a.annotation else ""
        parts.append(f"{a.arg}:{ann}")
    if args.vararg:
        parts.append(f"*{args.vararg.arg}")
    elif args.kwonlyargs:
        parts.append("*")
    for a in args.kwonlyargs:
        ann = ast.dump(a.annotation) if a.annotation else ""
        parts.append(f"{a.arg}:{ann}")
    if args.kwarg:
        parts.append(f"**{args.kwarg.arg}")
    defaults = [ast.dump(d) for d in args.defaults]
    kw_defaults = [ast.dump(d) if d is not None else "None" for d in args.kw_defaults]
    return f"({','.join(parts)})|def={defaults}|kwdef={kw_defaults}"


def extract_python_symbols(source_text: str) -> Tuple[SymbolSignature, ...]:
    """Extract normalized AST signatures and body hashes for functions, methods, and classes."""
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return ()

    symbols: List[SymbolSignature] = []

    def visit_node(node: ast.AST, prefix: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qual = f"{prefix}.{node.name}" if prefix else node.name
            ret = ast.dump(node.returns) if node.returns else ""
            decs = [ast.dump(d) for d in node.decorator_list]
            sig_str = f"{type(node).__name__}:{qual}:{_format_args(node.args)}->{ret}|dec={decs}"
            body_str = "|".join(ast.dump(stmt, include_attributes=False) for stmt in node.body)
            symbols.append(
                SymbolSignature(
                    qualname=qual,
                    kind="async_function" if isinstance(node, ast.AsyncFunctionDef) else "function",
                    signature_hash=_sha256_text(sig_str),
                    body_hash=_sha256_text(body_str),
                    start_line=getattr(node, "lineno", 1),
                    end_line=getattr(node, "end_lineno", getattr(node, "lineno", 1)),
                )
            )
        elif isinstance(node, ast.ClassDef):
            qual = f"{prefix}.{node.name}" if prefix else node.name
            bases = [ast.dump(b) for b in node.bases]
            decs = [ast.dump(d) for d in node.decorator_list]
            sig_str = f"ClassDef:{qual}:bases={bases}|dec={decs}"
            body_str = "|".join(ast.dump(stmt, include_attributes=False) for stmt in node.body)
            symbols.append(
                SymbolSignature(
                    qualname=qual,
                    kind="class",
                    signature_hash=_sha256_text(sig_str),
                    body_hash=_sha256_text(body_str),
                    start_line=getattr(node, "lineno", 1),
                    end_line=getattr(node, "end_lineno", getattr(node, "lineno", 1)),
                )
            )
            for child in node.body:
                visit_node(child, qual)

    for top in tree.body:
        visit_node(top, "")
    return tuple(symbols)


def _compute_merkle_tree(files: Mapping[str, FileEntry]) -> Tuple[str, Dict[str, str]]:
    """Compute bottom-up directory Merkle hashes and root digest."""
    dir_children: Dict[str, List[Tuple[str, str]]] = {"": []}
    all_dirs: Set[str] = {""}

    for rel_path in sorted(files.keys()):
        parts = rel_path.split("/")
        for idx in range(1, len(parts)):
            d = "/".join(parts[:idx])
            all_dirs.add(d)
            dir_children.setdefault(d, [])

    # Sort deepest directories first for bottom-up Merkle aggregation.
    sorted_dirs = sorted(all_dirs, key=lambda d: (-d.count("/") if d else 1, d))
    dir_hashes: Dict[str, str] = {}

    for d in sorted_dirs:
        entries: List[str] = []
        # Direct child files in this directory
        for rel_path, entry in sorted(files.items()):
            parent = "/".join(rel_path.split("/")[:-1])
            if parent == d:
                name = rel_path.split("/")[-1]
                entries.append(f"F:{name}:{entry.sha256}")
        # Direct child subdirectories
        for sub in sorted(all_dirs):
            if not sub:
                continue
            sub_parent = "/".join(sub.split("/")[:-1])
            if sub_parent == d:
                sub_name = sub.split("/")[-1]
                entries.append(f"D:{sub_name}:{dir_hashes[sub]}")
        dir_hashes[d] = _sha256_text("\n".join(entries))

    return dir_hashes[""], dir_hashes


def snapshot_mapping(file_map: Mapping[str, str]) -> WorkspaceSnapshot:
    """Create a Merkle-tree snapshot from an in-memory mapping of rel_path -> text."""
    entries: Dict[str, FileEntry] = {}
    for raw_path, text in sorted(file_map.items()):
        norm_path = raw_path.replace("\\", "/").lstrip("/")
        if not norm_path:
            raise SnapshotDiffError("File path cannot be empty.")
        raw_bytes = text.encode("utf-8")
        syms = extract_python_symbols(text) if norm_path.endswith(".py") else ()
        entries[norm_path] = FileEntry(
            rel_path=norm_path,
            sha256=_sha256_bytes(raw_bytes),
            size_bytes=len(raw_bytes),
            content_text=text,
            symbols=syms,
        )
    root, dir_hashes = _compute_merkle_tree(entries)
    return WorkspaceSnapshot(merkle_root=root, dir_hashes=dir_hashes, files=entries)


def snapshot_directory(
    root_dir: str,
    ignore_names: Iterable[str] = DEFAULT_IGNORES,
) -> WorkspaceSnapshot:
    """Walk a filesystem directory and build its Merkle-tree + AST snapshot."""
    base = Path(root_dir)
    if not base.exists() or not base.is_dir():
        raise SnapshotDiffError(f"Directory does not exist: {root_dir}")
    ignores = set(ignore_names)
    entries: Dict[str, FileEntry] = {}

    for current, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in ignores)
        for fname in sorted(filenames):
            if fname in ignores:
                continue
            full_path = Path(current) / fname
            rel_path = full_path.relative_to(base).as_posix()
            raw_bytes = full_path.read_bytes()
            syms: Tuple[SymbolSignature, ...] = ()
            text_val: Optional[str] = None
            if rel_path.endswith(".py"):
                text_val = raw_bytes.decode("utf-8", errors="replace")
                syms = extract_python_symbols(text_val)
            entries[rel_path] = FileEntry(
                rel_path=rel_path,
                sha256=_sha256_bytes(raw_bytes),
                size_bytes=len(raw_bytes),
                content_text=text_val,
                symbols=syms,
            )

    root, dir_hashes = _compute_merkle_tree(entries)
    return WorkspaceSnapshot(merkle_root=root, dir_hashes=dir_hashes, files=entries)


def _diff_symbols(rel_path: str, before_syms: Sequence[SymbolSignature], after_syms: Sequence[SymbolSignature]) -> List[SymbolChange]:
    b_map = {s.qualname: s for s in before_syms}
    a_map = {s.qualname: s for s in after_syms}
    changes: List[SymbolChange] = []

    for qname in sorted(set(b_map.keys()) | set(a_map.keys())):
        old = b_map.get(qname)
        new = a_map.get(qname)
        if old is None and new is not None:
            changes.append(
                SymbolChange(rel_path, qname, new.kind, "added", None, (new.start_line, new.end_line))
            )
        elif old is not None and new is None:
            changes.append(
                SymbolChange(rel_path, qname, old.kind, "removed", (old.start_line, old.end_line), None)
            )
        elif old is not None and new is not None:
            if old.signature_hash != new.signature_hash:
                changes.append(
                    SymbolChange(
                        rel_path,
                        qname,
                        new.kind,
                        "modified_signature",
                        (old.start_line, old.end_line),
                        (new.start_line, new.end_line),
                    )
                )
            elif old.body_hash != new.body_hash:
                changes.append(
                    SymbolChange(
                        rel_path,
                        qname,
                        new.kind,
                        "modified_body",
                        (old.start_line, old.end_line),
                        (new.start_line, new.end_line),
                    )
                )
    return changes


def diff_snapshots(before: WorkspaceSnapshot, after: WorkspaceSnapshot) -> SnapshotDiff:
    """Compute file deltas and Python AST symbol changes between two snapshots."""
    if before.merkle_root == after.merkle_root:
        return SnapshotDiff(
            before_root=before.merkle_root,
            after_root=after.merkle_root,
            root_changed=False,
            added_files=(),
            removed_files=(),
            modified_files=(),
            unchanged_files=tuple(sorted(before.files.keys())),
            symbol_changes=(),
        )

    b_paths = set(before.files.keys())
    a_paths = set(after.files.keys())
    added = sorted(a_paths - b_paths)
    removed = sorted(b_paths - a_paths)
    common = sorted(b_paths & a_paths)

    modified: List[str] = []
    unchanged: List[str] = []
    symbol_changes: List[SymbolChange] = []

    for p in added:
        symbol_changes.extend(_diff_symbols(p, (), after.files[p].symbols))
    for p in removed:
        symbol_changes.extend(_diff_symbols(p, before.files[p].symbols, ()))
    for p in common:
        bf = before.files[p]
        af = after.files[p]
        if bf.sha256 == af.sha256:
            unchanged.append(p)
        else:
            modified.append(p)
            symbol_changes.extend(_diff_symbols(p, bf.symbols, af.symbols))

    return SnapshotDiff(
        before_root=before.merkle_root,
        after_root=after.merkle_root,
        root_changed=True,
        added_files=tuple(added),
        removed_files=tuple(removed),
        modified_files=tuple(modified),
        unchanged_files=tuple(unchanged),
        symbol_changes=tuple(symbol_changes),
    )


def build_rollback_plan(diff: SnapshotDiff) -> RollbackPlan:
    """Build deterministic rollback steps to restore the pre-turn Merkle root."""
    restore = sorted(list(diff.modified_files) + list(diff.removed_files))
    delete = sorted(diff.added_files)
    return RollbackPlan(
        target_merkle_root=diff.before_root,
        delete_paths=tuple(delete),
        restore_paths=tuple(restore),
        is_noop=(not diff.root_changed),
    )
