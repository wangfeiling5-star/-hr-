from __future__ import annotations

import json
import re
import sqlite3
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO_ROOT / "data" / "store" / "resumes.sqlite3"
DEFAULT_CHROMA = REPO_ROOT / "data" / "store" / "chroma"
COLLECTION_NAME = "resume_chunks"

load_dotenv(REPO_ROOT / "api" / ".env")


SKILL_ALIASES: dict[str, list[str]] = {
    "Java": ["java", "spring", "springboot", "spring boot", "后端"],
    "React": ["react", "前端", "typescript", "javascript"],
    "Figma": ["figma"],
    "UI设计": ["ui", "ui设计", "视觉设计", "页面视觉", "界面设计"],
    "电商页面": ["电商", "商品详情", "活动页", "落地页", "页面落地"],
    "Spark": ["spark"],
    "Flink": ["flink"],
    "SQL": ["sql", "mysql", "oracle", "数据库"],
    "Python": ["python"],
    "Android": ["android"],
    "支付": ["支付", "交易", "订单"],
    "实时数仓": ["实时数仓", "实时", "数仓", "数据仓库", "流式"],
    "ToB": ["tob", "to b", "b端", "后台", "管理系统", "企业级"],
}

EDU_RANK = {"": 0, "大专": 1, "本科": 2, "硕士": 3, "博士": 4}


@dataclass(frozen=True)
class AgentResult:
    reply: str
    requirement: dict[str, Any]
    recommendations: list[dict[str, Any]]
    debug: dict[str, Any]


@dataclass(frozen=True)
class RagConfig:
    vector_top_k: int = 30
    fts_top_k: int = 30
    reranker_top_k: int = 20
    candidate_top_k: int = 3
    min_score: float = 45.0
    max_evidence_per_candidate: int = 3

    @classmethod
    def from_env(cls) -> "RagConfig":
        def integer(name: str, default: int) -> int:
            try:
                return max(1, int(os.getenv(name, str(default))))
            except ValueError:
                return default

        try:
            minimum = float(os.getenv("RAG_MIN_SCORE", "45"))
        except ValueError:
            minimum = 45.0
        return cls(
            vector_top_k=integer("RAG_VECTOR_TOP_K", 30),
            fts_top_k=integer("RAG_FTS_TOP_K", 30),
            reranker_top_k=integer("RAG_RERANK_TOP_K", 20),
            candidate_top_k=integer("RAG_CANDIDATE_TOP_K", 3),
            min_score=minimum,
        )


def embedding_config() -> tuple[str, str, str] | None:
    api_key = os.getenv("SILICONFLOW_API_KEY", "").strip()
    if not api_key:
        return None
    return (
        api_key,
        os.getenv("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/"),
        os.getenv("SILICONFLOW_EMBEDDING_MODEL", "BAAI/bge-m3").strip(),
    )


