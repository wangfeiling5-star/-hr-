## Context

项目是 React + FastAPI 的 HR 人岗匹配 Demo。离线阶段已经把简历切块写入 SQLite，并可选写入 Chroma；在线阶段在 `api/agent_core.py` 中解析岗位需求、优先查询 Chroma 或 FTS，再用规则评分生成推荐。当前主要问题是两种召回没有合并、候选上下文没有稳定携带命中 chunk，且生成回复无法严格区分“检索证据”和“模型补全”。

## Goals / Non-Goals

**Goals:**

- 形成可测试的 RAG pipeline：query construction、hybrid retrieval、filter、rerank、evidence packaging、grounded synthesis。
- 默认同时使用 Chroma 语义召回和 SQLite FTS 关键词召回，并通过 RRF 或归一化分数合并。
- 让每个推荐项带有 chunk 级证据、召回来源、分数和过滤原因。
- 保持现有 `/api/agent/chat` 请求入口和离线数据格式兼容，并支持无 Chroma 时降级到 FTS。

**Non-Goals:**

- 本次不更换 Chroma、SQLite 或 Kimi 服务商。
- 本次不引入在线简历上传、权限系统或多租户索引。
- 本次不把 LLM 评分作为唯一排序依据，也不允许模型生成未检索候选。

## Decisions

### 1. 采用混合召回而非单一向量检索

对岗位查询分别执行 Chroma top-N 语义检索和 SQLite FTS top-N 关键词检索，按 resume_id 去重后用 Reciprocal Rank Fusion 合并。Chroma 不可用时保留 FTS 路径；两者都不可用时返回明确的 `retrieval_unavailable` 状态。相比只依赖向量检索，这能覆盖精确技能、缩写和中文岗位词；相比只依赖 FTS，则能减少同义表达漏召回。

### 2. 以 chunk 为证据、以 resume 为排序单位

检索结果先保留 chunk_id、内容、来源和原始排名，再聚合到候选人。候选人的初始相关性取其最佳 chunk 与多 chunk 覆盖度的组合，结构化条件（年限、学历、地点、必备技能）只用于过滤或重排，不覆盖原始证据。这样既能提供可引用片段，又避免同一简历多个 chunk 重复占位。

### 3. 分阶段处理并固定 debug 契约

`search_candidates` 拆为 `build_query -> retrieve_chunks -> aggregate_candidates -> apply_filters -> rerank`，每阶段返回可序列化的数据。`debug.retrieval` 至少包含 query、各通道命中数、合并候选数、过滤淘汰数、索引可用性和阈值。推荐项增加 `evidence` 列表，但保留现有 `resume_id`、`match_score`、`reasons`、`concerns` 字段以兼容前端。

### 4. 生成阶段只接收证据包

给 Kimi 的 prompt 只传递结构化岗位需求、Top-K 候选和每位候选的证据片段；要求模型不得新增候选、分数或经历。若生成调用失败，直接返回规则化 grounded reply；若没有达到阈值的候选，则返回澄清或放宽条件建议，不伪造推荐。

### 5. 配置优先于硬编码

新增环境变量或配置读取：`RAG_VECTOR_TOP_K`、`RAG_FTS_TOP_K`、`RAG_CANDIDATE_TOP_K`、`RAG_MIN_SCORE`、`RAG_REQUIRE_EVIDENCE`。默认值保持当前 Demo 的 Top3 体验，并允许离线回归脚本覆盖这些参数。

## Risks / Trade-offs

- [Risk] 云端 embedding 可能不可用或限流 -> 保留 FTS 通道，并在 debug 中明确标记 dense channel unavailable；禁止使用 hash/random 向量冒充语义 embedding。
- [Risk] 混合召回扩大候选集导致响应变慢 → 先限制每通道 top-N，候选聚合后再做轻量规则重排，LLM 只处理最终 Top-K。
- [Risk] 旧数据没有完整 chunk 元数据 → 对缺失字段使用 resume 级回退，并在 debug 中标记 `evidence_degraded`。
- [Risk] 现有前端依赖推荐字段格式 → 只新增字段，不删除旧字段；补充 API schema 和回归测试。

## Migration Plan

1. 先实现新的检索数据结构和纯函数测试，不改变 API 默认输出。
2. 更新离线索引脚本调用 SiliconFlow `BAAI/bge-m3` Embedding API，写入索引版本/embedding 元数据并使用现有数据重建 Chroma；未配置 key 时必须显式失败。
3. 切换 Agent 默认走 hybrid RAG，保留 `RAG_MODE=legacy` 作为短期回滚开关。
4. 运行 Demo 回归、API 测试和前端构建；确认无结果、追问、Chroma 缺失三类降级场景。
5. 稳定后移除 legacy 开关（另立变更），不在本次强制删除旧脚本。

## Open Questions

- 生产环境是否会提供更高质量的中文 embedding；若会，应在后续变更中定义 provider 和重建索引策略。
- 结构化过滤默认采用“硬过滤”还是“软惩罚”；本提案默认必备条件硬过滤、地点和学历可配置软惩罚。
