import os
import json
import re

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from api.agent_core import REPO_ROOT, infer_requirement, latest_user_text, normalize_messages, run_agent

load_dotenv(REPO_ROOT / "api" / ".env")

KIMI_BASE_URL = "https://api.moonshot.cn/v1/chat/completions"


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


class ChatResponse(BaseModel):
    reply: str


class AgentChatResponse(BaseModel):
    reply: str
    requirement: dict
    recommendations: list[dict]
    debug: dict


class RequirementParseError(RuntimeError):
    pass


def has_kimi_config() -> bool:
    if os.getenv("AGENT_LLM_SYNTHESIS", "1") == "0":
        return False
    api_key = os.getenv("KIMI_API_KEY")
    return bool(api_key and "请在这里填写" not in api_key)


def extract_json_object(text: str) -> dict:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("missing_json_object")
    return json.loads(text[start : end + 1])


def empty_requirement_from_messages(messages: list[dict[str, str]]) -> dict:
    normalized_messages = normalize_messages(messages)
    raw = latest_user_text(normalized_messages)
    return {
        "raw": raw,
        "query_text": raw,
        "role": "",
        "skills": [],
        "years_min": None,
        "years_max": None,
        "location": "",
        "education": "",
        "salary": "",
        "must_have": [],
        "nice_to_have": [],
    }


def normalize_requirement_json(data: dict, base: dict) -> dict:
    def list_of_strings(value: object) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    years = data.get("years_min")
    try:
        years_min = int(years) if years not in (None, "") else None
    except Exception:
        years_min = None

    years_max_raw = data.get("years_max")
    try:
        years_max = int(years_max_raw) if years_max_raw not in (None, "") else None
    except Exception:
        years_max = None

    education = str(data.get("education") or "")
    raw_text = str(base.get("raw", ""))
    if not education:
        for edu in ["博士", "硕士", "本科", "大专"]:
            if edu in raw_text:
                education = edu
                break

    normalized = {
        **base,
        "role": str(data.get("role") or ""),
        "skills": list_of_strings(data.get("skills")),
        "years_min": years_min,
        "years_max": years_max,
        "location": str(data.get("location") or ""),
        "education": education,
        "salary": str(data.get("salary") or ""),
        "must_have": list_of_strings(data.get("must_have")),
        "nice_to_have": list_of_strings(data.get("nice_to_have")),
    }
    query_parts = [
        normalized["role"],
        " ".join(normalized["skills"]),
        " ".join(normalized["must_have"]),
        " ".join(normalized["nice_to_have"]),
        normalized["location"],
        normalized["education"],
        base.get("raw", ""),
    ]
    normalized["query_text"] = "\n".join(part for part in query_parts if part).strip()
    return normalized


