import { Bot, User2 } from "lucide-react";

import type { ChatMessage } from "@/utils/chat";

type MessageListProps = {
  messages: ChatMessage[];
  isLoading: boolean;
};

function formatYears(value: unknown) {
  if (typeof value === "number" && Number.isFinite(value)) {
    return `${value} 年`;
  }
  return "未知";
}

function renderRecommendations(message: ChatMessage) {
  const recommendations = message.meta?.recommendations ?? [];
  if (!recommendations.length) {
    return null;
  }

  const reranker = message.meta?.debug?.reranker as
    | { status?: string; model?: string }
    | undefined;

  return (
    <div className="recommendation-section">
      <div className="recommendation-head">
        <strong>推荐结果</strong>
        <span>
          精排状态：
          {reranker?.status || "unknown"}
          {reranker?.model ? ` / ${reranker.model}` : ""}
        </span>
      </div>

      <div className="recommendation-list">
        {recommendations.map((item, index) => (
          <article key={`${message.id}-${item.resume_id}`} className="candidate-card">
            <div className="candidate-card-head">
              <div>
                <strong>
                  {index + 1}. {item.profile?.name || `候选人 ${item.resume_id}`}
                </strong>
                <p>
                  resume_id={item.resume_id} / {item.profile?.education_level || "学历未知"} /{" "}
                  {formatYears(item.profile?.years_total)}
                </p>
              </div>

              <div className="score-stack">
                <span className="score-pill score-match">
                  业务匹配 {item.match_score ?? item.score ?? 0}
                </span>
                <span className="score-pill score-retrieval">
                  检索相关 {item.retrieval_score ?? 0}
                </span>
              </div>
            </div>

            {item.profile?.skills?.length ? (
              <div className="tag-row">
                {item.profile.skills.slice(0, 8).map((skill) => (
                  <span key={`${item.resume_id}-${skill}`} className="tag-chip">
                    {skill}
                  </span>
                ))}
              </div>
            ) : null}

            <div className="candidate-columns">
              <div>
                <strong className="section-mini-title">推荐理由</strong>
                <ul className="mini-list">
                  {(item.reasons ?? []).slice(0, 3).map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              </div>

              <div>
                <strong className="section-mini-title">潜在顾虑</strong>
                <ul className="mini-list">
                  {(item.concerns ?? []).slice(0, 2).map((concern) => (
                    <li key={concern}>{concern}</li>
                  ))}
                </ul>
              </div>
            </div>

            {item.evidence?.length ? (
              <div className="evidence-block">
                <strong className="section-mini-title">证据片段</strong>
                <div className="evidence-list">
                  {item.evidence.slice(0, 2).map((evidence) => (
                    <article key={`${item.resume_id}-${evidence.chunk_id}`} className="evidence-card">
                      <div className="evidence-meta">
                        <span>chunk #{evidence.chunk_id}</span>
                        <span>score {evidence.retrieval_score}</span>
                        <span>{evidence.sources.join(" + ")}</span>
                      </div>
                      <p>{evidence.content}</p>
                    </article>
                  ))}
                </div>
              </div>
            ) : null}
          </article>
        ))}
      </div>
    </div>
  );
}

export function MessageList({ messages, isLoading }: MessageListProps) {
  return (
    <section className="panel chat-panel" aria-label="聊天记录">
      <div className="message-list">
        {messages.map((message) => (
          <article
            key={message.id}
            className={`message-row ${message.role === "user" ? "message-row-user" : ""}`}
          >
            <div className={`message-avatar ${message.role === "user" ? "avatar-user" : ""}`}>
              {message.role === "user" ? <User2 size={16} /> : <Bot size={16} />}
            </div>
            <div className={`message-bubble ${message.role === "user" ? "bubble-user" : ""}`}>
              <span className="message-role">
                {message.role === "user" ? "你" : "Kimi"}
              </span>
              <p>{message.content}</p>
              {message.role === "assistant" ? renderRecommendations(message) : null}
            </div>
          </article>
        ))}

        {isLoading ? (
          <article className="message-row">
            <div className="message-avatar">
              <Bot size={16} />
            </div>
            <div className="message-bubble bubble-loading" aria-live="polite">
              <span className="message-role">Kimi</span>
              <div className="typing-dots" aria-hidden="true">
                <span />
                <span />
                <span />
              </div>
              <p>正在思考中...</p>
            </div>
          </article>
        ) : null}
      </div>
    </section>
  );
}
