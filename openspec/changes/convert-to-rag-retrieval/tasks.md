## 1. RAG 数据结构与配置

- [x] 1.1 在 `api/agent_core.py` 中定义 chunk 命中、候选证据、检索诊断和 RAG 配置的数据结构，并实现环境变量默认值读取
- [x] 1.2 实现岗位查询构造，统一初始请求与追问场景的 query_text、结构化过滤条件和历史上下文
- [x] 1.3 为离线 Chroma 构建脚本补充 embedding/index 版本元数据，并确保旧索引可被识别和重建

## 2. 混合召回与候选聚合

- [x] 2.1 将现有 Chroma 查询改造成返回 chunk_id、内容、距离/排名和通道状态的向量召回函数
- [x] 2.2 将现有 SQLite FTS 查询改造成返回 chunk 级命中、snippet、BM25 排名和通道状态的关键词召回函数
- [x] 2.3 实现双通道去重与 RRF/归一化合并，按 resume_id 聚合 chunk 证据并限制每份简历的证据数量
- [x] 2.4 实现 Chroma、FTS 均不可用或无结果时的可区分降级状态，禁止返回无证据候选

## 3. 过滤、重排与 Agent 集成

- [x] 3.1 将年限、学历、地点和必备技能过滤拆成可配置的硬过滤/软惩罚阶段，并输出淘汰原因
- [x] 3.2 将候选相关性、结构化匹配分和证据覆盖度合成为最终排序分，支持最低阈值和最终 Top-K
- [x] 3.3 更新 `run_agent` 及其推荐结果，使每项包含 evidence、retrieval_source、filter/retrieval metadata，同时保留旧字段
- [x] 3.4 为追问复用上一轮岗位需求并重新执行过滤/重排，覆盖“谁更适合某场景”等短查询

## 4. 证据约束生成与 API 契约

- [x] 4.1 更新 `api/main.py` 的 LLM synthesis prompt，只传入结构化需求和证据包，并拒绝无法回溯的生成结果
- [x] 4.2 增加 LLM 超时、无 API key、检索无证据时的确定性 grounded fallback 和 debug 标记
- [x] 4.3 更新 `/api/agent/chat` 响应模型/序列化，暴露 debug.retrieval、evidence 和降级状态且不破坏旧客户端
- [x] 4.4 在前端消息处理不依赖新字段的前提下，补充可选的检索来源/证据展示或安全忽略逻辑

## 5. 测试、索引与文档

- [x] 5.1 为混合召回、RRF 合并、证据聚合、硬过滤、阈值降级和追问上下文补充后端单元测试
- [x] 5.2 扩展 `api/scripts/verify_demo.py`，验证 Chroma 可用、Chroma 缺失、无命中和 LLM synthesis 失败四类 RAG 场景
- [x] 5.3 使用现有离线数据重建 Chroma，运行数据检查、脚本回归、API 测试和前端 `npm run check`/`npm run build`
- [x] 5.4 更新 README 和启动示例，说明 RAG 检索链路、配置项、索引重建方式和证据字段
- [x] 5.5 用 SiliconFlow `BAAI/bge-m3` 替换临时 hash embedding，并在缺少配置或索引不兼容时显式降级到 FTS
