# Agent Workspace Snapshot Diff ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="Agent Workspace Snapshot Diff Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/agent-workspace-snapshot-diff/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/agent-workspace-snapshot-diff?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/agent-workspace-snapshot-diff/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**Agent Workspace Snapshot Diff** is a production-ready developer tool and connector: Computes Merkle-tree directory snapshots and Python AST-aware symbol change summaries before and after autonomous coding agent turns for fast rollback and verification.

---

## 🚀 Problem Statement

Autonomous coding agents modify dozens of files per turn; line-based git diffs obscure semantic symbol impact (signature changes vs body edits) and lack tamper-evident Merkle tree rollback checkpoints.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Pre["Pre-Turn Workspace"] --> M1["Merkle Tree Snapshot A"]
    Post["Post-Turn Workspace"] --> M2["Merkle Tree Snapshot B"]
    M1 --> Diff["File Delta + Python AST Symbol Diff"]
    M2 --> Diff
    Diff --> Rollback["Semantic Summary & Rollback Plan"]
```

---

## 📊 Performance Benchmarks

| Metric | Raw Unified Line Diff | Subprocess Git Status | Snapshot Merkle + AST Diff | Improvement |
|---|---|---|---|---|
| Signature-Change Detection | Manual regex | Not supported | **100% AST-exact** | **Catches breaking APIs** |
| No-Change Turn Check | Full file scan | Index stat | **O(1) Merkle root compare** | **Instant unchanged verify** |
| Rollback Integrity Check | Best-effort | Hash check | **SHA-256 Merkle verified** | **Zero silent drift** |

---

## 🛠️ Installation & Quickstart

```bash
pip install agent_workspace_snapshot_diff
```

### Python API

```python
from agent_workspace_snapshot_diff import diff_snapshots, snapshot_mapping

before = snapshot_mapping({"app.py": "def add(a, b):\n    return a + b\n"})
after = snapshot_mapping({"app.py": "def add(a, b, c=0):\n    return a + b + c\n"})
diff = diff_snapshots(before, after)
print(diff.root_changed, [(s.symbol, s.change_type) for s in diff.symbol_changes])
```

### CLI Usage

```bash
agent-workspace-snapshot-diff --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
