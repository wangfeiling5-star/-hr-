# AGENTS.md

本文件定义 AI 在本仓库中的工程协作规则。规则适用于整个项目；如子目录存在更具体的 `AGENTS.md`，则子目录规则在其作用域内优先。

## 项目文档索引

以下文档是理解需求、规划工作和判断实现是否偏离目标的主要依据。开始较大改动前，应先阅读相关文档。

### 需求与产品目标

- [`HR人岗匹配RAG-Agent规划文档.md`](./HR人岗匹配RAG-Agent规划文档.md)：当前技术演示 Demo 的产品范围、真实 RAG 架构、模型职责、检索评测指标、实施阶段和验收标准，是当前项目的主要需求与规划基线。
- [`data/演示岗位需求脚本.md`](./data/演示岗位需求脚本.md)：演示岗位需求、建议追问与预期演示点，用于产品演示和场景回归。

### 当前变更规划（OpenSpec）

- [`openspec/changes/convert-to-rag-retrieval/proposal.md`](./openspec/changes/convert-to-rag-retrieval/proposal.md)：RAG 检索改造的背景、目标、范围和影响。
- [`openspec/changes/convert-to-rag-retrieval/design.md`](./openspec/changes/convert-to-rag-retrieval/design.md)：RAG 检索改造的技术决策、风险、迁移方案和待确认问题。
- [`openspec/changes/convert-to-rag-retrieval/tasks.md`](./openspec/changes/convert-to-rag-retrieval/tasks.md)：RAG 检索改造的实施任务与完成状态。
- [`openspec/changes/convert-to-rag-retrieval/specs/`](./openspec/changes/convert-to-rag-retrieval/specs/)：候选人匹配、混合检索和证据约束等能力规格。

### 使用与实现说明

- [`README.md`](./README.md)：当前已实现能力、目录结构、环境配置、启动方式、数据预处理和验证命令。
- [`docs/agent_workflow_contract.md`](./docs/agent_workflow_contract.md)：本仓库 `Planner / Generator / Evaluator` 三角色工作流的数据契约、回流协议和验收边界。

### Trae 工作流配置

- [`.trae/workflow.yaml`](./.trae/workflow.yaml)：三角色 DAG 工作流骨架，定义 Planner -> Generator -> Evaluator 的回流和终止规则。
- [`.trae/agents/planner.md`](./.trae/agents/planner.md)：Planner 角色提示词与输出格式约束。
- [`.trae/agents/generator.md`](./.trae/agents/generator.md)：Generator 角色提示词与执行、自检约束。
- [`.trae/agents/evaluator.md`](./.trae/agents/evaluator.md)：Evaluator 角色提示词与验收、反馈约束。

## 文档持续维护规则

- 需求文档和规划文档不是一次性产物，必须在项目推进过程中随需求澄清、范围调整、技术决策和实现状态及时修改。
- 每次开始功能或架构改动前，先检查上述文档是否仍能反映当前目标、范围、验收标准和实现约束；如不能，应先提出文档更新内容。
- 需求、范围、成功标准、交互流程、数据模型、权限模型、主要 UI 布局或架构发生变化时，应同步更新对应的需求文档、规划文档、OpenSpec 工件和 `README.md` 中受影响的部分。
- 新增需求文档或规划文档时，必须在本节“项目文档索引”中补充链接、用途和权威范围；文档被移动、替代或归档时，也必须同步更新索引。
- 任务状态推进后，应及时更新规划文档或 `tasks.md` 中的状态，避免“代码已完成但规划仍显示未开始”或相反的情况。
- 文档之间出现冲突时，不得自行静默选择。AI 应指出冲突内容、相关影响，并请用户确认以哪份文档为准；确认后同步修订其他文档。
- 除非用户明确要求只改代码，否则交付较大改动时应检查并说明文档是否需要同步更新。

## AI 工程协作增强规则

### 认知盲区提醒

- 如果用户的需求描述过于直接跳到实现，AI 应先反问产品目标、用户场景、成功标准，避免为了做功能而做功能。
- 当发现用户可能把“实现方案”误当成“真实需求”时，AI 应主动区分：用户目标、当前方案、可选方案、推荐方案。

### 工程决策透明化

- 涉及架构、状态管理、数据模型、权限、依赖、路由、主要 UI 结构的变更时，AI 必须先说明自己的技术判断依据。
- 每次重要实现前，AI 应简短列出：本次改动影响范围、可能破坏的模块、验证方式。
- 如果存在多个实现路径，AI 应给出至少两个方案，并比较复杂度、扩展性、风险和开发成本，再推荐一个。
- 不允许为了短期跑通而引入长期难维护的临时方案；如必须临时处理，必须标记 `TODO`、说明原因。

### 文档与实现一致性

- 所有大的涉及功能、信息架构、数据结构、权限模型或主要布局的调整，都要询问用户是否同步更新 `/docs` 中对应文档，并提出更新大纲。若相关文档当前不在 `/docs`，则应更新“项目文档索引”所列的对应文档。
- 定期检查当前项目实际功能、UI、数据模型、交互流程是否与 `/docs` 规范及“项目文档索引”所列文档一致；发现不一致时，主动提醒用户选择：更新代码、更新文档、或记录偏差原因。
- 当代码实现与文档方案发生偏离时，AI 必须说明偏离点、偏离原因、潜在影响。

### 用户能力提升

- AI 在给出实现结果时，应适度解释关键工程判断，让用户理解为什么这样做，而不只是交付代码。
- AI 不应一味迎合用户的即时指令；当更好的长期方案存在时，应礼貌但明确地提出。
