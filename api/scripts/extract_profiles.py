import argparse
import json
import os
import sqlite3
from pathlib import Path

import httpx
from dotenv import load_dotenv


SYSTEM = "你是一个资深招聘 HR 助手。请把简历文本抽取为结构化画像，输出严格 JSON，不要输出任何额外文字。"

PROFILE_SCHEMA = {
    "name": "",
    "years_total": None,
    "current_city": "",
    "education_level": "",
    "schools": [],
    "skills": [],
    "latest_title": "",
    "latest_company": "",
    "industries": [],
    "highlights": [],
    "risks": [],
}


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS resume_profiles (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          resume_id INTEGER NOT NULL UNIQUE,
          profile_json TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.commit()


def to_profile_text(data: object) -> str:
    return json.dumps(data, ensure_ascii=False)


async def call_kimi(api_key: str, model: str, text: str) -> str:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {
                "role": "user",
                "content": "请按这个 JSON schema 输出：\n"
                + to_profile_text(PROFILE_SCHEMA)
                + "\n\n以下是简历全文：\n"
                + text,
            },
        ],
    }
    last_error: Exception | None = None
    for _ in range(3):
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                response = await client.post(
                    "https://api.moonshot.cn/v1/chat/completions",
                    json=payload,
                    headers=headers,
                )
            if response.status_code >= 400:
                raise RuntimeError(response.text[:500])
            data = response.json()
            return (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
        except Exception as error:
            last_error = error
            await __import__("asyncio").sleep(1.2)
    if last_error is not None:
        raise last_error
    raise RuntimeError("kimi_call_failed")


def normalize_profile(raw: str) -> str:
    try:
        obj = json.loads(raw)
        return json.dumps(obj, ensure_ascii=False)
    except json.JSONDecodeError:
        wrapped = {"raw": raw}
        return json.dumps(wrapped, ensure_ascii=False)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/store/resumes.sqlite3")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--resume-id", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    load_dotenv(repo_root / "api" / ".env")

    api_key = os.getenv("KIMI_API_KEY")
    model = os.getenv("KIMI_MODEL", "kimi-k2.5")
    if not api_key or "请在这里填写" in api_key:
        raise SystemExit("missing_kimi_api_key")

    db_path = (repo_root / args.db).resolve()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    ensure_tables(conn)

    if args.resume_id is not None:
        rows = conn.execute(
            "SELECT id, text FROM resumes WHERE id = ?",
            (args.resume_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, text FROM resumes ORDER BY id LIMIT ?",
            (args.limit,),
        ).fetchall()

    if not rows:
        print("no_resume")
        return

    done = 0
    skipped = 0
    for row in rows:
        resume_id = int(row["id"])
        exists = conn.execute(
            "SELECT 1 FROM resume_profiles WHERE resume_id = ?",
            (resume_id,),
        ).fetchone()
        if exists and not args.force:
            skipped += 1
            continue

        raw = await call_kimi(api_key=api_key, model=model, text=str(row["text"])[:12000])
        normalized = normalize_profile(raw)
        conn.execute(
            "INSERT OR REPLACE INTO resume_profiles (resume_id, profile_json) VALUES (?, ?)",
            (resume_id, normalized),
        )
        conn.commit()
        done += 1
        print(f"resume_id={resume_id} ok")

    print(f"done={done} skipped={skipped}")


if __name__ == "__main__":
    asyncio_run = getattr(__import__("asyncio"), "run")
    asyncio_run(main())
