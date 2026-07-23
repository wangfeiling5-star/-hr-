# HR 人岗匹配 Agent Demo

这是 HR 人岗匹配 Agent 的现有 Demo 实现。最新目标与验收基线见 [`HR人岗匹配RAG-Agent规划文档.md`](./HR人岗匹配RAG-Agent规划文档.md)：系统将使用真实云端 Embedding、混合召回和 Reranker，从本地简历库推荐 Top3 候选人，并输出匹配理由、顾虑和可回溯证据。

## 功能范围

- 本地简历库检索与 Top3 推荐
- 每位候选人输出匹配度、至少 2 条理由、至少 1 条顾虑
- 支持追问和条件放宽回退
- SQLite + Chroma 离线落盘，运行时直接加载

## 目录说明

- `src/`：React 前端
- `api/`：FastAPI 后端和 Agent 核心逻辑
- `api/scripts/`：数据检查、离线预处理、命令行 Demo、验收脚本
- `data/store/`：SQLite 和 Chroma 持久化数据
- 项目根目录文档：Demo 规划与技术说明

## 先填写环境变量

1. 复制 `api/.env.example` 为 `api/.env`
2. 打开 `api/.env`
3. 至少填写下面两个 Key：

```env
KIMI_API_KEY=请在这里填写你的Kimi_API_Key
SILICONFLOW_API_KEY=请在这里填写你的SiliconFlow_API_Key
```

如需调整模型，也可以修改：

```env
KIMI_MODEL=kimi-k2.5
SILICONFLOW_EMBEDDING_MODEL=BAAI/bge-m3
SILICONFLOW_RERANK_MODEL=BAAI/bge-reranker-v2-m3
```

- `KIMI_API_KEY`：用于需求解析与回复润色
- `SILICONFLOW_API_KEY`：用于真实 Embedding 与云端 Reranker

## 一键启动

Windows 下可以直接双击或执行：

```bat
run_demo.bat
```

这个脚本会：

- 检查 `api/.env`
- 检查 Python 依赖
- 检查并安装前端依赖
- 同时启动后端 `8000` 和前端 `5173`

## 启动前端

```bash
npm install
npm run dev
```

