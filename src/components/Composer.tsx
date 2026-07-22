import { useState } from "react";
import { CornerDownLeft, SendHorizonal } from "lucide-react";

type ComposerProps = {
  disabled: boolean;
  error: string | null;
  onSubmit: (content: string) => Promise<void>;
};

export function Composer({ disabled, error, onSubmit }: ComposerProps) {
  const [value, setValue] = useState("");

  async function handleSubmit() {
    const trimmed = value.trim();
    if (!trimmed || disabled) {
      return;
    }

    setValue("");
    await onSubmit(trimmed);
  }

  return (
    <section className="panel composer-panel">
      <div className="composer-meta">
        <div>
          <strong>对话输入</strong>
          <p>支持多轮上下文。</p>
        </div>
        <div className="hint-chip">
          <CornerDownLeft size={14} />
          <span>Enter 发送</span>
        </div>
      </div>

      <label className="sr-only" htmlFor="chat-input">
        输入消息
      </label>
      <textarea
        id="chat-input"
        className="composer-input"
        placeholder="例如：帮我找一个 5 年以上 Java 后端工程师，做过支付或订单系统，本科及以上，base 深圳。"
        value={value}
        rows={4}
        onChange={(event) => setValue(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            void handleSubmit();
          }
        }}
      />

      <div className="composer-footer">
        <p className={`feedback-text ${error ? "feedback-error" : ""}`}>
          {error || " "}
        </p>

        <button className="send-button" type="button" onClick={() => void handleSubmit()} disabled={disabled}>
          <SendHorizonal size={16} />
          <span>{disabled ? "发送中..." : "发送消息"}</span>
        </button>
      </div>
    </section>
  );
}
