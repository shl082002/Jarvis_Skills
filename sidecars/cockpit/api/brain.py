"""brain.db v0 — FTS5 index over workroom + kit knowledge paths."""
from __future__ import annotations

import sqlite3
from pathlib import Path

DEFAULT_GLOBS = (
    "**/*.md",
    "**/*.yaml",
    "**/*.yml",
    "**/*.json",
    "**/SKILL.md",
)

SKIP_PARTS = {
    ".git",
    "node_modules",
    ".venv",
    "dist",
    "__pycache__",
    "scratch",
}


def brain_path(workroom: Path) -> Path:
    return workroom / "brain.db"


def connect_brain(workroom: Path) -> sqlite3.Connection:
    workroom.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(brain_path(workroom)))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5(
          path UNINDEXED,
          root UNINDEXED,
          body,
          tokenize='porter unicode61'
        );
        """
    )
    conn.commit()
    return conn


def _should_index(path: Path) -> bool:
    parts = set(path.parts)
    if parts & SKIP_PARTS:
        return False
    if path.name.startswith(".") and path.suffix not in {".md", ".yaml", ".yml"}:
        return False
    if path.suffix.lower() not in {".md", ".yaml", ".yml", ".json", ".txt", ".sh", ".py"}:
        return False
    try:
        if path.stat().st_size > 512_000:
            return False
    except OSError:
        return False
    return True


def _iter_files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    out: list[Path] = []
    for path in root.rglob("*"):
        if path.is_file() and _should_index(path):
            out.append(path)
    return out


def reindex(workroom: Path, *, kit_root: Path | None = None, project_root: Path | None = None) -> int:
    roots: list[tuple[str, Path]] = [("workroom", workroom)]
    if kit_root and kit_root.is_dir():
        roots.append(("kit", kit_root))
        academy = kit_root / "academy"
        if academy.is_dir():
            roots.append(("academy", academy))
    if project_root and project_root.is_dir():
        chronicle = project_root / ".jarvis" / "chronicle"
        memory = project_root / ".jarvis" / "memory"
        if chronicle.is_dir():
            roots.append(("chronicle", chronicle))
        if memory.is_dir():
            roots.append(("memory", memory))

    conn = connect_brain(workroom)
    try:
        conn.execute("DELETE FROM docs")
        count = 0
        for label, root in roots:
            for path in _iter_files(root):
                try:
                    text = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if not text.strip():
                    continue
                rel = str(path)
                conn.execute(
                    "INSERT INTO docs(path, root, body) VALUES (?,?,?)",
                    (rel, label, text[:200_000]),
                )
                count += 1
        from store import now_iso

        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('last_reindex_at', ?)",
            (now_iso(),),
        )
        conn.commit()
        return count
    finally:
        conn.close()


def recall(workroom: Path, query: str, *, limit: int = 8) -> list[dict]:
    query = (query or "").strip()
    if not query:
        return []
    if not brain_path(workroom).is_file():
        return []
    conn = connect_brain(workroom)
    try:
        rows = conn.execute(
            """SELECT path, root, snippet(docs, 2, '…', '…', '…', 48) AS snippet,
                      bm25(docs) AS rank
               FROM docs WHERE docs MATCH ?
               ORDER BY rank LIMIT ?""",
            (query, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
