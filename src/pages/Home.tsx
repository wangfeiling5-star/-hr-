import { ChatHeader } from "@/components/ChatHeader";
import { Composer } from "@/components/Composer";
import { MessageList } from "@/components/MessageList";
import { useChat } from "@/hooks/useChat";

export default function Home() {
  const { messages, isLoading, error, submitMessage, clearConversation } = useChat();

  return (
    <main className="app-shell">
      <div className="ambient ambient-left" />
      <div className="ambient ambient-right" />

      <section className="app-frame">
        <ChatHeader onReset={clearConversation} disabled={isLoading} />
        <MessageList messages={messages} isLoading={isLoading} />
        <Composer disabled={isLoading} error={error} onSubmit={submitMessage} />
      </section>
    </main>
  );
}
