## ADDED Requirements

### Requirement: Hybrid retrieval for job requirements
系统 MUST 将岗位需求查询发送到可用的向量检索和关键词检索通道，并在 resume_id 维度合并去重；当某一通道不可用时，系统 MUST 使用剩余通道并标记降级状态。

#### Scenario: Both retrieval channels are available
- **WHEN** 用户提交包含岗位方向、技能或项目要求的查询
- **THEN** 系统分别执行 Chroma 和 SQLite FTS 检索，合并候选并为每个命中保留来源与排名

#### Scenario: Vector index is unavailable
- **WHEN** Chroma 目录、collection 或查询失败
- **THEN** 系统继续使用 SQLite FTS 返回候选，并在 debug.retrieval 中标记 vector_unavailable

### Requirement: Candidate evidence aggregation
系统 MUST 以简历 chunk 为最小证据单元，并将命中 chunk 聚合到候选人；每个候选人 MUST 至少包含一个 evidence 项，除非系统明确将其标记为 evidence_degraded。

#### Scenario: Resume has multiple matching chunks
- **WHEN** 同一 resume_id 命中多个检索 chunk
- **THEN** 系统只生成一个候选人条目，并保留去重后的 chunk_id、片段内容、来源和相关性分数

#### Scenario: Candidate lacks chunk metadata
- **WHEN** 检索结果只能关联到简历全文而不能关联 chunk
- **THEN** 系统使用简历级回退证据，并将 evidence_degraded=true 暴露给调用方

### Requirement: Configurable filtering and reranking
系统 MUST 在召回后应用可配置的候选数量、最低相关性阈值和结构化条件；系统 MUST 记录过滤原因，并按综合相关性与岗位匹配分数输出最终 Top-K。

#### Scenario: Candidate fails a hard requirement
- **WHEN** 候选人缺少明确的必备技能或低于硬性年限要求
- **THEN** 系统从默认推荐列表中排除该候选，并记录 hard_filter_reason

#### Scenario: No candidate passes the threshold
- **WHEN** 所有召回候选人的综合分数都低于 RAG_MIN_SCORE
- **THEN** 系统返回空 recommendations、可操作的放宽条件或澄清提示，并且不生成虚构候选
