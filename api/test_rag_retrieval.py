from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api.agent_core import RagConfig, format_recommendations, search_candidates, score_candidate


def build_test_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE resumes (id INTEGER PRIMARY KEY, file_name TEXT, file_path TEXT, text TEXT);
        CREATE TABLE resume_profiles (resume_id INTEGER PRIMARY KEY, profile_json TEXT);
        CREATE VIRTUAL TABLE resume_chunks_fts USING fts5(content, resume_id UNINDEXED, chunk_id UNINDEXED);
        INSERT INTO resumes VALUES (1, 'java.txt', 'java.txt', 'Java Spring payment system 6 years');
        INSERT INTO resume_profiles VALUES (1, '{"name":"A","years_total":6,"skills":["Java"]}');
        INSERT INTO resume_chunks_fts VALUES ('Java Spring payment system', 1, 10);
        """
    )
    return conn


def test_fts_fallback_has_evidence(monkeypatch) -> None:
    monkeypatch.setattr("api.agent_core.DEFAULT_CHROMA", Path("missing"))
    monkeypatch.setattr("api.agent_core.rerank_documents", lambda query, documents, top_n: {"status": "unconfigured", "results": []})
    conn = build_test_db()
    requirement = {"query_text": "Java", "skills": ["Java"], "must_have": [], "role": "Java"}
    contexts, debug = search_candidates(conn, requirement, RagConfig(vector_top_k=3, fts_top_k=3))
    assert debug["channels"]["chroma"] == "index_unavailable"
    assert debug["channels"]["fts"] == "ok"
    assert debug["reranker"]["status"] == "unconfigured"
    assert contexts[0]["evidence"][0]["chunk_id"] == 10


def test_scoring_preserves_grounding() -> None:
    conn = build_test_db()
    context = {
        **dict(conn.execute("SELECT id AS resume_id, file_name, file_path, text FROM resumes").fetchone()),
        "profile": {"name": "A", "years_total": 6, "skills": ["Java"]},
        "retrieval_source": "fts",
        "retrieval_score": 1.0,
        "evidence": [{"chunk_id": 10, "content": "Java Spring payment system", "source": "fts", "score": 1.0}],
    }
    result = score_candidate(context, {"skills": ["Java"], "must_have": [], "years_min": 5})
    assert result["match_score"] == result["score"]
    assert result["business_score"] == result["match_score"]
    assert result["retrieval_source"] == "fts"
    assert result["retrieval_score"] == 1.0
    assert result["evidence"][0]["chunk_id"] == 10


def test_reranker_reorders_candidates(monkeypatch) -> None:
    monkeypatch.setattr("api.agent_core.DEFAULT_CHROMA", Path("missing"))

    def fake_rerank_documents(query: str, documents: list[str], top_n: int) -> dict:
        assert query == "Java"
        assert len(documents) == 2
        return {
            "status": "ok",
            "results": [
                {"index": 1, "score": 0.98},
                {"index": 0, "score": 0.12},
            ],
        }

    monkeypatch.setattr("api.agent_core.rerank_documents", fake_rerank_documents)
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE resumes (id INTEGER PRIMARY KEY, file_name TEXT, file_path TEXT, text TEXT);
        CREATE TABLE resume_profiles (resume_id INTEGER PRIMARY KEY, profile_json TEXT);
        CREATE VIRTUAL TABLE resume_chunks_fts USING fts5(content, resume_id UNINDEXED, chunk_id UNINDEXED);
        INSERT INTO resumes VALUES (1, 'a.txt', 'a.txt', 'Java backend');
        INSERT INTO resumes VALUES (2, 'b.txt', 'b.txt', 'Java payment expert');
        INSERT INTO resume_profiles VALUES (1, '{"name":"A","years_total":6,"skills":["Java"]}');
        INSERT INTO resume_profiles VALUES (2, '{"name":"B","years_total":7,"skills":["Java","支付"]}');
        INSERT INTO resume_chunks_fts VALUES ('Java backend', 1, 10);
        INSERT INTO resume_chunks_fts VALUES ('Java payment expert', 2, 20);
        """
    )
    requirement = {"query_text": "Java", "skills": ["Java"], "must_have": [], "role": "Java"}
    contexts, debug = search_candidates(
        conn,
        requirement,
        RagConfig(vector_top_k=3, fts_top_k=3, reranker_top_k=2),
    )
    assert debug["reranker"]["status"] == "ok"
    assert contexts[0]["resume_id"] == 2
    assert contexts[0]["reranker_rank"] == 1
    assert contexts[0]["reranker_score"] == 0.98


def test_format_recommendations_contains_degrade_notice() -> None:
    reply = format_recommendations(
        requirement={"role": "Java 后端"},
        recommendations=[],
        relaxed=True,
        retrieval_debug={
            "channels": {"chroma": "index_unavailable", "fts": "ok"},
            "reranker": {"status": "unconfigured"},
        },
    )
    assert "已放宽地点、学历和部分年限要求" in reply
    assert "已回退到 FTS 关键词召回" in reply
    assert "当前未执行云端精排" in reply
