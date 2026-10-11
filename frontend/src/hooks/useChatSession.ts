import { useEffect, useRef, useState } from "react";
import type { Dispatch, SetStateAction } from "react";
import { api, streamChat, streamRetry } from "../api";
import { t } from "../locale";
import type { Book, ChatMessage, CitationDetail } from "../types";

interface ChatSessionInput {
  book: Book | null;
  page: number;
  routeBookId: string | null;
  activeIdRef: { current: string | null };
  setMessages: Dispatch<SetStateAction<ChatMessage[]>>;
  notify: (message: string) => void;
}

export function useChatSession({ book, page, routeBookId, activeIdRef, setMessages, notify }: ChatSessionInput) {
  const [streamingText, setStreamingText] = useState("");
  const [streamingCitations, setStreamingCitations] = useState<CitationDetail[]>([]);
  const [sending, setSending] = useState(false);
  const [chatPhase, setChatPhase] = useState<"finding_pages" | "thinking" | "answering">("finding_pages");
  const [chatScope, setChatScope] = useState("");
  const [chatEstimate, setChatEstimate] = useState<number | null>(null);
  const [chatCacheStatus, setChatCacheStatus] = useState("");
  const [chatError, setChatError] = useState("");
  const [askSelection, setAskSelection] = useState("");
  const chatAbortRef = useRef<AbortController | null>(null);

  useEffect(() => () => chatAbortRef.current?.abort(), [routeBookId]);

  const loadMessagesAfterStream = async (id: string): Promise<void> => {
    if (activeIdRef.current !== id) return;
    const fresh = await api.messages(id);
    if (activeIdRef.current === id) setMessages(fresh);
  };
  const sendChat = async (text: string, options?: { selection?: string; action?: string; page?: number; think_deeper?: boolean }): Promise<void> => {
    if (!book || sending) return;
    const targetBook = book;
    const sourcePage = options?.page ?? page;
    const selection = options?.selection;
    const action = options?.action;
    const controller = new AbortController();
    chatAbortRef.current = controller;
    setSending(true);
    setChatPhase("finding_pages");
    setChatError("");
    setStreamingText("");
    setStreamingCitations([]);
    setChatScope("");
    setChatEstimate(null);
    setChatCacheStatus("");
    setMessages((current) => [...current, {
      id: "pending-" + Date.now(),
      role: "user",
      content: text,
      source_page: sourcePage,
      selection_text: selection,
      action,
      status: "pending",
    }]);
    let doneMessage: ChatMessage | null = null;
    try {
      await streamChat(targetBook.id, { text, page: sourcePage, think_deeper: options?.think_deeper ?? false,
        ...(selection ? { selection } : {}), ...(action ? { action } : {}) }, {
        delta: (part) => { setChatPhase("answering"); setStreamingText((current) => current + part); },
        citation: (citation) => setStreamingCitations((current) => [...current, citation]),
        status: (status) => {
          setChatPhase(status.phase);
          if (status.scope_label) setChatScope(status.scope_label);
          if (typeof status.estimated_cost_usd === "number") setChatEstimate(status.estimated_cost_usd);
          if (status.cache_status) setChatCacheStatus(status.cache_status);
        },
        done: (message) => { doneMessage = message; },
      }, controller.signal);
      try {
        await loadMessagesAfterStream(targetBook.id);
      } catch {
        if (doneMessage && activeIdRef.current === targetBook.id) setMessages((current) => [...current, doneMessage as ChatMessage]);
      }
    } catch (reason) {
      if (controller.signal.aborted) {
        await new Promise((resolve) => window.setTimeout(resolve, 120));
        try { await loadMessagesAfterStream(targetBook.id); } catch { /* The saved interruption can be loaded later. */ }
      } else {
        const message = reason instanceof Error ? reason.message : t("Không gửi được câu hỏi.");
        setChatError(message);
        try { await loadMessagesAfterStream(targetBook.id); } catch { /* Keep the visible pending question. */ }
        throw reason;
      }
    } finally {
      setSending(false);
      setStreamingText("");
      setStreamingCitations([]);
      if (chatAbortRef.current === controller) chatAbortRef.current = null;
    }
  };
  const retryChat = async (assistantId: string | number, thinkDeeper: boolean): Promise<void> => {
    if (!book || sending) return;
    const id = book.id;
    const controller = new AbortController();
    chatAbortRef.current = controller;
    setSending(true);
    setChatPhase("finding_pages");
    setChatError("");
    setStreamingText("");
    setStreamingCitations([]);
    setChatScope("");
    setChatEstimate(null);
    setChatCacheStatus("");
    try {
      await streamRetry(id, assistantId, thinkDeeper, {
        delta: (part) => { setChatPhase("answering"); setStreamingText((current) => current + part); },
        citation: (citation) => setStreamingCitations((current) => [...current, citation]),
        status: (status) => {
          setChatPhase(status.phase);
          if (status.scope_label) setChatScope(status.scope_label);
          if (typeof status.estimated_cost_usd === "number") setChatEstimate(status.estimated_cost_usd);
          if (status.cache_status) setChatCacheStatus(status.cache_status);
        },
        done: () => {},
      }, controller.signal);
      await loadMessagesAfterStream(id);
    } catch (reason) {
      if (controller.signal.aborted) {
        await new Promise((resolve) => window.setTimeout(resolve, 120));
        try { await loadMessagesAfterStream(id); } catch { /* The saved interruption can be loaded later. */ }
      } else {
        setChatError(reason instanceof Error ? reason.message : t("Không thử lại được câu hỏi."));
        try { await loadMessagesAfterStream(id); } catch { /* Keep the visible history. */ }
        throw reason;
      }
    } finally {
      setSending(false);
      setStreamingText("");
      setStreamingCitations([]);
      if (chatAbortRef.current === controller) chatAbortRef.current = null;
    }
  };
  const refreshMessages = (): void => {
    if (!book) return;
    api.messages(book.id).then((fresh) => { setMessages(fresh); setChatError(""); })
      .catch((reason: unknown) => notify(reason instanceof Error ? reason.message : t("Không tải lại được chat.")));
  };

  return {
    streamingText, streamingCitations, sending, chatPhase, chatScope,
    chatEstimate, chatCacheStatus, chatError, askSelection, setAskSelection,
    chatAbortRef, sendChat, retryChat, refreshMessages,
  };
}