def reranker_config() -> tuple[str, str, str] | None:
    api_key = os.getenv("SILICONFLOW_API_KEY", "").strip()
    if not api_key:
        return None
    return (
        api_key,
        os.getenv("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/"),
        os.getenv("SILICONFLOW_RERANK_MODEL", "BAAI/bge-reranker-v2-m3").strip(),
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Use SiliconFlow's OpenAI-compatible embedding endpoint for dense retrieval."""
    config = embedding_config()
    if not config:
        raise RuntimeError("embedding_api_not_configured")
    import httpx

    api_key, base_url, model = config
    response = httpx.post(
        f"{base_url}/embeddings",
        json={"model": model, "input": texts},
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        timeout=float(os.getenv("SILICONFLOW_EMBEDDING_TIMEOUT", "30")),
    )
    response.raise_for_status()
    data = response.json().get("data", [])
    vectors = [item.get("embedding") for item in sorted(data, key=lambda item: item.get("index", 0))]
    if len(vectors) != len(texts) or any(not isinstance(vector, list) for vector in vectors):
        raise RuntimeError("embedding_api_invalid_response")
    return vectors


def connect_db(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def rerank_documents(query: str, documents: list[str], top_n: int) -> dict[str, Any]:
    configured = reranker_config()
    if not configured:
        return {"status": "unconfigured", "results": []}
    if not documents:
        return {"status": "empty_documents", "results": []}

    import httpx

    api_key, base_url, model = configured
    payload = {
        "model": model,
        "query": query,
        "documents": documents,
        "top_n": min(top_n, len(documents)),
        "return_documents": False,
    }

    try:
        response = httpx.post(
            f"{base_url}/rerank",
            json=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            timeout=float(os.getenv("SILICONFLOW_RERANK_TIMEOUT", "30")),
        )
        response.raise_for_status()
    except Exception as error:
        return {"status": f"request_failed:{error}", "results": []}

    data = response.json()
    raw_results = data if isinstance(data, list) else data.get("results") or data.get("data") or []
    results: list[dict[str, Any]] = []
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        index = item.get("index")
        if index is None:
            continue
        try:
            results.append(
                {
                    "index": int(index),
                    "score": float(item.get("relevance_score", item.get("score", 0.0))),
                }
            )
        except Exception:
            continue
    if not results:
        return {"status": "invalid_response", "results": []}
    return {"status": "ok", "results": results}


def normalize_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    return [m for m in messages if m.get("role") in {"user", "assistant"} and m.get("content")]


def latest_user_text(messages: list[dict[str, str]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return message.get("content", "")
    return ""


def previous_user_text(messages: list[dict[str, str]]) -> str:
    seen_latest = False
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        if not seen_latest:
            seen_latest = True
            continue
        return message.get("content", "")
    return ""


def infer_skills(text: str) -> list[str]:
    lowered = text.lower()
    skills: list[str] = []
    for canonical, aliases in SKILL_ALIASES.items():
        if any(alias.lower() in lowered for alias in aliases):
            skills.append(canonical)
    return skills


def infer_requirement(messages: list[dict[str, str]]) -> dict[str, Any]:
    current = latest_user_text(messages)
    base = current
    if is_follow_up(current):
        base = previous_user_text(messages) + "\n" + current

    years_range_match = re.search(r"(\d+)\s*[-~到至]\s*(\d+)\s*年", base)
    years_match = re.search(r"(\d+)\s*年\s*(?:以上|经验|左右)?", base)
    salary_match = re.search(r"(\d+)\s*[kK万]", base)
    location = ""
    for city in ["深圳", "北京", "上海", "广州", "杭州", "成都", "武汉", "南京"]:
        if city in base:
            location = city
            break
    education = ""
    for edu in ["博士", "硕士", "本科", "大专"]:
        if edu in base:
            education = edu
            break

    role = ""
    for keyword in ["Java 后端", "后端", "前端", "UI 设计师", "UI设计师", "设计师", "数据工程师", "数据", "Android"]:
        if keyword in base:
            role = keyword
            break

    skills = infer_skills(base)
    must_have = []
    for phrase in ["支付", "订单", "React", "Figma", "页面视觉设计", "电商页面", "Spark", "Flink", "实时数仓", "ToB", "高并发"]:
        if phrase.lower() in base.lower():
            must_have.append(phrase)
    nice_to_have = []
    for phrase in ["沟通", "出差", "居家", "远程", "可居家", "硕士优先", "团队协作", "平台", "中台"]:
        if phrase in base:
            nice_to_have.append(phrase)
    for phrase in ["985", "211"]:
        if phrase in base:
            nice_to_have.append(phrase)

    return {
        "raw": current,
        "query_text": base.strip(),
        "role": role,
        "skills": skills,
        "years_min": int(years_range_match.group(1)) if years_range_match else int(years_match.group(1)) if years_match else 5 if "资深" in base else None,
        "years_max": int(years_range_match.group(2)) if years_range_match else None,
        "location": location,
        "education": education,
        "salary": salary_match.group(0) if salary_match else "",
        "must_have": list(dict.fromkeys(must_have)),
        "nice_to_have": list(dict.fromkeys(nice_to_have)),
    }


def is_follow_up(text: str) -> bool:
    markers = ["还有", "这几", "这 3", "这三", "谁更", "如果", "放宽", "只看", "排序", "类似"]
    return any(marker in text for marker in markers) and len(text) < 80


def missing_core_fields(requirement: dict[str, Any]) -> list[str]:
    missing = []
    if not requirement.get("role") and not requirement.get("skills"):
        missing.append("岗位方向或核心技能")
    return missing


def format_clarify_reply(missing: list[str], requirement: dict[str, Any]) -> str:
    known = []
    if requirement.get("education"):
        known.append(f"学历：{requirement['education']}")
    if requirement.get("location"):
        known.append(f"地点：{requirement['location']}")
    if requirement.get("years_min"):
        known.append(f"年限：{requirement['years_min']} 年以上")
    if requirement.get("skills"):
        known.append("技能：" + "、".join(requirement["skills"]))

    lines = [
        "我还缺少关键招聘方向，暂时不能稳定推荐。",
        "",
        "请按下面格式补充一句话：",
        "找一个【岗位/方向】，要求【核心技能/项目经验】，最好【学历/学校/地点/年限等条件】，推荐 3 位候选人。",
        "",
        "可以直接这样输入：",
        "- 找一个 Java 后端工程师，要求 5 年以上，做过支付或订单系统，985/211 硕士优先，base 深圳。",
        "- 找一个数据工程师，要求 Spark 或 Flink，有实时数仓经验，985/211 硕士优先。",
        "- 找一个资深前端工程师，熟悉 React，有大型 ToB 项目经验，211 硕士优先。",
    ]
    if known:
        lines.extend(["", "我已识别到：" + "；".join(known)])
    if missing:
        lines.append("还需要补充：" + "、".join(missing) + "。")
    return "\n".join(lines)


def load_profile(row: sqlite3.Row) -> dict[str, Any]:
    raw = row["profile_json"] if "profile_json" in row.keys() else None
    if not raw:
        return {}
    try:
        return json.loads(str(raw))
    except json.JSONDecodeError:
        return {}


def load_resume_context(conn: sqlite3.Connection, resume_ids: list[int]) -> list[dict[str, Any]]:
    if not resume_ids:
        return []
    placeholders = ",".join(["?"] * len(resume_ids))
    rows = conn.execute(
        f"""
        SELECT r.id, r.file_name, r.file_path, r.text, p.profile_json
        FROM resumes r
        LEFT JOIN resume_profiles p ON p.resume_id = r.id
        WHERE r.id IN ({placeholders})
        """,
        resume_ids,
    ).fetchall()
    by_id = {int(row["id"]): row for row in rows}
    result = []
    for rid in resume_ids:
        row = by_id.get(rid)
        if row is None:
            continue
        profile = load_profile(row)
        result.append(
            {
                "resume_id": rid,
                "file_name": str(row["file_name"]),
                "file_path": str(row["file_path"]),
                "text": str(row["text"]),
                "profile": profile,
            }
        )
    return result


def build_rerank_document(context: dict[str, Any]) -> str:
    profile = context.get("profile") or {}
    header = [
        f"name={display_name(context)}",
        f"education={candidate_education(context) or '未知'}",
    ]
    years = candidate_years(context)
    if years is not None:
        header.append(f"years={years:g}")
    skills = profile.get("skills") or []
    if skills:
        header.append("skills=" + "、".join(str(item) for item in skills[:8]))
    evidence = context.get("evidence") or []
    evidence_text = "\n\n".join(str(item.get("content", ""))[:500] for item in evidence[:3] if item.get("content"))
    if not evidence_text:
        evidence_text = str(context.get("text", ""))[:1200]
    return "\n".join(header) + "\n\n" + evidence_text


def search_by_chroma(requirement: dict[str, Any], top_k: int = 30) -> dict[str, Any]:
    hits: list[dict[str, Any]] = []
    status = "ok"
    try:
        import chromadb
    except Exception:
        return {"hits": hits, "status": "dependency_unavailable"}
    if not DEFAULT_CHROMA.exists():
        return {"hits": hits, "status": "index_unavailable"}
    try:
        collection = chromadb.PersistentClient(path=str(DEFAULT_CHROMA)).get_collection(COLLECTION_NAME)
        configured = embedding_config()
        metadata = collection.metadata or {}
        if metadata.get("embedding_provider") != "siliconflow":
            return {"hits": hits, "status": "index_incompatible"}
        if configured and metadata.get("embedding_model") != configured[2]:
            return {"hits": hits, "status": "index_model_mismatch"}
        query_vector = embed_texts([requirement.get("query_text") or requirement.get("raw") or ""])[0]
        result = collection.query(
            query_embeddings=[query_vector],
            n_results=top_k,
            include=["metadatas", "documents", "distances"],
        )
    except Exception as error:
        return {"hits": hits, "status": str(error) or "query_failed"}
    metadatas = result.get("metadatas", [[]])[0] or []
    documents = result.get("documents", [[]])[0] or []
    distances = result.get("distances", [[]])[0] or []
    for rank, metadata in enumerate(metadatas, start=1):
        rid = int(metadata.get("resume_id", 0))
        if not rid:
            continue
        distance = float(distances[rank - 1]) if rank - 1 < len(distances) else 1.0
        hits.append({
            "resume_id": rid,
            "chunk_id": int(metadata.get("chunk_id", 0)),
            "content": documents[rank - 1] if rank - 1 < len(documents) else "",
            "rank": rank,
            "score": max(0.0, 1.0 - distance),
            "source": "chroma",
        })
    return {"hits": hits, "status": status}


def search_by_fts(conn: sqlite3.Connection, requirement: dict[str, Any], top_k: int = 30) -> dict[str, Any]:
    terms = requirement.get("skills") or requirement.get("must_have") or [requirement.get("role") or ""]
    query = " OR ".join(str(term) for term in terms if term)
    if not query:
        query = requirement.get("query_text") or requirement.get("raw") or ""
    try:
        rows = conn.execute(
            """
            SELECT chunk_id, resume_id, content, bm25(resume_chunks_fts) AS score
            FROM resume_chunks_fts
            WHERE resume_chunks_fts MATCH ?
            ORDER BY score
            LIMIT 200
            """,
            (query,),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"hits": [], "status": "query_failed"}
    hits = []
    for rank, row in enumerate(rows[:top_k], start=1):
        hits.append({
            "resume_id": int(row["resume_id"]),
            "chunk_id": int(row["chunk_id"]),
            "content": str(row["content"]),
            "rank": rank,
            "score": 1.0 / rank,
            "bm25": float(row["score"]),
            "source": "fts",
        })
    return {"hits": hits, "status": "ok"}


def search_candidates(
    conn: sqlite3.Connection, requirement: dict[str, Any], config: RagConfig | None = None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    config = config or RagConfig.from_env()
    vector = search_by_chroma(requirement, top_k=config.vector_top_k)
    fts = search_by_fts(conn, requirement, top_k=config.fts_top_k)
    merged: dict[int, dict[str, Any]] = {}
    for channel in (vector, fts):
        for hit in channel["hits"]:
            key = (int(hit["resume_id"]), int(hit.get("chunk_id", 0)))
            item = merged.setdefault(key, {**hit, "rrf": 0.0, "sources": []})
            item["rrf"] += 1.0 / (60 + int(hit["rank"]))
            item["sources"] = sorted(set(item["sources"] + [hit["source"]]))
            if hit.get("content") and len(hit["content"]) > len(item.get("content", "")):
                item["content"] = hit["content"]
    by_resume: dict[int, list[dict[str, Any]]] = {}
    for hit in merged.values():
        by_resume.setdefault(int(hit["resume_id"]), []).append(hit)
    ranked_ids = sorted(by_resume, key=lambda rid: max(h["rrf"] for h in by_resume[rid]), reverse=True)
    contexts = load_resume_context(conn, ranked_ids[: config.vector_top_k + config.fts_top_k])
    for retrieval_rank, context in enumerate(contexts, start=1):
        evidence = sorted(by_resume.get(context["resume_id"], []), key=lambda h: h["rrf"], reverse=True)
        context["evidence"] = evidence[: config.max_evidence_per_candidate]
        context["retrieval_source"] = "+".join(sorted({s for h in evidence for s in h["sources"]}))
        context["rrf_score"] = round(max((h["rrf"] for h in evidence), default=0.0), 6)
        context["retrieval_score"] = round(context["rrf_score"] * 100, 2)
        context["retrieval_rank"] = retrieval_rank
        context["reranker_rank"] = None
        context["reranker_score"] = None

    rerank_status = "skipped"
    rerank_documents_input = [build_rerank_document(item) for item in contexts[: config.reranker_top_k]]
    rerank_result = rerank_documents(
        query=requirement.get("query_text") or requirement.get("raw", ""),
        documents=rerank_documents_input,
        top_n=config.reranker_top_k,
    )
    rerank_status = rerank_result["status"]
    if rerank_status == "ok":
        ranked_contexts = contexts[: config.reranker_top_k]
        reranked_items: list[dict[str, Any]] = []
        for item in rerank_result["results"]:
            idx = int(item["index"])
            if 0 <= idx < len(ranked_contexts):
                context = ranked_contexts[idx]
                context["reranker_score"] = float(item["score"])
                reranked_items.append(context)
        reranked_items.sort(key=lambda item: float(item.get("reranker_score") or 0.0), reverse=True)
        for rank, context in enumerate(reranked_items, start=1):
            context["reranker_rank"] = rank
            context["retrieval_score"] = round(max(0.0, min(100.0, float(context["reranker_score"]) * 100)), 2)
        untouched = [item for item in contexts if item not in reranked_items]
        contexts = reranked_items + untouched

    diagnostics = {
        "query": requirement.get("query_text") or requirement.get("raw", ""),
        "channels": {"chroma": vector["status"], "fts": fts["status"]},
        "channel_hits": {"chroma": len(vector["hits"]), "fts": len(fts["hits"])},
        "merged_chunks": len(merged),
        "candidate_count": len(contexts),
        "evidence_degraded": any(not item.get("evidence") for item in contexts),
        "embedding": {
            "provider": "siliconflow" if embedding_config() else "unconfigured",
            "model": embedding_config()[2] if embedding_config() else "",
        },
        "reranker": {
            "status": rerank_status,
            "provider": "siliconflow" if reranker_config() else "unconfigured",
            "model": reranker_config()[2] if reranker_config() else "",
            "input_candidates": min(len(rerank_documents_input), len(contexts)),
        },
    }
    return contexts, diagnostics


def text_has_any(text: str, needles: list[str]) -> bool:
    lowered = text.lower()
    return any(needle.lower() in lowered for needle in needles if needle)


def candidate_education(context: dict[str, Any]) -> str:
    profile = context["profile"]
    edu = str(profile.get("education_level") or "")
    text = context["text"]
    for level in ["博士", "硕士", "本科", "大专"]:
        if level in edu or level in text:
            return level
    return edu


def candidate_years(context: dict[str, Any]) -> float | None:
    value = context["profile"].get("years_total")
    try:
        parsed = float(value) if value is not None else None
        if parsed is not None and 0 <= parsed <= 45:
            return parsed
    except Exception:
        pass
    matches = [
        float(item)
        for item in re.findall(r"(\d+(?:\.\d+)?)\s*年(?:以上|经验|工作|开发|左右)?", context["text"])
        if 0 <= float(item) <= 45
    ]
    return max(matches) if matches else None


def display_name(context: dict[str, Any]) -> str:
    profile_name = str(context["profile"].get("name") or "").strip()
    if profile_name and not profile_name.isdigit():
        return profile_name
    stem = context["file_name"].rsplit(".", 1)[0]
    stem = re.sub(r"^\d+[-_ ]*", "", stem)
    stem = re.sub(r"^51job_", "", stem)
    return stem or context["file_name"]


def score_candidate(context: dict[str, Any], requirement: dict[str, Any], relaxed: bool = False) -> dict[str, Any]:
    text = context["text"]
    profile = context["profile"]
    business_score = 35.0
    reasons: list[str] = []
    concerns: list[str] = []
    hard_filter_reasons: list[str] = []

    skills = requirement.get("skills") or []
    hit_skills = []
    for skill in skills:
        aliases = SKILL_ALIASES.get(skill, [skill])
        if text_has_any(text, aliases) or skill in profile.get("skills", []):
            hit_skills.append(skill)
    if hit_skills:
        business_score += min(30, len(hit_skills) * 10)
        reasons.append("技能命中：" + "、".join(hit_skills))
    elif skills:
        concerns.append("核心技能在简历中不够明确：" + "、".join(skills))

    must_have = requirement.get("must_have") or []
    hit_must = [item for item in must_have if text_has_any(text, SKILL_ALIASES.get(item, [item]))]
    if hit_must:
        business_score += min(20, len(hit_must) * 8)
        reasons.append("关键经历匹配：" + "、".join(hit_must))
    elif must_have:
        concerns.append("必须项证据不足：" + "、".join(must_have[:3]))

    years_min = requirement.get("years_min")
    years = candidate_years(context)
    if years_min and years is not None:
        if years >= float(years_min):
            business_score += 10
            reasons.append(f"年限约 {years:g} 年，满足 {years_min} 年以上要求")
        elif not relaxed:
            business_score -= 12
            concerns.append(f"年限约 {years:g} 年，低于 {years_min} 年要求")
    elif years_min:
        concerns.append("简历年限信息不清晰")

    required_edu = requirement.get("education") or ""
    edu = candidate_education(context)
    if required_edu and EDU_RANK.get(edu, 0) >= EDU_RANK.get(required_edu, 0):
        business_score += 8
        reasons.append(f"学历为{edu}，满足{required_edu}要求")
    elif required_edu and not relaxed:
        concerns.append(f"学历要求为{required_edu}，候选人学历识别为{edu or '未知'}")

    location = requirement.get("location") or ""
    if location and location in text:
        business_score += 6
        reasons.append(f"简历中出现{location}相关信息")
    elif location and not relaxed:
        concerns.append(f"地点未明确匹配{location}")

    if not reasons:
        reasons.append("检索结果与岗位描述存在一定语义相关性")
    while len(reasons) < 2:
        reasons.append("简历包含可进一步面试核实的相关项目或教育背景")
    if not concerns:
        concerns.append("薪资、到岗时间或近期意向未在离线画像中确认")

    completeness_bonus = 0.0
    if years is not None:
        completeness_bonus += 2
    if edu:
        completeness_bonus += 2
    if profile.get("skills"):
        completeness_bonus += 2
    match_score = max(0, min(100, round(business_score + completeness_bonus)))
    retrieval_score = float(context.get("retrieval_score", 0.0))
    return {
        "resume_id": context["resume_id"],
        "file_name": context["file_name"],
        "file_path": context["file_path"],
        "score": match_score,
        "match_score": match_score,
        "business_score": match_score,
        "reasons": reasons[:3],
        "concerns": concerns[:2],
        "profile": {
            "name": display_name(context),
            "education_level": edu,
            "years_total": years,
            "skills": profile.get("skills", [])[:8],
        },
        "evidence": [
            {
                "chunk_id": hit.get("chunk_id"),
                "content": str(hit.get("content", ""))[:800],
                "sources": hit.get("sources", [hit.get("source")]),
                "retrieval_score": round(float(hit.get("rrf", hit.get("score", 0.0))), 6),
            }
            for hit in context.get("evidence", [])
        ],
        "retrieval_source": context.get("retrieval_source", ""),
        "retrieval_score": round(retrieval_score, 2),
        "retrieval_rank": context.get("retrieval_rank"),
        "reranker_rank": context.get("reranker_rank"),
        "reranker_score": context.get("reranker_score"),
        "match_dimensions": {
            "skill_hits": hit_skills,
            "must_have_hits": hit_must,
            "education": edu,
            "years_total": years,
        },
        "filter_metadata": {"hard_filter_reasons": hard_filter_reasons},
    }


def relax_requirement(requirement: dict[str, Any]) -> dict[str, Any]:
    relaxed = dict(requirement)
    relaxed["location"] = ""
    relaxed["education"] = ""
    if relaxed.get("years_min"):
        relaxed["years_min"] = max(0, int(relaxed["years_min"]) - 2)
    relaxed["relaxed"] = True
    return relaxed


def build_retrieval_notices(retrieval_debug: dict[str, Any], relaxed: bool) -> list[str]:
    notices: list[str] = []
    channels = retrieval_debug.get("channels", {})
    chroma_status = str(channels.get("chroma", ""))
    fts_status = str(channels.get("fts", ""))
    reranker = retrieval_debug.get("reranker", {})
    reranker_status = str(reranker.get("status", ""))

    if relaxed:
        notices.append("按原条件候选不足，我已放宽地点、学历和部分年限要求后重新检索。")
    if chroma_status and chroma_status != "ok":
        if fts_status == "ok":
            notices.append(f"当前语义向量通道不可用（{chroma_status}），已回退到 FTS 关键词召回。")
        else:
            notices.append(f"当前语义向量通道不可用（{chroma_status}）。")
    if fts_status and fts_status != "ok":
        notices.append(f"当前 FTS 关键词召回异常（{fts_status}）。")
    if reranker_status and reranker_status != "ok":
        notices.append(f"当前未执行云端精排（{reranker_status}），候选顺序按召回融合结果展示。")
    return notices


def format_recommendations(
    requirement: dict[str, Any],
    recommendations: list[dict[str, Any]],
    relaxed: bool,
    retrieval_debug: dict[str, Any],
) -> str:
    notices = build_retrieval_notices(retrieval_debug, relaxed=relaxed)
    if not recommendations:
        lines = notices + ["没有找到足够匹配的候选人。建议放宽核心技能、年限、学历或地点条件后再试。"]
        return "\n".join(lines)
    lines = notices.copy()
    lines.append("Top3 推荐如下：")
    for index, item in enumerate(recommendations[:3], start=1):
        profile = item["profile"]
        lines.append(
            f"\n{index}. {profile.get('name')}（匹配度 {item['score']}%，resume_id={item['resume_id']}）"
        )
        lines.append(f"   文件：{item['file_name']}")
        lines.append("   理由：")
        for reason in item["reasons"][:2]:
            lines.append(f"   - {reason}")
        lines.append("   顾虑：")
        for concern in item["concerns"][:1]:
            lines.append(f"   - {concern}")
    lines.append("\n可以继续追问：谁更适合高并发、是否放宽地点、或只看某个技能。")
    return "\n".join(lines)


def answer_follow_up(text: str, last_recommendations: list[dict[str, Any]]) -> str | None:
    if not last_recommendations or not is_follow_up(text):
        return None
    if "还有" in text or "类似" in text:
        return "可以继续扩大候选池。当前 Top3 之外建议放宽地点或学历条件后重新检索，我也可以按你指定的技能重新排序。"
    if "谁" in text or "哪个" in text:
        best = max(last_recommendations, key=lambda item: item.get("score", 0))
        return (
            f"当前更建议优先看 {best['profile'].get('name')}（resume_id={best['resume_id']}）。"
            f"主要依据是：{best['reasons'][0]}；需要注意：{best['concerns'][0]}"
        )
    return None


def extract_previous_resume_ids(messages: list[dict[str, str]]) -> list[int]:
    for message in reversed(messages):
        if message.get("role") != "assistant":
            continue
        content = message.get("content", "")
        ids = [int(item) for item in re.findall(r"resume_id=(\d+)", content)]
        if ids:
            return list(dict.fromkeys(ids))[:5]
    return []


def is_current_group_follow_up(text: str) -> bool:
    return any(marker in text for marker in ["这 3", "这3", "这三", "这几", "这几位", "这几个人", "他们"])


def format_group_follow_up(recommendations: list[dict[str, Any]], question: str) -> str:
    if not recommendations:
        return "上一轮推荐结果没有可用候选人信息，请重新输入岗位需求。"
    best = recommendations[0]
    lines = [
        f"在上一轮这几位候选人里，最适合的是 {best['profile'].get('name')}（匹配度 {best['score']}%，resume_id={best['resume_id']}）。",
        "",
        "判断依据：",
    ]
    for reason in best["reasons"][:3]:
        lines.append(f"- {reason}")
    lines.append("")
    lines.append("需要注意：")
    for concern in best["concerns"][:2]:
        lines.append(f"- {concern}")
    if len(recommendations) > 1:
        lines.append("")
        lines.append("其余候选人的相对排序：")
        for item in recommendations[1:3]:
            lines.append(
                f"- {item['profile'].get('name')}（{item['score']}%）：{item['reasons'][0]}；顾虑：{item['concerns'][0]}"
            )
    return "\n".join(lines)


def format_non_group_follow_up(
    question: str,
    requirement: dict[str, Any],
    recommendations: list[dict[str, Any]],
) -> str | None:
    if not recommendations:
        return None
    if "还有" in question or "类似" in question:
        return "可以继续扩大候选池。建议放宽地点、学历或年限后重新检索，我也可以按你指定的技能重新排序。"
    if "放宽" in question:
        return "可以，我已经支持放宽地点、学历和年限来补足候选人。你可以直接输入：放宽到全国、取消硕士要求、年限改为 3 年以上。"
    if "只看" in question:
        return "可以，你直接补一句限制条件即可，例如：只看 React、只看深圳、只看做过支付系统的人。"
    return None


def run_agent(
    messages: list[dict[str, str]],
    requirement_override: dict[str, Any] | None = None,
) -> AgentResult:
    messages = normalize_messages(messages)
    requirement = requirement_override or infer_requirement(messages)
    current_text = latest_user_text(messages)

    previous_ids = extract_previous_resume_ids(messages)
    if is_current_group_follow_up(current_text) and previous_ids:
        conn = connect_db()
        contexts = load_resume_context(conn, previous_ids)
        scored = [score_candidate(context, requirement) for context in contexts]
        scored.sort(key=lambda item: item["score"], reverse=True)
        reply = format_group_follow_up(scored[:3], current_text)
        return AgentResult(
            reply=reply,
            requirement=requirement,
            recommendations=scored[:3],
            debug={"branch": "group_follow_up", "candidate_count": len(scored)},
        )
    if previous_ids and is_follow_up(current_text):
        conn = connect_db()
        contexts = load_resume_context(conn, previous_ids)
        scored = [score_candidate(context, requirement) for context in contexts]
        scored.sort(key=lambda item: item["score"], reverse=True)
        follow_up_reply = format_non_group_follow_up(current_text, requirement, scored[:3])
        if follow_up_reply:
            return AgentResult(
                reply=follow_up_reply,
                requirement=requirement,
                recommendations=scored[:3],
                debug={"branch": "follow_up_hint", "candidate_count": len(scored)},
            )

    missing = missing_core_fields(requirement)
    if missing:
        reply = format_clarify_reply(missing, requirement)
        return AgentResult(reply=reply, requirement=requirement, recommendations=[], debug={"branch": "ask_clarify"})

    conn = connect_db()
    config = RagConfig.from_env()
    contexts, retrieval_debug = search_candidates(conn, requirement, config=config)
    scored = [score_candidate(context, requirement) for context in contexts]
    scored.sort(key=lambda item: item["score"], reverse=True)
    top = [item for item in scored if item["score"] >= config.min_score][: config.candidate_top_k]
    relaxed = False
    if len(top) < 3:
        relaxed_requirement = relax_requirement(requirement)
        contexts, relaxed_retrieval_debug = search_candidates(conn, relaxed_requirement, config=config)
        scored = [score_candidate(context, relaxed_requirement, relaxed=True) for context in contexts]
        scored.sort(key=lambda item: item["score"], reverse=True)
        top = scored[: config.candidate_top_k]
        relaxed = True

    effective_retrieval_debug = relaxed_retrieval_debug if relaxed else retrieval_debug
    reply = format_recommendations(
        requirement,
        top,
        relaxed=relaxed,
        retrieval_debug=effective_retrieval_debug,
    )
    return AgentResult(
        reply=reply,
        requirement=requirement,
        recommendations=top,
        debug={
            "branch": "recommend",
            "relaxed": relaxed,
            "candidate_count": len(scored),
            "retrieval": effective_retrieval_debug,
            "retrieval_status": "ok" if top else "no_evidence",
            "effective_requirement": relaxed_requirement if relaxed else requirement,
        },
    )
