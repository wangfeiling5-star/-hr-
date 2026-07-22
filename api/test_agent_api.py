from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.main import RequirementParseError, app


def test_agent_chat_falls_back_to_heuristic_parse(monkeypatch) -> None:
    def fake_parse_requirement_with_llm(request):
        raise RequirementParseError("llm parse failed")

    async def fake_synthesize_agent_reply(**kwargs):
        return kwargs["result_reply"]

    class FakeResult:
        reply = "Top3 推荐如下：\n1. 候选人A（匹配度 80%，resume_id=1）"
        requirement = {
            "raw": "找一个 Java 后端",
            "query_text": "Java 后端",
            "role": "Java 后端",
            "skills": ["Java"],
            "years_min": None,
            "years_max": None,
            "location": "",
            "education": "",
            "salary": "",
            "must_have": [],
            "nice_to_have": [],
        }
        recommendations = [
            {
                "resume_id": 1,
                "score": 80,
                "match_score": 80,
                "business_score": 80,
                "retrieval_score": 76,
                "reasons": ["技能命中：Java", "具备后端经验"],
                "concerns": ["地点待确认"],
                "profile": {"name": "候选人A", "education_level": "本科", "years_total": 5},
                "evidence": [{"chunk_id": 1, "content": "Java 后端经验", "sources": ["fts"], "retrieval_score": 0.8}],
            }
        ]
        debug = {"branch": "recommend", "retrieval": {"channels": {"chroma": "ok", "fts": "ok"}}}

    monkeypatch.setattr("api.main.parse_requirement_with_llm", fake_parse_requirement_with_llm)
    monkeypatch.setattr("api.main.run_agent", lambda messages, requirement_override=None: FakeResult())
    monkeypatch.setattr("api.main.synthesize_agent_reply", fake_synthesize_agent_reply)

    client = TestClient(app)
    response = client.post(
        "/api/agent/chat",
        json={
            "messages": [
                {"role": "system", "content": "test"},
                {"role": "user", "content": "找一个 Java 后端"},
            ]
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["debug"]["llm_parsed"] is False
    assert data["debug"]["parse_mode"] == "heuristic"
    assert data["debug"]["parse_warning"] == "llm parse failed"