前端默认运行在 [http://localhost:5173](http://localhost:5173)。

## 启动后端

先安装 Python 依赖：

```bash
pip install -r api/requirements.txt
```

再启动 FastAPI：

```bash
uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

后端默认运行在 [http://127.0.0.1:8000](http://127.0.0.1:8000)，前端已通过 Vite 代理将 `/api/*` 请求转发到这个地址。

## 离线预处理：简历入库、Embedding、画像

演示前先跑一次离线预处理，运行时就可以直接加载本地数据，不再重解析简历：

```bash
python api/scripts/preprocess_offline.py --reset --profile-mode heuristic
```

落盘产物：

- `data/store/resumes.sqlite3`：简历全文、切片、FTS、结构化画像
- `data/store/chroma/`：Chroma 持久化向量库，collection 为 `resume_chunks`

如果要用 Kimi 做正式结构化画像抽取，先确认 `api/.env` 有可用 `KIMI_API_KEY`，再执行：

```bash
python api/scripts/preprocess_offline.py --profile-mode kimi --force-profiles
```

只重建 Chroma 可执行：

```bash
python api/scripts/build_resume_chroma.py --reset
```

## 命令行验收

检查 P0-1 数据准备：

```bash
python api/scripts/check_demo_data.py
```

跑单条岗位需求：

```bash
python api/scripts/run_agent_demo.py "帮我找一个 5 年以上 Java 后端工程师，做过支付系统或者订单系统，本科及以上学历，工作地点最好在深圳。请给我推荐 3 位最匹配的候选人，并说明每个人的匹配理由和需要注意的顾虑。"
```

跑完整 Demo 回归：3 条预设脚本、1 轮追问、连续 5 轮稳定性。

```bash
python api/scripts/verify_demo.py
```

期望输出包含：

```text
script_1=ok
script_2=ok
script_3=ok
follow_up=ok
five_rounds=ok
P0 demo verification ok
```

## 离线评测集与指标报告

规划文档要求的固定评测集已经放在：

- `data/eval/relevance_labels.json`

其中包含：

- 20 条固定岗位查询
- `dev / acceptance` 划分
- 三级相关性标注：`0=不相关`、`1=部分相关`、`2=高度相关`
- 每条标签对应的判断依据与简历片段说明

运行离线评测：

```bash
python api/scripts/evaluate_retrieval.py
```

输出产物：

- `data/eval/reports/retrieval_report.json`
- `data/eval/reports/retrieval_report.md`

评测脚本会分别统计以下阶段：

- `Dense only`
- `BM25 only`
- `RRF fusion`
- `Reranker`
- `Reranker + business constraints`

核心指标包括：

- `Recall@20`
- `Precision@3`
- `HitRate@3`
- `MRR@10`
- `nDCG@10`

同时也会记录：

- 检索/精排延迟
- reranker 失败次数
- 每条查询在不同阶段的 Top3 快照

## Web 演示步骤

1. 启动后端：`uvicorn api.main:app --reload --host 127.0.0.1 --port 8000`
2. 启动前端：`npm run dev`
3. 打开 [http://localhost:5173](http://localhost:5173)
4. 复制 `data/演示岗位需求脚本.md` 中任意“主问题”到聊天框
5. 验收页面返回 Top3、业务匹配分、检索相关分、理由、顾虑和证据片段
6. 继续输入“这 3 个人里，谁最适合偏交易链路或者高并发场景？”验证追问
7. 如遇解析失败、向量通道不可用或未执行精排，页面回复会明确显示降级提示，不会直接中断

## 检查命令

```bash
npm run check
npm run test
npm run build
```

## RAG retrieval matching

The agent now uses a hybrid RAG pipeline: requirement parsing, Chroma vector retrieval, SQLite FTS retrieval, reciprocal-rank fusion, candidate reranking, and evidence-grounded response generation.

Each recommendation can include:

- `match_score` / `business_score`: 人岗业务匹配分
- `retrieval_score`: 检索相关性分
- `retrieval_rank` / `reranker_rank`
- `reranker_score`
- `evidence`
- `retrieval_source`

Diagnostics are available under `debug.retrieval`, including channel status, hit counts, merged chunks, candidate counts, and reranker status. The API also returns:

- `debug.parse_mode`: `llm` or `heuristic`
- `debug.parse_warning`: LLM 需求解析失败时的回退原因
- `debug.llm_synthesized`: 是否启用 Kimi 结果润色

```env
SILICONFLOW_API_KEY=your_siliconflow_key
SILICONFLOW_EMBEDDING_MODEL=BAAI/bge-m3
SILICONFLOW_RERANK_MODEL=BAAI/bge-reranker-v2-m3
SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1
RAG_VECTOR_TOP_K=30
RAG_FTS_TOP_K=30
RAG_RERANK_TOP_K=20
RAG_CANDIDATE_TOP_K=3
RAG_MIN_SCORE=45
```

Rebuild the vector index after changing resume chunks or the embedding implementation:

```bash
python api/scripts/build_resume_chroma.py --reset
```

The vector index must be rebuilt with a configured SiliconFlow key after changing the embedding model. The runtime never substitutes hash or random vectors; without a usable dense embedding index it reports the dense channel as unavailable and falls back to SQLite FTS.

When Chroma is unavailable, retrieval falls back to FTS. The agent does not recommend candidates when neither channel provides evidence.

When LLM requirement parsing fails, `/api/agent/chat` falls back to heuristic parsing instead of returning a hard error. When the cloud reranker is unavailable, the response explicitly marks that reranking was skipped and keeps the RRF ordering for demo continuity.
