import type { AgentChatMeta, ChatRequest, ChatResponse } from "@/utils/chat";

export interface AgentChatResponse extends ChatResponse, AgentChatMeta {}

export async function sendChatRequest(payload: ChatRequest): Promise<AgentChatResponse> {
  const response = await fetch("/api/agent/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const data = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(data?.detail || "聊天接口调用失败，请稍后重试。");
  }

  return (await response.json()) as AgentChatResponse;
}
