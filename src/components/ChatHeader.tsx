import { Bot, RotateCcw, Sparkles } from "lucide-react";

type ChatHeaderProps = {
  onReset: () => void;
  disabled: boolean;
};

export function ChatHeader({ onReset, disabled }: ChatHeaderProps) {
  return (
    <header className="panel panel-header">
      <div className="hero-copy">
        <div className="eyebrow">
          <Sparkles size={16} />
          <span>最小可演示聊天界面</span>
        </div>
        <h1>HR 人岗匹配 Agent 对话界面</h1>
        <p>
          当前版本只保留最基础的聊天能力，用于验证前端交互与模型接口是否跑通。
        </p>
      </div>

      <div className="hero-meta">
        <div className="status-card">
          <Bot size={18} />
          <div>
            <strong>Kimi 已接入</strong>
          </div>
        </div>

        <button className="ghost-button" type="button" onClick={onReset} disabled={disabled}>
          <RotateCcw size={16} />
          <span>清空会话</span>
        </button>
      </div>
    </header>
  );
}
