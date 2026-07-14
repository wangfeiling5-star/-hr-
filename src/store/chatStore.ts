import { create } from "zustand";

import type { ChatMessage } from "@/utils/chat";

type ChatStore = {
  messages: ChatMessage[];
  isLoading: boolean;
  error: string | null;
  appendMessage: (message: ChatMessage) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
  clearConversation: () => void;
};

const welcomeMessage: ChatMessage = {
  id: "assistant-welcome",
  role: "assistant",
  content:
    "你好，请输入岗位需求。我会从本地简历库推荐 Top3 候选人，并给出匹配理由和顾虑。",
};

export const useChatStore = create<ChatStore>((set) => ({
  messages: [welcomeMessage],
  isLoading: false,
  error: null,
  appendMessage: (message) =>
    set((state) => ({
      messages: [...state.messages, message],
    })),
  setLoading: (loading) => set({ isLoading: loading }),
  setError: (error) => set({ error }),
  clearConversation: () =>
    set({
      messages: [welcomeMessage],
      isLoading: false,
      error: null,
    }),
}));
