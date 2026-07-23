from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from api.agent_core import (  # noqa: E402
    RagConfig,
    build_rerank_document,
    connect_db,
    infer_requirement,
    load_resume_context,
    rerank_documents,
    score_candidate,
    search_by_chroma,
    search_by_fts,
)


def load_eval_set(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def aggregate_channel_hits(hits: list[dict[str, Any]], score_key: str) -> list[dict[str, Any]]:
    by_resume: dict[int, dict[str, Any]] = {}
    for hit in hits:
        resume_id = int(hit["resume_id"])
        score = float(hit.get(score_key, hit.get("score", 0.0)))
        best = by_resume.get(resume_id)
        if best is None:
            by_resume[resume_id] = {
                "resume_id": resume_id,
                "score": score,
                "rank": int(hit["rank"]),
                "evidence": [hit],
            }
            continue
        if score > float(best["score"]):
            best["score"] = score
        best["rank"] = min(int(best["rank"]), int(hit["rank"]))
        best["evidence"].append(hit)
    ranked = list(by_resume.values())
    ranked.sort(key=lambda item: (-float(item["score"]), int(item["rank"]), int(item["resume_id"])))
    return ranked


def build_rrf_contexts(
    requirement: dict[str, Any],
    config: RagConfig,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any], dict[str, Any]]:
    conn = connect_db()
    vector = search_by_chroma(requirement, top_k=config.vector_top_k)
    fts = search_by_fts(conn, requirement, top_k=config.fts_top_k)

    merged: dict[tuple[int, int], dict[str, Any]] = {}
    for channel in (vector, fts):
        for hit in channel["hits"]:
            key = (int(hit["resume_id"]), int(hit.get("chunk_id", 0)))
            item = merged.setdefault(key, {**hit, "rrf": 0.0, "sources": []})
            item["rrf"] += 1.0 / (60 + int(hit["rank"]))
            item["sources"] = sorted(set(item["sources"] + [hit["source"]]))
            if hit.get("content") and len(str(hit["content"])) > len(str(item.get("content", ""))):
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
    diagnostics = {
        "channels": {"chroma": vector["status"], "fts": fts["status"]},
        "channel_hits": {"chroma": len(vector["hits"]), "fts": len(fts["hits"])},
        "merged_chunks": len(merged),
        "candidate_count": len(contexts),
    }
    return contexts, diagnostics, vector, fts


def run_reranker(
    requirement: dict[str, Any], contexts: list[dict[str, Any]], config: RagConfig
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rerank_inputs = [build_rerank_document(item) for item in contexts[: config.reranker_top_k]]
    result = rerank_documents(
        query=requirement.get("query_text") or requirement.get("raw", ""),
        documents=rerank_inputs,
        top_n=config.reranker_top_k,
    )
    status = str(result.get("status", "skipped"))
    if status != "ok":
        return contexts, {"status": status, "input_candidates": len(rerank_inputs)}

    reranked_contexts = contexts[: config.reranker_top_k]
    scored_contexts: list[dict[str, Any]] = []
    for item in result.get("results", []):
        idx = int(item["index"])
        if 0 <= idx < len(reranked_contexts):
            context = reranked_contexts[idx]
            context["reranker_score"] = float(item["score"])
            scored_contexts.append(context)
    scored_contexts.sort(key=lambda item: float(item.get("reranker_score") or 0.0), reverse=True)
    for rank, context in enumerate(scored_contexts, start=1):
        context["reranker_rank"] = rank
        context["retrieval_score"] = round(max(0.0, min(100.0, float(context["reranker_score"]) * 100)), 2)
    untouched = [item for item in contexts if item not in scored_contexts]
    return scored_contexts + untouched, {"status": "ok", "input_candidates": len(rerank_inputs)}


def rank_to_ids(items: list[dict[str, Any]], key: str | None = None) -> list[int]:
    ranked = list(items)
    if key:
        ranked.sort(key=lambda item: (-float(item.get(key) or 0.0), int(item.get("resume_id", 0))))
    return [int(item["resume_id"]) for item in ranked]


def dcg(scores: list[int]) -> float:
    total = 0.0
    for index, rel in enumerate(scores, start=1):
        gain = (2**rel) - 1
        total += gain / math.log2(index + 1)
    return total


def compute_metrics(ranked_ids: list[int], judgments: dict[int, int]) -> dict[str, float]:
    relevant = {resume_id: rel for resume_id, rel in judgments.items() if rel > 0}
    if not relevant:
        return {
            "Recall@20": 0.0,
            "Precision@3": 0.0,
            "HitRate@3": 0.0,
            "MRR@10": 0.0,
            "nDCG@10": 0.0,
        }

    top20 = ranked_ids[:20]
    top10 = ranked_ids[:10]
    top3 = ranked_ids[:3]

    recall = sum(1 for resume_id in relevant if resume_id in top20) / len(relevant)
    precision = sum(1 for resume_id in top3 if judgments.get(resume_id, 0) > 0) / 3.0
    hitrate = 1.0 if any(judgments.get(resume_id, 0) == 2 for resume_id in top3) else 0.0

    reciprocal_rank = 0.0
    for index, resume_id in enumerate(top10, start=1):
        if judgments.get(resume_id, 0) > 0:
            reciprocal_rank = 1.0 / index
            break

    actual_scores = [judgments.get(resume_id, 0) for resume_id in top10]
    ideal_scores = sorted(relevant.values(), reverse=True)[:10]
    ndcg = dcg(actual_scores) / dcg(ideal_scores) if ideal_scores and dcg(ideal_scores) > 0 else 0.0

    return {
        "Recall@20": recall,
        "Precision@3": precision,
        "HitRate@3": hitrate,
        "MRR@10": reciprocal_rank,
        "nDCG@10": ndcg,
    }


def mean_metric(stage_results: list[dict[str, float]], key: str) -> float:
    return sum(item[key] for item in stage_results) / len(stage_results) if stage_results else 0.0


def p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil(len(ordered) * 0.95) - 1)
    return ordered[index]


