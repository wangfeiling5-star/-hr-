# Agent Workflow Contract

## 1. 目的

本文档定义本仓库中 `Planner / Generator / Evaluator` 三个智能体的协作契约，用于保证多 Agent 工作流在“规划 -> 执行 -> 验收 -> 回流修复”的闭环中保持一致。

这份契约是 `.trae/workflow.yaml` 与 `.trae/agents/*.md` 的共享约束，优先级高于角色内的自由发挥。

## 2. 角色职责边界

### Planner

- 输入原始需求与项目上下文
- 输出标准化的任务计划
- 定义每个步骤的输入、输出、验收标准、依赖与风险
- 不直接写实现代码

### Generator

- 只执行当前步骤
- 交付代码、配置、测试或文档变更
- 在交付时附带自检结果
- 如果被驳回，只根据缺陷清单做定向修复

### Evaluator

- 只按计划的 acceptance 做验收
- 输出 `pass/fail` 与缺陷清单
- 区分阻塞问题与优化建议
- 不直接修改代码

## 3. 统一术语

| 字段 | 含义 |
|---|---|
| `task_id` | 一次完整需求的唯一标识 |
| `step_id` | 当前任务中的单个执行步骤标识 |
| `objective` | 当前步骤要完成的具体目标 |
| `acceptance` | 当前步骤通过所必须满足的条件 |
| `required_fixes` | 不修复就不能通过的缺陷 |
| `optional_suggestions` | 不阻塞通过的优化建议 |

## 4. Planner 输出契约

Planner 必须输出以下信息：

```yaml
task_id: string
goal: string
context:
  product_target: string
  scope: string
assumptions:
  - string
steps:
  - step_id: string
    name: string
    objective: string
    inputs:
      - string
    outputs:
      - string
    acceptance:
      - string
    dependencies:
      - string
    risks:
      - string
done_definition:
  - string
```

约束：

- `steps` 必须有顺序
- 每个 `acceptance` 必须可验证
- 不允许把多个大阶段压成一个 step

## 5. Generator 输出契约

Generator 必须输出以下信息：

```yaml
step_id: string
status: completed | partial | blocked
changes:
  - path: string
    summary: string
verification:
  - command: string
    result: passed | failed | skipped
notes:
  - string
open_items:
  - string
```

约束：

- `step_id` 必须与当前执行步骤一致
- `changes` 必须真实对应本轮改动
- `verification` 不能为空；若无法执行，必须写明原因

## 6. Evaluator 输出契约

Evaluator 必须输出以下信息：

```yaml
step_id: string
result: pass | fail
summary: string
findings:
  - severity: high | medium | low
    type: contract | logic | regression | validation | docs
    message: string
    location: string
required_fixes:
  - string
optional_suggestions:
  - string
```

约束：

- `result=fail` 时，`required_fixes` 不能为空
- `result=pass` 时，不允许再携带阻塞级问题
- `findings` 应尽量指向具体文件或模块

## 7. 回流协议

当 `Evaluator` 输出 `result: fail` 时：

1. `Generator` 必须先理解 `required_fixes`
2. 只修复与当前步骤直接相关的问题
3. 重跑最小必要验证
4. 重新输出符合第 5 节的结构化结果
5. `Evaluator` 再次基于同一 `acceptance` 复检

## 8. 通过与阻塞条件

### 当前步骤通过

满足以下条件即可视为通过：

- 当前步骤所有 `acceptance` 满足
- 无高严重度阻塞问题
- 代码、文档、契约基本一致

### 当前步骤阻塞

满足以下任一情况可判定为阻塞：

- 外部依赖缺失，无法继续推进
- 同一类问题连续多轮回流仍无法解决
- 计划本身存在重大歧义，无法判断通过标准

## 9. 当前项目推荐步骤序列

基于 `HR人岗匹配RAG-Agent规划文档.md`，默认按以下顺序推进：

1. 需求理解 Tool
2. 简历检索 Tool
3. 评分与推荐 Tool
4. 后端 Agent 接口
5. 前端结果展示
6. 追问与回退逻辑
7. 稳定性、日志与演示文档

## 10. 当前项目的重点验收项

- 是否围绕真实简历证据做推荐
- 检索相关性与业务匹配评分是否分离
- 错误场景是否有明确降级提示
- 前后端接口字段是否一致
- README、规划文档或 OpenSpec 是否需要同步更新
