## ADDED Requirements

### Requirement: RAG candidate matching conversation
系统 MUST 将每轮用户消息解析为岗位需求，并基于当前查询与必要的历史上下文执行 RAG 匹配；追问 MUST 复用原岗位需求而不是从零开始检索。

#### Scenario: Initial matching request
- **WHEN** 用户提交包含岗位方向或核心技能的完整需求
- **THEN** 系统返回最多配置数量的候选、匹配分数、至少两条理由、至少一条顾虑和可追溯证据

#### Scenario: Follow-up refinement
- **WHEN** 用户在同一会话中提出“这几个人谁更适合某场景”等短追问
- **THEN** 系统将上一轮需求与追问合并，重新过滤/重排候选并保持候选证据链

### Requirement: Stable agent API contract
`/api/agent/chat` MUST 保持现有请求格式和 reply、requirement、recommendations 顶层字段，同时允许新增 debug.retrieval、recommendations[].evidence 和降级状态字段。

#### Scenario: Backward-compatible client
- **WHEN** 现有前端只读取 reply 和 recommendations 的旧字段
- **THEN** 请求仍能成功完成，旧字段语义保持不变

#### Scenario: Debug inspection
- **WHEN** 调用方需要诊断一次匹配
- **THEN** debug 至少包含检索 query、通道状态、候选计数、过滤计数和最终排序参数
