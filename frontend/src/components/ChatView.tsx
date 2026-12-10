import { formatMoney, formatNumber, settingLabel } from "../locale";
import { useEffect, useRef, useState } from "react";
import type { ChatMessage } from "../types";
import type { StudyPanelProps } from "./StudyPanel";
import MarkdownAnswer from "./MarkdownAnswer";

export default function ChatView({
  book,
  study,
  messages,
  annotations,
  streamingText,
  streamingCitations,
  sending,
  chatPhase,
  chatScope,
  chatEstimate,
  chatCacheStatus,
  chatError,
  page,
  askSelection,
  chatInputRef,
  focusChatInputIfRequested,
  onReprocessRequested,
  onPageChange,
  onCitation,
  onSend,
  onRetryMessage,
  onStop,
  onRefreshMessages,
  onClearSelection,
  onSaveMessage,
}: Pick<StudyPanelProps, "book" | "study" | "messages" | "annotations" | "streamingText" | "streamingCitations" | "sending" | "chatPhase" | "chatScope" | "chatEstimate" | "chatCacheStatus" | "chatError" | "page" | "askSelection" | "chatInputRef" | "focusChatInputIfRequested" | "onReprocessRequested" | "onPageChange" | "onCitation" | "onSend" | "onRetryMessage" | "onStop" | "onRefreshMessages" | "onClearSelection" | "onSaveMessage">) {
  const [draft, setDraft] = useState("");
  const [thinkDeeper, setThinkDeeper] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [retryError, setRetryError] = useState("");
  const [saveError, setSaveError] = useState<{ id: string | number; text: string } | null>(null);
  const [savingMessageId, setSavingMessageId] = useState<string | number | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const selectedQuoteRef = useRef<HTMLDivElement>(null);
  const previousBook = useRef("");
  const ready = book.chat_ready ?? ["ready", "completed", "summarizing"].includes(book.status);
  const chapter = study.chapters.find((item) => page >= item.page_start && page <= item.page_end);
  const canSummarize = Boolean(chapter?.summary);
  const pageOutsideChapters = study.chapters.length > 0 && !chapter;
  const canShowProblem = Boolean(study.overview?.central_problem);
  const mapLanguageMatches = !study.language || study.language === "en";

  useEffect(() => {
    if (!sending) { setElapsed(0); return; }
    const started = Date.now();
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 250);
    return () => window.clearInterval(timer);
  }, [sending]);

  useEffect(() => {
    if (previousBook.current === book.id) return;
    previousBook.current = book.id;
    setDraft("");
    setRetryError("");
    setSaveError(null);
    const saved = Number(localStorage.getItem("book-study:chat-scroll:" + book.id));
    requestAnimationFrame(() => {
      if (scrollRef.current) scrollRef.current.scrollTop = Number.isFinite(saved) ? saved : scrollRef.current.scrollHeight;
    });
  }, [book.id, messages.length]);

  useEffect(() => {
    if (!askSelection) return;
    if (chatInputRef.current && !chatInputRef.current.disabled) chatInputRef.current.focus();
    else selectedQuoteRef.current?.focus();
  }, [askSelection, ready, chatInputRef]);

  useEffect(() => focusChatInputIfRequested(), [focusChatInputIfRequested]);

  const submit = async (text = draft, options?: { selection?: string; action?: string; page?: number }): Promise<void> => {
    const trimmed = text.trim();
    if (!trimmed || sending || !ready) return;
    setDraft("");
    setRetryError("");
    try {
      await onSend(trimmed, {
        ...options,
        think_deeper: thinkDeeper,
        selection: options && "selection" in options ? options.selection : askSelection || undefined,
      });
      onClearSelection();
    } catch {
      setDraft(trimmed);
    }
  };

  const retryInterrupted = (message: ChatMessage, index: number): void => {
    const previous = [...messages.slice(0, index)].reverse().find((message) => message.role === "user");
    if (!previous) return;
    if (previous.source_page && book.included_pages && !book.included_pages.includes(previous.source_page)) {
      setRetryError("Source PDF page " + previous.source_page + " is no longer among the pages AI may read. Choose an allowed page and ask again.");
      return;
    }
    setRetryError("");
    void onRetryMessage(message.id, thinkDeeper).catch(() => {});
  };

  const saveAnswer = async (message: ChatMessage): Promise<void> => {
    setSavingMessageId(message.id);
    setSaveError(null);
    try {
      await onSaveMessage(message);
    } catch (reason) {
      setSaveError({ id: message.id, text: reason instanceof Error ? reason.message : "Could not save the answer." });
    } finally {
      setSavingMessageId(null);
    }
  };

  return (
    <div className="chat-layout">
      <div className="chat-history" ref={scrollRef}
        onScroll={(event) => localStorage.setItem("book-study:chat-scroll:" + book.id, String(event.currentTarget.scrollTop))}
        role="region" tabIndex={0} aria-label="Book chat history">
        {!messages.length && !streamingText ? (
          <div className="chat-empty">
            <h2 className="font-medium text-ink">Ask about this book</h2>
            <p className="mt-1 text-sm text-muted">Each answer links to a PDF page so you can check it yourself.</p>
          </div>
        ) : null}
        {messages.map((message, index) => (
          <article key={message.id} className={"message " + (message.role === "user" ? "message-user" : "message-assistant")}>
            <div className="message-meta">
              <strong>{message.role === "user" ? "You" : "Book assistant"}</strong>
              {message.scope ? <span>{message.scope}</span> : null}
              {message.status === "interrupted" ? <span className="text-danger">Interrupted</span> : null}
            </div>
            <div className="message-body">
              {message.role === "assistant"
                ? <MarkdownAnswer text={message.content} citations={message.citations ?? []} structuredCitations={message.model_id === "claude-haiku-5-5"}
                    citationDetails={message.citation_details} onCitation={onCitation}
                    unverifiedCitations={message.unverified_citations ?? []}
                    labels={book.page_labels} onPageChange={onPageChange} />
                : message.content}
            </div>
            {message.role === "assistant" && message.status === "complete" ? (
              <div className="message-actions">
                <button className="button-subtle" disabled={!message.citations?.length || savingMessageId === message.id
                  || annotations.some((item) => item.source === "chat_answer" && String(item.message_id) === String(message.id))}
                  title={!message.citations?.length ? "This answer has no verified source page" : undefined}
                  onClick={() => void saveAnswer(message)}>
                  {annotations.some((item) => item.source === "chat_answer" && String(item.message_id) === String(message.id))
                    ? "Saved to Notes" : "Save to Notes"}
                </button>
                {saveError?.id === message.id ? <span className="text-danger" role="alert">{saveError.text}</span> : null}
              </div>
            ) : null}
            {message.role === "assistant" && message.status === "interrupted"
              ? <button className="button-secondary mt-2" disabled={sending} onClick={() => retryInterrupted(message, index)}>Retry question</button>
              : null}
          </article>
        ))}
        {sending ? (
          <article className="message message-assistant" aria-live="polite">
            <div className="message-meta"><strong>Book assistant</strong><span>{chatPhase === "answering" ? "Answering…" : chatPhase === "thinking" ? "Thinking…" : "Finding pages…"}</span></div>
            <div className="message-body">{streamingText
              ? <MarkdownAnswer text={streamingText} citations={[]} citationDetails={streamingCitations} structuredCitations={book.chat_model === "claude-haiku-5-5"} labels={book.page_labels}
                  onPageChange={onPageChange} onCitation={onCitation} pending />
              : "Finding relevant passages in the book…"}</div>
          </article>
        ) : null}
        {chatError ? (
          <div className="notice-error" role="alert">
            <span>{chatError}</span>
            <button className="button-secondary" onClick={onRefreshMessages}>Reload chat</button>
          </div>
        ) : null}
      </div>
      <div className="chat-compose">
        {retryError ? <div className="notice-error mb-2" role="alert">{retryError}</div> : null}
        {!mapLanguageMatches && (canSummarize || canShowProblem) ? (
          <div className="notice-warning mb-2" role="status">
            {"Reprocess the study map in the app language to use its quick questions."}
            <button className="button-secondary" onClick={(event) => onReprocessRequested(event.currentTarget)}>View reprocessing estimate</button>
          </div>
        ) : null}
        {askSelection ? (
          <div className="selected-quote" ref={selectedQuoteRef} tabIndex={-1}>
            <span>{"Text selected on PDF page "}{page}: “{askSelection.slice(0, 180)}{askSelection.length > 180 ? "…" : ""}”</span>
            <button aria-label="Clear selection" onClick={onClearSelection}>×</button>
          </div>
        ) : null}
        <div className="suggestion-list" aria-label="Quick questions">
          <button disabled={!ready || sending} onClick={() => void submit("Explain this page.", { action: "explain_page" })}>Explain this page</button>
          {pageOutsideChapters ? null : <button disabled={!ready || sending || !canSummarize || !mapLanguageMatches} title={!mapLanguageMatches ? "Reprocess the study map in the app language to use its quick questions." : !canSummarize ? "Chapter summary not ready" : undefined}
            onClick={() => void submit("Summarize this chapter.", { action: "study_map_chapter" })}>Summarize this chapter</button>}
          <button disabled={!ready || sending || !canShowProblem || !mapLanguageMatches} title={!mapLanguageMatches ? "Reprocess the study map in the app language to use its quick questions." : !canShowProblem ? "Book overview not ready" : undefined}
            onClick={() => void submit("What central problem does this book address?", { action: "study_map_problem" })}>What is the central problem?</button>
        </div>
        {ready && ((study.language && !mapLanguageMatches) || (book.status !== "ready" && book.status !== "completed" && (!canSummarize || !canShowProblem)))
          ? <p className="chat-prompt-note">{study.language && !mapLanguageMatches
            ? "Reprocess the study map in the app language to use its quick questions."
            : "The chapter summary and book overview appear when analysis finishes."}</p> : null}
        {!ready ? <p className="mb-2 text-sm text-muted">Chat becomes available after the book is indexed. You can read the PDF now.</p> : null}
        <div className="compose-options">
          {sending ? <div className="chat-status" role="status">
            <span>{chatPhase === "answering" ? "Answering" : chatPhase === "thinking" ? "Thinking" : "Finding pages"} · {formatNumber(elapsed)}{" seconds"}</span>
            {chatScope ? <span>{chatScope}</span> : null}
            {chatEstimate !== null ? <span>{"Estimate "}{formatMoney(chatEstimate)}{chatCacheStatus ? " · " + settingLabel(chatCacheStatus) : ""}</span> : null}
            <button className="button-secondary" onClick={onStop}>Stop</button>
          </div> : null}
        </div>
        <div className="compose-row">
          <label className="sr-only" htmlFor="chat-input">Book question</label>
          <textarea id="chat-input" ref={chatInputRef} value={draft} disabled={!ready || sending}
            placeholder={ready ? "Ask about this book…" : "Preparing chat…"}
            rows={2}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                void submit();
              }
            }} />
        </div>
        <div className="compose-footer">
          <label className="think-toggle">
            <input type="checkbox" checked={thinkDeeper} disabled={sending}
              onChange={(event) => setThinkDeeper(event.target.checked)} />
            <span className="think-switch" aria-hidden="true" />
            <span>Think deeper</span>
          </label>
          <button className="button-primary" disabled={!ready || sending || !draft.trim()} onClick={() => void submit()}>Send</button>
        </div>
        <p className="compose-hint">Enter to send · Shift+Enter for a new line · Citations use original PDF page numbers.</p>
      </div>
    </div>
  );
}
