export type ChatRole = "user" | "assistant" | "system";

export type RetrievalEvidence = {
  chunk_id: number;
  content: string;
  sources: string[];
  retrieval_score: number;
};

export type AgentRecommendation = {
  resume_id: number;
  score: number;
  match_score?: number;
  business_score?: number;
  retrieval_score?: number;
  retrieval_source?: string;
  retrieval_rank?: number | null;
  reranker_rank?: number | null;
  reranker_score?: number | null;
  reasons?: string[];
  concerns?: string[];
  profile?: {
    name?: string;
    education_level?: string;
    years_total?: number | null;
    skills?: string[];
  };
  evidence?: RetrievalEvidence[];
};

export type AgentChatMeta = {
  requirement?: Record<string, unknown>;
  recommendations?: AgentRecommendation[];
  debug?: Record<string, unknown>;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  meta?: AgentChatMeta;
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

export function createMessage(
  role: "user" | "assistant",
  content: string,
  meta?: AgentChatMeta,
): ChatMessage {
  return {
    id: `${role}-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`,
    role,
    content,
    meta,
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
