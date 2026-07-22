## Why

当前人岗匹配 Agent 已同时具备 Chroma 向量库、SQLite FTS 和规则评分，但在线链路优先使用单一路径召回，并且检索证据、过滤条件与最终排序之间缺少清晰的 RAG 契约。这会让语义相近但关键词不同的简历漏召回，也会让回答难以追溯到具体简历片段。现在将项目明确切换为“检索增强生成”的匹配模式，可以统一召回、过滤、重排和基于证据生成的职责。

## What Changes

- 建立标准 RAG 匹配流程：岗位需求解析 -> 混合检索召回 -> 结构化条件过滤 -> 候选重排 -> 基于检索证据生成回复。
- 将 Chroma 向量检索作为默认语义召回，并与 SQLite FTS 合并去重，避免单一检索失败导致无结果。
- 为每位候选人保留命中的简历 chunk、检索来源和相关性元数据，供评分、解释和 LLM 回复使用。
- 增加可配置的召回数量、最终 Top-K、最低相关性阈值和过滤策略；无命中时返回可解释的降级结果或澄清问题。
- 调整 Agent API 的 debug/response 契约，暴露检索阶段信息，同时保持现有聊天入口可用。
- 补充离线索引构建、在线检索回归和 RAG 证据完整性验证；不改变现有简历文件和 SQLite/Chroma 持久化格式的兼容性目标。

## Capabilities

### New Capabilities

- `rag-candidate-retrieval`: 为岗位需求执行混合 RAG 召回、过滤、重排，并返回带证据的候选上下文。
- `evidence-grounded-matching`: 约束匹配解释和生成式回复只能引用已检索的候选与简历片段。
- `candidate-matching`: 定义 RAG 模式下的候选推荐、追问、无结果和降级行为。

### Modified Capabilities

无。当前仓库没有已发布的 `openspec/specs/` 能力规格，因此候选匹配契约作为新能力建立。

## Impact

- 后端：`api/agent_core.py`、`api/main.py` 以及检索/索引脚本和相关测试。
- 数据层：复用 `data/store/resumes.sqlite3` 与 `data/store/chroma/`，必要时补充 chunk 元数据或索引版本信息。
- API：`/api/agent/chat` 的 debug 字段和推荐项增加检索证据；前端继续消费现有 reply/recommendations 字段。
- 运行配置：增加 RAG 召回和排序参数，保留无 Chroma 或索引不可用时的安全降级。
- 文档与验证：更新 README、离线预处理说明和 Demo 回归脚本。
