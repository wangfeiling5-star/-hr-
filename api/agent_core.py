from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO_ROOT / "data" / "store" / "resumes.sqlite3"
DEFAULT_CHROMA = REPO_ROOT / "data" / "store" / "chroma"
COLLECTION_NAME = "resume_chunks"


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


def hash_embedding(text: str, dimensions: int = 384) -> list[float]:
    vector = [0.0] * dimensions
    tokens = [token for token in text.lower().replace("\n", " ").split(" ") if token]
    if not tokens:
        tokens = [text[:128] or "empty"]
    for token in tokens:
        digest = hashlib.blake2b(token.encode("utf-8", errors="ignore"), digest_size=16).digest()
        bucket = int.from_bytes(digest[:4], "big") % dimensions
        vector[bucket] += -1.0 if digest[4] % 2 else 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def connect_db(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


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


def search_by_chroma(requirement: dict[str, Any], top_k: int = 30) -> list[int]:
    try:
        import chromadb
    except Exception:
        return []
    if not DEFAULT_CHROMA.exists():
        return []
    try:
        collection = chromadb.PersistentClient(path=str(DEFAULT_CHROMA)).get_collection(COLLECTION_NAME)
        result = collection.query(
            query_embeddings=[hash_embedding(requirement.get("query_text") or requirement.get("raw") or "")],
            n_results=top_k,
            include=["metadatas"],
        )
    except Exception:
        return []
    seen: set[int] = set()
    ids: list[int] = []
    for metadata in result.get("metadatas", [[]])[0]:
        rid = int(metadata.get("resume_id", 0))
        if rid and rid not in seen:
            seen.add(rid)
            ids.append(rid)
    return ids


def search_by_fts(conn: sqlite3.Connection, requirement: dict[str, Any], top_k: int = 30) -> list[int]:
    terms = requirement.get("skills") or requirement.get("must_have") or [requirement.get("role") or ""]
    query = " OR ".join(str(term) for term in terms if term)
    if not query:
        query = requirement.get("query_text") or requirement.get("raw") or ""
    try:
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
    except sqlite3.OperationalError:
        rows = conn.execute("SELECT id AS resume_id FROM resumes ORDER BY id LIMIT ?", (top_k,)).fetchall()
    seen: set[int] = set()
    ids: list[int] = []
    for row in rows:
        rid = int(row["resume_id"])
        if rid not in seen:
            seen.add(rid)
            ids.append(rid)
        if len(ids) >= top_k:
            break
    return ids


def search_candidates(conn: sqlite3.Connection, requirement: dict[str, Any], top_k: int = 30) -> list[dict[str, Any]]:
    ids = search_by_chroma(requirement, top_k=top_k)
    source = "chroma"
    if not ids:
        ids = search_by_fts(conn, requirement, top_k=top_k)
        source = "fts"
    contexts = load_resume_context(conn, ids)
    for context in contexts:
        context["retrieval_source"] = source
    return contexts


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
    score = 35.0
    reasons: list[str] = []
    concerns: list[str] = []

    skills = requirement.get("skills") or []
    hit_skills = []
    for skill in skills:
        aliases = SKILL_ALIASES.get(skill, [skill])
        if text_has_any(text, aliases) or skill in profile.get("skills", []):
            hit_skills.append(skill)
    if hit_skills:
        score += min(30, len(hit_skills) * 10)
        reasons.append("技能命中：" + "、".join(hit_skills))
    elif skills:
        concerns.append("核心技能在简历中不够明确：" + "、".join(skills))

    must_have = requirement.get("must_have") or []
    hit_must = [item for item in must_have if text_has_any(text, SKILL_ALIASES.get(item, [item]))]
    if hit_must:
        score += min(20, len(hit_must) * 8)
        reasons.append("关键经历匹配：" + "、".join(hit_must))
    elif must_have:
        concerns.append("必须项证据不足：" + "、".join(must_have[:3]))

    years_min = requirement.get("years_min")
    years = candidate_years(context)
    if years_min and years is not None:
        if years >= float(years_min):
            score += 10
            reasons.append(f"年限约 {years:g} 年，满足 {years_min} 年以上要求")
        elif not relaxed:
            score -= 12
            concerns.append(f"年限约 {years:g} 年，低于 {years_min} 年要求")
    elif years_min:
        concerns.append("简历年限信息不清晰")

    required_edu = requirement.get("education") or ""
    edu = candidate_education(context)
    if required_edu and EDU_RANK.get(edu, 0) >= EDU_RANK.get(required_edu, 0):
        score += 8
        reasons.append(f"学历为{edu}，满足{required_edu}要求")
    elif required_edu and not relaxed:
        concerns.append(f"学历要求为{required_edu}，候选人学历识别为{edu or '未知'}")

    location = requirement.get("location") or ""
    if location and location in text:
        score += 6
        reasons.append(f"简历中出现{location}相关信息")
    elif location and not relaxed:
        concerns.append(f"地点未明确匹配{location}")

    if not reasons:
        reasons.append("检索结果与岗位描述存在一定语义相关性")
    while len(reasons) < 2:
        reasons.append("简历包含可进一步面试核实的相关项目或教育背景")
    if not concerns:
        concerns.append("薪资、到岗时间或近期意向未在离线画像中确认")

    score = max(0, min(100, round(score)))
    return {
        "resume_id": context["resume_id"],
        "file_name": context["file_name"],
        "file_path": context["file_path"],
        "score": score,
        "reasons": reasons[:3],
        "concerns": concerns[:2],
        "profile": {
            "name": display_name(context),
            "education_level": edu,
            "years_total": years,
            "skills": profile.get("skills", [])[:8],
        },
    }


def relax_requirement(requirement: dict[str, Any]) -> dict[str, Any]:
    relaxed = dict(requirement)
    relaxed["location"] = ""
    relaxed["education"] = ""
    if relaxed.get("years_min"):
        relaxed["years_min"] = max(0, int(relaxed["years_min"]) - 2)
    relaxed["relaxed"] = True
    return relaxed


def format_recommendations(requirement: dict[str, Any], recommendations: list[dict[str, Any]], relaxed: bool) -> str:
    if not recommendations:
        return "没有找到足够匹配的候选人。建议放宽核心技能、年限或地点条件后再试。"
    lines = []
    if relaxed:
        lines.append("按原条件候选不足，我已放宽地点/学历/年限后重新检索。")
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

    missing = missing_core_fields(requirement)
    if missing:
        reply = format_clarify_reply(missing, requirement)
        return AgentResult(reply=reply, requirement=requirement, recommendations=[], debug={"branch": "ask_clarify"})

    conn = connect_db()
    contexts = search_candidates(conn, requirement, top_k=30)
    scored = [score_candidate(context, requirement) for context in contexts]
    scored.sort(key=lambda item: item["score"], reverse=True)
    top = [item for item in scored if item["score"] >= 45][:3]
    relaxed = False
    if len(top) < 3:
        relaxed_requirement = relax_requirement(requirement)
        contexts = search_candidates(conn, relaxed_requirement, top_k=40)
        scored = [score_candidate(context, relaxed_requirement, relaxed=True) for context in contexts]
        scored.sort(key=lambda item: item["score"], reverse=True)
        top = scored[:3]
        relaxed = True

    reply = format_recommendations(requirement, top, relaxed=relaxed)
    return AgentResult(
        reply=reply,
        requirement=requirement,
        recommendations=top,
        debug={
            "branch": "recommend",
            "relaxed": relaxed,
            "candidate_count": len(scored),
            "effective_requirement": relaxed_requirement if relaxed else requirement,
        },
    )