def evaluate_query(query: dict[str, Any], config: RagConfig) -> dict[str, Any]:
    requirement = infer_requirement([{"role": "user", "content": query["text"]}])
    judgments = {int(item["resume_id"]): int(item["relevance"]) for item in query["judgments"]}

    t0 = time.perf_counter()
    contexts, retrieval_debug, vector, fts = build_rrf_contexts(requirement, config)
    retrieval_elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

    dense_ranked = aggregate_channel_hits(vector["hits"], "score")
    bm25_ranked = aggregate_channel_hits(fts["hits"], "score")
    rrf_ranked = list(contexts)

    t1 = time.perf_counter()
    reranked_contexts, reranker_info = run_reranker(requirement, list(contexts), config)
    rerank_elapsed_ms = round((time.perf_counter() - t1) * 1000, 2)

    final_ranked = [score_candidate(context, requirement) for context in reranked_contexts]
    final_ranked.sort(
        key=lambda item: (-float(item.get("match_score") or 0.0), -float(item.get("retrieval_score") or 0.0))
    )

    rankings = {
        "Dense only": rank_to_ids(dense_ranked),
        "BM25 only": rank_to_ids(bm25_ranked),
        "RRF fusion": rank_to_ids(rrf_ranked),
        "Reranker": rank_to_ids(reranked_contexts),
        "Reranker + business constraints": rank_to_ids(final_ranked),
    }
    metrics = {stage: compute_metrics(ranked_ids, judgments) for stage, ranked_ids in rankings.items()}

    return {
        "query_id": query["query_id"],
        "split": query["split"],
        "text": query["text"],
        "notes": query.get("notes", ""),
        "metrics": metrics,
        "latency_ms": {
            "retrieval": retrieval_elapsed_ms,
            "reranker": rerank_elapsed_ms,
            "total": round(retrieval_elapsed_ms + rerank_elapsed_ms, 2),
        },
        "debug": {
            **retrieval_debug,
            "reranker": reranker_info,
        },
        "top3": {
            stage: rankings[stage][:3]
            for stage in [
                "Dense only",
                "BM25 only",
                "RRF fusion",
                "Reranker",
                "Reranker + business constraints",
            ]
        },
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    stage_names = [
        "Dense only",
        "BM25 only",
        "RRF fusion",
        "Reranker",
        "Reranker + business constraints",
    ]
    splits = sorted({result["split"] for result in results})
    report: dict[str, Any] = {"overall": {}, "by_split": {}}

    for split in ["all", *splits]:
        subset = results if split == "all" else [item for item in results if item["split"] == split]
        stage_summary: dict[str, Any] = {}
        for stage in stage_names:
            metrics_list = [item["metrics"][stage] for item in subset]
            rerank_failures = sum(
                1
                for item in subset
                if stage in {"Reranker", "Reranker + business constraints"}
                and item["debug"]["reranker"]["status"] != "ok"
            )
            stage_summary[stage] = {
                "query_count": len(subset),
                "Recall@20": round(mean_metric(metrics_list, "Recall@20"), 4),
                "Precision@3": round(mean_metric(metrics_list, "Precision@3"), 4),
                "HitRate@3": round(mean_metric(metrics_list, "HitRate@3"), 4),
                "MRR@10": round(mean_metric(metrics_list, "MRR@10"), 4),
                "nDCG@10": round(mean_metric(metrics_list, "nDCG@10"), 4),
                "top3_success_count": sum(1 for item in metrics_list if item["HitRate@3"] > 0),
                "top3_success_total": len(metrics_list),
                "retrieval_latency_p95_ms": round(p95([item["latency_ms"]["retrieval"] for item in subset]), 2),
                "reranker_latency_p95_ms": round(p95([item["latency_ms"]["reranker"] for item in subset]), 2),
                "total_latency_p95_ms": round(p95([item["latency_ms"]["total"] for item in subset]), 2),
                "reranker_failure_count": rerank_failures,
            }
        if split == "all":
            report["overall"] = stage_summary
        else:
            report["by_split"][split] = stage_summary
    return report


def to_markdown(dataset: dict[str, Any], summary: dict[str, Any], results: list[dict[str, Any]]) -> str:
    lines = [
        "# 检索评测报告",
        "",
        f"- 数据集版本：`{dataset.get('version', 'unknown')}`",
        f"- 查询总数：`{len(results)}`",
        f"- 开发集：`{sum(1 for item in results if item['split'] == 'dev')}`",
        f"- 验收集：`{sum(1 for item in results if item['split'] == 'acceptance')}`",
        "",
        "## 总体指标",
        "",
        "| 阶段 | Recall@20 | Precision@3 | HitRate@3 | MRR@10 | nDCG@10 | Top3 成功条数 | P95 总延迟(ms) | Reranker失败数 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for stage, metrics in summary["overall"].items():
        lines.append(
            "| {stage} | {Recall@20:.4f} | {Precision@3:.4f} | {HitRate@3:.4f} | {MRR@10:.4f} | {nDCG@10:.4f} | {top3_success_count}/{top3_success_total} | {total_latency_p95_ms:.2f} | {reranker_failure_count} |".format(
                stage=stage,
                **metrics,
            )
        )

    lines.extend(
        [
            "",
            "## 分集指标",
            "",
        ]
    )
    for split, stage_summary in summary["by_split"].items():
        lines.extend(
            [
                f"### {split}",
                "",
                "| 阶段 | Recall@20 | Precision@3 | HitRate@3 | MRR@10 | nDCG@10 |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for stage, metrics in stage_summary.items():
            lines.append(
                "| {stage} | {Recall@20:.4f} | {Precision@3:.4f} | {HitRate@3:.4f} | {MRR@10:.4f} | {nDCG@10:.4f} |".format(
                    stage=stage,
                    **metrics,
                )
            )
        lines.append("")

    lines.extend(["## 单查询 Top3 快照", ""])
    for item in results:
        lines.append(f"### {item['query_id']} ({item['split']})")
        lines.append(f"- 查询：{item['text']}")
        lines.append(f"- 说明：{item['notes']}")
        lines.append(
            f"- 延迟：retrieval={item['latency_ms']['retrieval']}ms, reranker={item['latency_ms']['reranker']}ms, total={item['latency_ms']['total']}ms"
        )
        lines.append(
            f"- reranker 状态：{item['debug']['reranker']['status']} / channels={item['debug']['channels']}"
        )
        for stage, top_ids in item["top3"].items():
            lines.append(f"- {stage}: {top_ids}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", default="data/eval/relevance_labels.json")
    parser.add_argument("--output-json", default="data/eval/reports/retrieval_report.json")
    parser.add_argument("--output-md", default="data/eval/reports/retrieval_report.md")
    args = parser.parse_args()

    dataset = load_eval_set((REPO_ROOT / args.labels).resolve())
    config = RagConfig.from_env()
    results = [evaluate_query(query, config) for query in dataset["queries"]]
    summary = summarize(results)

    json_path = (REPO_ROOT / args.output_json).resolve()
    md_path = (REPO_ROOT / args.output_md).resolve()
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)

    report_payload = {
        "dataset_version": dataset.get("version", ""),
        "summary": summary,
        "results": results,
        "cost_tracking": {
            "available": False,
            "note": "当前脚本未接入供应商账单或 token 计费明细，只统计延迟与失败数。",
        },
    }
    json_path.write_text(json.dumps(report_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(to_markdown(dataset, summary, results), encoding="utf-8")

    print(f"queries={len(results)}")
    for stage, metrics in summary["overall"].items():
        print(
            f"{stage}: Recall@20={metrics['Recall@20']:.4f} "
            f"Precision@3={metrics['Precision@3']:.4f} "
            f"HitRate@3={metrics['HitRate@3']:.4f} "
            f"MRR@10={metrics['MRR@10']:.4f} "
            f"nDCG@10={metrics['nDCG@10']:.4f}"
        )
    print(f"json_report={json_path}")
    print(f"markdown_report={md_path}")


if __name__ == "__main__":
    main()
