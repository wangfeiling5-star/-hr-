import argparse
import sqlite3
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/store/resumes.sqlite3")
    parser.add_argument("--q", required=True)
    parser.add_argument("--k", type=int, default=10)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    db_path = (repo_root / args.db).resolve()

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    rows = conn.execute(
        """
        SELECT
          resume_chunks_fts.chunk_id AS chunk_id,
          resume_chunks_fts.resume_id AS resume_id,
          snippet(resume_chunks_fts, 0, '[', ']', '…', 24) AS snippet,
          bm25(resume_chunks_fts) AS score
        FROM resume_chunks_fts
        WHERE resume_chunks_fts MATCH ?
        ORDER BY score
        LIMIT ?
        """,
        (args.q, args.k),
    ).fetchall()

    if not rows:
        print("no_result")
        return

    resume_ids = sorted({int(row["resume_id"]) for row in rows})
    resume_rows = conn.execute(
        f"SELECT id, file_path, file_name FROM resumes WHERE id IN ({','.join(['?'] * len(resume_ids))})",
        resume_ids,
    ).fetchall()
    resume_map = {int(row["id"]): (row["file_path"], row["file_name"]) for row in resume_rows}

    for row in rows:
        resume_id = int(row["resume_id"])
        file_path, file_name = resume_map.get(resume_id, ("", ""))
        print(
            f"score={float(row['score']):.4f} resume_id={resume_id} file={file_name} path={file_path} snippet={row['snippet']}"
        )


if __name__ == "__main__":
    main()
