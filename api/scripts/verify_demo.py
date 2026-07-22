import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from api.agent_core import run_agent


DEMO_QUERIES = [
    "帮我找一个 5 年以上 Java 后端工程师，做过支付系统或者订单系统，本科及以上学历，工作地点最好在深圳。请给我推荐 3 位最匹配的候选人，并说明每个人的匹配理由和需要注意的顾虑。",
    "帮我找一个资深前端工程师，要求熟悉 React，有大型 ToB 项目经验，沟通能力好，能接受偶尔出差。请按匹配度给我推荐 3 位候选人，并说明推荐原因。",
    "帮我找一个数据工程师，要求会 Spark 或 Flink，有实时数仓相关经验，最好是硕士学历。请推荐 3 位候选人，并说明他们分别适合这个岗位的原因。",
]


def assert_recommendation(data: dict) -> None:
    recommendations = data["recommendations"]
    dense_status = data.get("debug", {}).get("retrieval", {}).get("channels", {}).get("chroma")
    if len(recommendations) < 3 and dense_status == "ok":
        raise AssertionError("recommendations_less_than_3_with_dense_available")
    for item in recommendations[:3]:
        if "score" not in item or len(item.get("reasons", [])) < 2 or len(item.get("concerns", [])) < 1:
            raise AssertionError(f"bad_explainability: {item}")
        if not item.get("evidence"):
            raise AssertionError(f"missing_rag_evidence: {item}")


def main() -> None:
    for index, query in enumerate(DEMO_QUERIES, start=1):
        result = run_agent([{"role": "user", "content": query}])
        data = {
            "reply": result.reply,
            "requirement": result.requirement,
            "recommendations": result.recommendations,
            "debug": result.debug,
        }
        assert_recommendation(data)
        top_name = data["recommendations"][0]["profile"]["name"] if data["recommendations"] else "none"
        print(f"script_{index}=ok top={top_name}")

    messages = [{"role": "user", "content": DEMO_QUERIES[0]}]
    first_result = run_agent(messages)
    first = {
        "reply": first_result.reply,
        "recommendations": first_result.recommendations,
    }
    messages.append({"role": "assistant", "content": first["reply"]})
    messages.append({"role": "user", "content": "这 3 个人里，谁最适合偏交易链路或者高并发场景？"})
    follow_result = run_agent(messages)
    follow_reply = follow_result.reply
    assert "上一轮" in follow_reply or "Top3" in follow_reply or "建议" in follow_reply
    print("follow_up=ok")

    for i in range(5):
        result = run_agent([{"role": "user", "content": DEMO_QUERIES[i % 3]}])
        assert_recommendation(
            {
                "reply": result.reply,
                "requirement": result.requirement,
                "recommendations": result.recommendations,
                "debug": result.debug,
            }
        )
    print("five_rounds=ok")
    rag_result = run_agent([{"role": "user", "content": DEMO_QUERIES[0]}])
    retrieval = rag_result.debug.get("retrieval", {})
    if not retrieval.get("channel_hits") or retrieval.get("candidate_count", 0) < 1:
        raise AssertionError(f"bad_rag_debug: {retrieval}")
    print("rag_retrieval=ok")
    print("P0 demo verification ok")


if __name__ == "__main__":
    main()
