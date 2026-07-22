## ADDED Requirements

### Requirement: Evidence-grounded recommendation explanations
系统 MUST 仅基于检索返回的岗位需求和候选证据生成匹配理由、顾虑和摘要；每条推荐 MUST 可通过 resume_id 和 evidence.chunk_id 回溯到本地数据。

#### Scenario: Grounded synthesis succeeds
- **WHEN** LLM 收到包含候选证据包的生成请求并正常返回
- **THEN** 系统保留 resume_id、match_score、reasons、concerns 和 evidence，并返回生成内容

#### Scenario: LLM adds unsupported candidate facts
- **WHEN** 生成结果包含证据包中不存在的候选人、经历或分数
- **THEN** 系统丢弃该生成结果，改用规则化 grounded reply，并记录 synthesis_rejected

### Requirement: Safe fallback when generation is unavailable
系统 MUST 在没有 API key、LLM 超时或生成服务报错时，使用检索与规则评分结果完成响应，不得将生成失败转换为无依据的通用推荐。

#### Scenario: Synthesis service times out
- **WHEN** Kimi 请求超时或返回 5xx
- **THEN** 系统返回基于 evidence 的确定性回复，并在 debug 中标记 llm_synthesis=false

#### Scenario: Retrieval returns no evidence
- **WHEN** 所有检索通道均无命中或索引不可用
- **THEN** 系统返回澄清/索引不可用状态，不推荐任何候选
