export type ChatRole = "user" | "assistant" | "system";

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

export type ChatPayloadMessage = {
  role: ChatRole;
  content: string;
};

export type ChatRequest = {
  messages: ChatPayloadMessage[];
};

export type ChatResponse = {
  reply: string;
};

export const SYSTEM_PROMPT =
  "你是 HR 人岗匹配 Agent，根据招聘需求推荐候选人，并支持追问。";

export function createMessage(role: "user" | "assistant", content: string): ChatMessage {
  return {
    id: `${role}-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`,
    role,
    content,
  };
}

export function toChatPayload(messages: ChatMessage[]): ChatRequest {
  return {
    messages: [
      { role: "system", content: SYSTEM_PROMPT },
      ...messages.map(({ role, content }) => ({ role, content })),
    ],
  };
}
