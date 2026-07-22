import { useMemo } from "react";

import { useChatStore } from "@/store/chatStore";
import { sendChatRequest } from "@/utils/chatApi";
import { createMessage, toChatPayload } from "@/utils/chat";

export function useChat() {
  const messages = useChatStore((state) => state.messages);
  const isLoading = useChatStore((state) => state.isLoading);
  const error = useChatStore((state) => state.error);
  const appendMessage = useChatStore((state) => state.appendMessage);
  const setLoading = useChatStore((state) => state.setLoading);
  const setError = useChatStore((state) => state.setError);
  const clearConversation = useChatStore((state) => state.clearConversation);

  const canSend = useMemo(() => !isLoading, [isLoading]);

  async function submitMessage(content: string) {
    const trimmed = content.trim();
    if (!trimmed || isLoading) {
      return;
    }

    const nextUserMessage = createMessage("user", trimmed);
    const nextMessages = [...messages, nextUserMessage];

    appendMessage(nextUserMessage);
    setLoading(true);
    setError(null);

    try {
      const response = await sendChatRequest(toChatPayload(nextMessages));
      appendMessage(
        createMessage("assistant", response.reply, {
          requirement: response.requirement,
          recommendations: response.recommendations,
          debug: response.debug,
        }),
      );
    } catch (submitError) {
      const message =
        submitError instanceof Error ? submitError.message : "模型调用失败，请稍后重试。";
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  return {
    messages,
    isLoading,
    error,
    canSend,
    submitMessage,
    clearConversation,
  };
}
