# HR 人岗匹配 Agent Demo

这是基于 `HR人岗匹配Agent-Demo规划文档.md` 落地的 Demo MVP：HR 在 Web 聊天框输入自然语言岗位需求，系统从本地简历库推荐 Top3 候选人，并输出匹配理由和顾虑，支持继续追问。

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

## 先填写 Kimi API Key

1. 复制 `api/.env.example` 为 `api/.env`
2. 打开 `api/.env`
3. 将下面这行里的占位内容替换成你的真实 Key：

```env
KIMI_API_KEY=请在这里填写你的Kimi_API_Key
```

如需调整模型，也可以修改：

```env
KIMI_MODEL=kimi-k2.5
```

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

## Web 演示步骤

1. 启动后端：`uvicorn api.main:app --reload --host 127.0.0.1 --port 8000`
2. 启动前端：`npm run dev`
3. 打开 [http://localhost:5173](http://localhost:5173)
4. 复制 `data/演示岗位需求脚本.md` 中任意“主问题”到聊天框
5. 验收页面返回 Top3、匹配度、理由、顾虑
6. 继续输入“这 3 个人里，谁最适合偏交易链路或者高并发场景？”验证追问

## 检查命令

```bash
npm run check
npm run test
npm run build
```
