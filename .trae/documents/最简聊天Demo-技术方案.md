## 1. 架构设计
```mermaid
flowchart LR
    A["React 前端单页"] --> B["FastAPI 聊天接口"]
    B --> C["Kimi OpenAI 兼容接口"]
    B --> D["本地环境变量 .env"]
```

## 2. 技术说明
- 前端：React 18 + Vite + 原生 CSS
- 后端：FastAPI + Uvicorn + httpx
- 接口风格：REST，前端调用单一聊天接口
- 外部服务：Kimi（通过 API Key 调用）
- 配置方式：后端 `.env` 文件提供 `KIMI_API_KEY`

## 3. 路由定义
| 路由 | 用途 |
|-------|---------|
| / | 聊天主页，展示消息列表与输入区 |

## 4. API 定义

### 4.1 POST /api/chat
请求体：

```ts
type ChatMessage = {
  role: "user" | "assistant" | "system";
  content: string;
};

type ChatRequest = {
  messages: ChatMessage[];
};
```

返回体：

```ts
type ChatResponse = {
  reply: string;
};
```

异常返回：

```ts
type ErrorResponse = {
  detail: string;
};
```

## 5. 服务端架构
```mermaid
flowchart TD
    A["ChatController /api/chat"] --> B["ChatService"]
    B --> C["EnvConfig"]
    B --> D["KimiClient"]
```

## 6. 数据模型
本次最小 Demo 不引入数据库，消息历史仅保存在浏览器内存中，由前端请求时一并传给后端。

### 6.1 数据结构定义
```mermaid
classDiagram
    class ChatMessage {
      +string role
      +string content
    }

    class ChatRequest {
      +ChatMessage[] messages
    }

    class ChatResponse {
      +string reply
    }
```

## 7. 实现约束
- 只实现单页聊天能力，不接入简历检索、推荐卡片、LangGraph 或数据库
- API Key 不写入前端代码，统一放在后端环境变量中
- 默认使用 Kimi 的 OpenAI 兼容接口，模型名称可在后端配置中调整
- 若未配置 API Key，后端接口需返回清晰报错，便于本地配置
- 优先保证本地单机启动简单，采用前后端分离但结构极简
