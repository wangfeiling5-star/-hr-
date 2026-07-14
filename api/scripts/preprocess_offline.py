import argparse
import asyncio
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

from build_resume_fts import chunk_text, init_db, iter_resume_files, read_text_file, reset_db
from extract_profiles import call_kimi, normalize_profile


PROFILE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS resume_profiles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  resume_id INTEGER NOT NULL UNIQUE,
  profile_json TEXT NOT NULL,
  extractor TEXT NOT NULL DEFAULT 'kimi',
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
)
"""


def heuristic_profile(file_name: str, text: str) -> dict[str, object]:
    name = re.split(r"[-_（(\\s]", file_name.rsplit(".", 1)[0], maxsplit=1)[0].strip()
    skills_seed = [
        "Python",
        "Java",
        "React",
        "SQL",
        "Linux",
        "云计算",
        "数据分析",
        "机器学习",
        "项目管理",
        "Android",
    ]
    skills = [skill for skill in skills_seed if skill.lower() in text.lower()]
    schools = re.findall(r"[\u4e00-\u9fff]{2,20}(?:大学|学院)", text)
    year_match = re.search(r"(\d+(?:\.\d+)?)\s*年", text)
    return {
        "name": name,
        "years_total": float(year_match.group(1)) if year_match else None,
        "current_city": "",
        "education_level": "硕士" if "硕士" in text else "本科" if "本科" in text else "",
        "schools": list(dict.fromkeys(schools))[:3],
        "skills": skills,
        "latest_title": "",
        "latest_company": "",
        "industries": [],
        "highlights": [],
        "risks": ["heuristic_profile_not_llm"],
    }


def ensure_profile_table(conn: sqlite3.Connection) -> None:
    conn.execute(PROFILE_TABLE_SQL)
    existing = {row[1] for row in conn.execute("PRAGMA table_info(resume_profiles)").fetchall()}
    if "extractor" not in existing:
        conn.execute("ALTER TABLE resume_profiles ADD COLUMN extractor TEXT NOT NULL DEFAULT 'kimi'")
    if "updated_at" not in existing:
        conn.execute("ALTER TABLE resume_profiles ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")
    conn.commit()


def build_sqlite(
    repo_root: Path,
    input_dir: Path,
    db_path: Path,
    max_chars: int,
    overlap: int,
    reset: bool,
) -> tuple[int, int]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    if reset:
        reset_db(conn)
        conn.execute("DROP TABLE IF EXISTS resume_profiles")
        conn.commit()
    init_db(conn)
    ensure_profile_table(conn)

    files = iter_resume_files(input_dir, {".txt"})
    if not files:
        raise SystemExit(f"no_txt_resumes: {input_dir}")

    inserted_resumes = 0
    inserted_chunks = 0
    for file_path in files:
        text = read_text_file(file_path).strip()
        if not text:
            continue
        relative_path = str(file_path.relative_to(repo_root)).replace("\\", "/")
        exists = conn.execute(
            "SELECT id FROM resumes WHERE file_path = ?",
            (relative_path,),
        ).fetchone()
        if exists:
            continue
        cursor = conn.execute(
            "INSERT INTO resumes (file_path, file_name, ext, text) VALUES (?, ?, ?, ?)",
            (relative_path, file_path.name, file_path.suffix.lower(), text),
        )
        resume_id = int(cursor.lastrowid)
        inserted_resumes += 1
        for chunk_index, chunk in enumerate(chunk_text(text, max_chars=max_chars, overlap=overlap)):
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
    return inserted_resumes, inserted_chunks


async def build_profiles(
    repo_root: Path,
    db_path: Path,
    mode: str,
    limit: int | None,
    force: bool,
) -> tuple[int, int]:
    load_dotenv(repo_root / "api" / ".env")
    api_key = os.getenv("KIMI_API_KEY")
    model = os.getenv("KIMI_MODEL", "kimi-k2.5")
    can_use_kimi = bool(api_key and "请在这里填写" not in api_key)
    if mode == "kimi" and not can_use_kimi:
        raise SystemExit("missing_kimi_api_key")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    ensure_profile_table(conn)
    sql = "SELECT id, file_name, text FROM resumes ORDER BY id"
    if limit is not None:
        sql += " LIMIT ?"
        rows = conn.execute(sql, (limit,)).fetchall()
    else:
        rows = conn.execute(sql).fetchall()

    done = 0
    skipped = 0
    for row in rows:
        resume_id = int(row["id"])
        exists = conn.execute(
            "SELECT 1 FROM resume_profiles WHERE resume_id = ?",
            (resume_id,),
        ).fetchone()
        if exists and not force:
            skipped += 1
            continue

        extractor = "heuristic"
        if mode in {"auto", "kimi"} and can_use_kimi:
            raw = await call_kimi(api_key=str(api_key), model=model, text=str(row["text"])[:12000])
            profile_json = normalize_profile(raw)
            extractor = "kimi"
        else:
            profile_json = json.dumps(
                heuristic_profile(str(row["file_name"]), str(row["text"])),
                ensure_ascii=False,
            )

        conn.execute(
            """
            INSERT INTO resume_profiles (resume_id, profile_json, extractor, updated_at)
            VALUES (?, ?, ?, datetime('now'))
            ON CONFLICT(resume_id) DO UPDATE SET
              profile_json = excluded.profile_json,
              extractor = excluded.extractor,
              updated_at = datetime('now')
            """,
            (resume_id, profile_json, extractor),
        )
        conn.commit()
        done += 1
    return done, skipped


def build_chroma(repo_root: Path, db: str, chroma_dir: str, reset: bool) -> None:
    command = [
        sys.executable,
        str(repo_root / "api" / "scripts" / "build_resume_chroma.py"),
        "--db",
        db,
        "--chroma-dir",
        chroma_dir,
    ]
    if reset:
        command.append("--reset")
    subprocess.run(command, cwd=str(repo_root), check=True)


def verify(repo_root: Path, db_path: Path, chroma_dir: Path, collection_name: str) -> None:
    conn = sqlite3.connect(str(db_path))
    counts = {
        "resumes": conn.execute("SELECT count(*) FROM resumes").fetchone()[0],
        "chunks": conn.execute("SELECT count(*) FROM resume_chunks").fetchone()[0],
        "profiles": conn.execute("SELECT count(*) FROM resume_profiles").fetchone()[0],
    }
    import chromadb

    client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = client.get_collection(collection_name)
    counts["chroma"] = collection.count()
    print(
        "verify "
        + " ".join(f"{key}={value}" for key, value in counts.items())
        + f" db={db_path} chroma={chroma_dir}"
    )


async def main() -> None:
    parser = argparse.ArgumentParser(description="Build reusable offline resume data stores.")
    parser.add_argument("--input", default="data/resumes/txt")
    parser.add_argument("--db", default="data/store/resumes.sqlite3")
    parser.add_argument("--chroma-dir", default="data/store/chroma")
    parser.add_argument("--collection", default="resume_chunks")
    parser.add_argument("--max-chars", type=int, default=900)
    parser.add_argument("--overlap", type=int, default=120)
    parser.add_argument("--profile-mode", choices=["auto", "kimi", "heuristic"], default="auto")
    parser.add_argument("--profile-limit", type=int, default=None)
    parser.add_argument("--force-profiles", action="store_true")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--skip-profiles", action="store_true")
    parser.add_argument("--skip-chroma", action="store_true")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    input_dir = (repo_root / args.input).resolve()
    db_path = (repo_root / args.db).resolve()
    chroma_dir = (repo_root / args.chroma_dir).resolve()
    if not input_dir.exists():
        raise SystemExit(f"input_not_found: {input_dir}")

    inserted_resumes, inserted_chunks = build_sqlite(
        repo_root=repo_root,
        input_dir=input_dir,
        db_path=db_path,
        max_chars=args.max_chars,
        overlap=args.overlap,
        reset=args.reset,
    )
    print(f"sqlite db={db_path} inserted_resumes={inserted_resumes} inserted_chunks={inserted_chunks}")

    if not args.skip_chroma:
        build_chroma(repo_root=repo_root, db=args.db, chroma_dir=args.chroma_dir, reset=args.reset)

    if not args.skip_profiles:
        done, skipped = await build_profiles(
            repo_root=repo_root,
            db_path=db_path,
            mode=args.profile_mode,
            limit=args.profile_limit,
            force=args.force_profiles,
        )
        print(f"profiles done={done} skipped={skipped} mode={args.profile_mode}")

    if not args.skip_chroma:
        verify(repo_root=repo_root, db_path=db_path, chroma_dir=chroma_dir, collection_name=args.collection)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    asyncio.run(main())
