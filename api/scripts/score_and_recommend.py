import argparse
import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import httpx
from dotenv import load_dotenv


@dataclass(frozen=True)
class CandidateContext:
    resume_id: int
    file_name: str
    file_path: str
    excerpt: str
    full_text: str


SYSTEM = (
    "你是资深招聘专家。你将根据岗位需求(JD)和候选人简历内容进行匹配评分。"
    "请输出严格 JSON，不要输出任何额外文字。"
)


def extract_json(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return json.dumps({"raw": text}, ensure_ascii=False)
    sliced = text[start : end + 1]
    try:
        obj = json.loads(sliced)
        return json.dumps(obj, ensure_ascii=False)
    except json.JSONDecodeError:
        return json.dumps({"raw": text}, ensure_ascii=False)


async def call_kimi(api_key: str, model: str, jd: str, candidate_text: str) -> dict:
    schema = {
        "score": 0,
        "reasons": ["", ""],
        "concerns": [""],
        "summary": "",
        "must_have_hit": [],
        "must_have_miss": [],
    }

    prompt = (
        "岗位需求(JD)：\n"
        + jd
        + "\n\n候选人简历（可能包含脱敏信息）：\n"
        + candidate_text
        + "\n\n请按以下 JSON schema 输出（字段必须齐全，reasons 至少 2 条，concerns 至少 1 条）：\n"
        + json.dumps(schema, ensure_ascii=False)
    )

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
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
                raise RuntimeError(response.text[:600])
            data = response.json()
            raw = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            parsed = extract_json(raw)
            return json.loads(parsed)
        except Exception as error:
            last_error = error
            await __import__("asyncio").sleep(1.2)
    if last_error is not None:
        raise last_error
    raise RuntimeError("kimi_call_failed")


def load_candidates(conn: sqlite3.Connection, resume_ids: list[int]) -> list[CandidateContext]:
    conn.row_factory = sqlite3.Row
    placeholders = ",".join(["?"] * len(resume_ids))
    rows = conn.execute(
        f"SELECT id, file_name, file_path, text FROM resumes WHERE id IN ({placeholders})",
        resume_ids,
    ).fetchall()
    base = {
        int(row["id"]): (str(row["file_name"]), str(row["file_path"]), str(row["text"]))
        for row in rows
    }

    chunk_rows = conn.execute(
        f"""
        SELECT resume_id, content
        FROM resume_chunks
        WHERE resume_id IN ({placeholders})
        ORDER BY resume_id, chunk_index
        """,
        resume_ids,
    ).fetchall()
    excerpts: dict[int, list[str]] = {rid: [] for rid in resume_ids}
    for row in chunk_rows:
        rid = int(row["resume_id"])
        if rid in excerpts and len(excerpts[rid]) < 2:
            excerpts[rid].append(str(row["content"]))

    result: list[CandidateContext] = []
    for rid in resume_ids:
        item = base.get(rid)
        if item is None:
            continue
        file_name, file_path, text = item
        excerpt = "\n\n".join(excerpts.get(rid, [])).strip()
        full_text = text[:12000]
        result.append(
            CandidateContext(
                resume_id=rid,
                file_name=file_name,
                file_path=file_path,
                excerpt=excerpt,
                full_text=full_text,
            )
        )
    return result


def retrieve_candidate_ids(conn: sqlite3.Connection, query: str, max_candidates: int) -> list[int]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT resume_id, bm25(resume_chunks_fts) AS score
        FROM resume_chunks_fts
        WHERE resume_chunks_fts MATCH ?
        ORDER BY score
        LIMIT 200
        """,
        (query,),
    ).fetchall()
    seen: set[int] = set()
    ids: list[int] = []
    for row in rows:
        rid = int(row["resume_id"])
        if rid in seen:
            continue
        seen.add(rid)
        ids.append(rid)
        if len(ids) >= max_candidates:
            break
    return ids


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/store/resumes.sqlite3")
    parser.add_argument("--jd", required=True)
    parser.add_argument("--query", default=None)
    parser.add_argument("--candidates", type=int, default=8)
    parser.add_argument("--top", type=int, default=3)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    load_dotenv(repo_root / "api" / ".env")

    api_key = os.getenv("KIMI_API_KEY")
    model = os.getenv("KIMI_MODEL", "kimi-k2.5")
    if not api_key or "请在这里填写" in api_key:
        raise SystemExit("missing_kimi_api_key")

    db_path = (repo_root / args.db).resolve()
    conn = sqlite3.connect(str(db_path))

    query = args.query or args.jd
    candidate_ids = retrieve_candidate_ids(conn, query=query, max_candidates=args.candidates)
    if not candidate_ids:
        print("no_candidates")
        return

    candidates = load_candidates(conn, candidate_ids)
    scored: list[dict] = []

    for candidate in candidates:
        candidate_text = (
            f"resume_id={candidate.resume_id}\nfile={candidate.file_name}\n\n"
            f"摘要片段：\n{candidate.excerpt}\n\n全文：\n{candidate.full_text}"
        )
        result = await call_kimi(
            api_key=api_key,
            model=model,
            jd=args.jd,
            candidate_text=candidate_text,
        )
        score = result.get("score", 0)
        try:
            score_num = float(score)
        except Exception:
            score_num = 0.0
        scored.append(
            {
                "resume_id": candidate.resume_id,
                "file_name": candidate.file_name,
                "file_path": candidate.file_path,
                "score": score_num,
                "result": result,
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    top_items = scored[: max(1, args.top)]

    output = {
        "jd": args.jd,
        "candidates_scored": len(scored),
        "top": top_items,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    asyncio_run = getattr(__import__("asyncio"), "run")
    asyncio_run(main())
