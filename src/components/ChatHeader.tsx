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
          当前版本已接入本地简历检索、候选人推荐、理由顾虑与证据片段展示，可直接用于演示人岗匹配闭环。
        </p>
      </div>

      <div className="hero-meta">
        <div className="status-card">
          <Bot size={18} />
          <div>
            <strong>RAG 检索已接入</strong>
            <span>支持 Top3 推荐、证据片段与追问</span>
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
