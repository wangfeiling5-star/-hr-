import { Bot, User2 } from "lucide-react";

import type { ChatMessage } from "@/utils/chat";

type MessageListProps = {
  messages: ChatMessage[];
  isLoading: boolean;
};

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