async def parse_requirement_with_llm(request: ChatRequest) -> tuple[dict, bool]:
    messages = [message.model_dump() for message in request.messages]
    base = empty_requirement_from_messages(messages)
    api_key = os.getenv("KIMI_API_KEY")
    model = os.getenv("KIMI_MODEL", "kimi-k2.5")
    if os.getenv("AGENT_LLM_PARSE", "1") == "0" or not api_key or "请在这里填写" in api_key:
        raise RequirementParseError("LLM 需求解析未启用或缺少 KIMI_API_KEY。")

    schema = {
        "role": "",
        "skills": [],
        "years_min": None,
        "years_max": None,
        "location": "",
        "education": "",
        "salary": "",
        "must_have": [],
        "nice_to_have": [],
    }
    system = (
        "你是招聘需求结构化解析器。只输出严格 JSON，不要输出解释。"
        "从 HR 的自然语言和多轮上下文中抽取岗位需求。"
        "字段必须包含 role, skills, years_min, location, education, salary, must_have, nice_to_have。"
        "无法确定的字段用空字符串、空数组或 null。"
        "985/211 属于 nice_to_have 或 must_have，不要误写为 education；硕士/本科才是 education。"
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "schema": schema,
                        "conversation": messages,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.post(KIMI_BASE_URL, json=payload, headers=headers)
        if response.status_code >= 400:
            raise RequirementParseError(f"Kimi 需求解析接口返回错误：{response.text[:500]}")
        content = (
            response.json()
            .get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )
        parsed = extract_json_object(content)
        return normalize_requirement_json(parsed, base), True
    except RequirementParseError:
        raise
    except Exception as error:
        raise RequirementParseError(f"Kimi 需求解析失败：{error}") from error


async def synthesize_agent_reply(
    request: ChatRequest,
    result_reply: str,
    requirement: dict,
    recommendations: list[dict],
    debug: dict,
) -> str:
    if not recommendations or any(not item.get("evidence") for item in recommendations):
        return result_reply
    api_key = os.getenv("KIMI_API_KEY")
    model = os.getenv("KIMI_MODEL", "kimi-k2.5")
    if os.getenv("AGENT_LLM_SYNTHESIS", "1") == "0" or not api_key or "请在这里填写" in api_key:
        return result_reply

    system = (
        "你是 HR 人岗匹配 Agent。你必须只基于传入的检索结果和候选人证据回答，"
        "不能编造不存在的候选人、经历或分数。"
        "如果 debug.branch 是 ask_clarify，要明确告诉用户还缺什么，并给出可直接复制的输入示例。"
        "如果是推荐或追问，要保留 resume_id、匹配度、至少两条理由和至少一条顾虑。"
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "requirement": requirement,
                        "recommendations": [
                            {
                                "resume_id": item.get("resume_id"),
                                "match_score": item.get("match_score", item.get("score")),
                                "profile": item.get("profile"),
                                "reasons": item.get("reasons"),
                                "concerns": item.get("concerns"),
                                "evidence": item.get("evidence"),
                            }
                            for item in recommendations
                        ],
                        "draft_reply": result_reply,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.post(KIMI_BASE_URL, json=payload, headers=headers)
        if response.status_code >= 400:
            return result_reply
        data = response.json()
        reply = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )
        if not reply:
            return result_reply
        allowed_ids = {int(item["resume_id"]) for item in recommendations}
        mentioned_ids = {int(item) for item in re.findall(r"resume_id\s*=\s*(\d+)", reply)}
        return result_reply if mentioned_ids - allowed_ids else reply
    except httpx.HTTPError:
        return result_reply


app = FastAPI(title="Kimi Chat API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        result = run_agent([message.model_dump() for message in request.messages])
        return ChatResponse(reply=result.reply)
    except Exception:
        pass

    api_key = os.getenv("KIMI_API_KEY")
    model = os.getenv("KIMI_MODEL", "kimi-k2.5")

    if not api_key or "请在这里填写" in api_key:
        raise HTTPException(
            status_code=500,
            detail="未检测到 KIMI_API_KEY，请先在 api/.env 中填写你的 Kimi API Key。",
        )

    payload = {
        "model": model,
        "messages": [message.model_dump() for message in request.messages],
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(KIMI_BASE_URL, json=payload, headers=headers)
    except httpx.HTTPError as error:
        raise HTTPException(status_code=502, detail=f"Kimi 服务请求失败：{error}") from error

    if response.status_code >= 400:
        detail: str
        try:
            data = response.json()
            message = data.get("error", {}).get("message")
            error_type = data.get("error", {}).get("type")
            if message and error_type:
                detail = f"{error_type}: {message}"
            elif message:
                detail = str(message)
            else:
                detail = response.text
        except ValueError:
            detail = response.text
        raise HTTPException(status_code=response.status_code, detail=f"Kimi 接口返回错误：{detail}")

    data = response.json()
    reply = (
        data.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
        .strip()
    )

    if not reply:
        raise HTTPException(status_code=502, detail="Kimi 未返回有效回复内容。")

    return ChatResponse(reply=reply)


@app.post("/api/agent/chat", response_model=AgentChatResponse)
async def agent_chat(request: ChatRequest) -> AgentChatResponse:
    parse_warning = ""
    try:
        requirement, parsed_by_llm = await parse_requirement_with_llm(request)
    except RequirementParseError as error:
        parsed_by_llm = False
        parse_warning = str(error)
        requirement = infer_requirement([message.model_dump() for message in request.messages])
    try:
        result = run_agent(
            [message.model_dump() for message in request.messages],
            requirement_override=requirement,
        )
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Agent 运行失败：{error}") from error
    reply = await synthesize_agent_reply(
        request=request,
        result_reply=result.reply,
        requirement=result.requirement,
        recommendations=result.recommendations,
        debug=result.debug,
    )
    return AgentChatResponse(
        reply=reply,
        requirement=result.requirement,
        recommendations=result.recommendations,
        debug={
            **result.debug,
            "llm_parsed": parsed_by_llm,
            "parse_mode": "llm" if parsed_by_llm else "heuristic",
            "parse_warning": parse_warning,
            "llm_synthesized": has_kimi_config(),
        },
    )
