import argparse
import os
import sqlite3
from pathlib import Path


def chunk_text(text: str, max_chars: int, overlap: int) -> list[str]:
    normalized = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    normalized = normalized.strip()
    if not normalized:
        return []

    chunks: list[str] = []
    start = 0
    length = len(normalized)
    while start < length:
        end = min(start + max_chars, length)
        chunk = normalized[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= length:
            break
        start = max(0, end - overlap)
    return chunks


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS resumes (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          file_path TEXT NOT NULL,
          file_name TEXT NOT NULL,
          ext TEXT NOT NULL,
          text TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS resume_chunks (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          resume_id INTEGER NOT NULL,
          chunk_index INTEGER NOT NULL,
          content TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS resume_chunks_fts
        USING fts5(
          content,
          resume_id UNINDEXED,
          chunk_id UNINDEXED,
          tokenize = 'unicode61'
        )
        """
    )
    conn.commit()


def reset_db(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS resume_chunks_fts")
    conn.execute("DROP TABLE IF EXISTS resume_chunks")
    conn.execute("DROP TABLE IF EXISTS resumes")
    conn.commit()


def read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def iter_resume_files(input_dir: Path, exts: set[str]) -> list[Path]:
    files: list[Path] = []
    for path in input_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() in exts:
            files.append(path)
    files.sort()
    return files


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/resumes/txt")
    parser.add_argument("--db", default="data/store/resumes.sqlite3")
    parser.add_argument("--max-chars", type=int, default=900)
    parser.add_argument("--overlap", type=int, default=120)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    input_dir = (repo_root / args.input).resolve()
    db_path = (repo_root / args.db).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    if not input_dir.exists():
        raise SystemExit(f"input_not_found: {input_dir}")

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")

    if args.reset:
        reset_db(conn)
    init_db(conn)

    files = iter_resume_files(input_dir, {".txt"})
    if not files:
        raise SystemExit(f"no_files: {input_dir}")

    inserted_resumes = 0
    inserted_chunks = 0

    for file_path in files:
        text = read_text_file(file_path).strip()
        if not text:
            continue

        relative_path = str(file_path.relative_to(repo_root)).replace("\\", "/")
        cursor = conn.execute(
            "INSERT INTO resumes (file_path, file_name, ext, text) VALUES (?, ?, ?, ?)",
            (relative_path, file_path.name, file_path.suffix.lower(), text),
        )
        resume_id = int(cursor.lastrowid)
        inserted_resumes += 1

        chunks = chunk_text(text, max_chars=args.max_chars, overlap=args.overlap)
        for chunk_index, chunk in enumerate(chunks):
            cursor = conn.execute(
                "INSERT INTO resume_chunks (resume_id, chunk_index, content) VALUES (?, ?, ?)",
                (resume_id, chunk_index, chunk),
            )
            chunk_id = int(cursor.lastrowid)
            conn.execute(
                "INSERT INTO resume_chunks_fts (content, resume_id, chunk_id) VALUES (?, ?, ?)",
                (chunk, resume_id, chunk_id),
            )
            inserted_chunks += 1

    conn.commit()

    print(
        f"db={db_path} resumes={inserted_resumes} chunks={inserted_chunks} input={input_dir}"
    )


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    main()
