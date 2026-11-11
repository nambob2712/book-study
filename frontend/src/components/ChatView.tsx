import { formatMoney, formatNumber, localizeScope, t } from "../locale";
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
  appLanguage,
  onReprocessRequested,
  onPageChange,
  onCitation,
  onSend,
  onRetryMessage,
  onStop,
  onRefreshMessages,
  onClearSelection,
  onSaveMessage,
}: Pick<StudyPanelProps, "book" | "study" | "messages" | "annotations" | "streamingText" | "streamingCitations" | "sending" | "chatPhase" | "chatScope" | "chatEstimate" | "chatCacheStatus" | "chatError" | "page" | "askSelection" | "chatInputRef" | "focusChatInputIfRequested" | "appLanguage" | "onReprocessRequested" | "onPageChange" | "onCitation" | "onSend" | "onRetryMessage" | "onStop" | "onRefreshMessages" | "onClearSelection" | "onSaveMessage">) {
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
  const mapLanguageMatches = study.language === appLanguage;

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
      setRetryError(t("Trang nguồn PDF ") + previous.source_page + t(" không còn trong tập trang AI đọc. Hãy chọn trang hợp lệ rồi hỏi lại."));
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
      setSaveError({ id: message.id, text: reason instanceof Error ? reason.message : t("Không lưu được câu trả lời.") });
    } finally {
      setSavingMessageId(null);
    }
  };

  return (
    <div className="chat-layout">
      <div className="chat-history" ref={scrollRef}
        onScroll={(event) => localStorage.setItem("book-study:chat-scroll:" + book.id, String(event.currentTarget.scrollTop))}
        role="region" tabIndex={0} aria-label={t("Lịch sử chat của sách")}>
        {!messages.length && !streamingText ? (
          <div className="chat-empty">
            <h2 className="font-medium text-ink">{t('Hỏi từ cuốn sách này')}</h2>
            <p className="mt-1 text-sm text-muted">{t('Mỗi câu trả lời dẫn về trang PDF để bạn tự kiểm tra.')}</p>
          </div>
        ) : null}
        {messages.map((message, index) => (
          <article key={message.id} className={"message " + (message.role === "user" ? "message-user" : "message-assistant")}>
            <div className="message-meta">
              <strong>{message.role === "user" ? t("Bạn") : t("Trợ lý sách")}</strong>
              {message.scope ? <span>{localizeScope(message.scope)}</span> : null}
              {message.status === "interrupted" ? <span className="text-danger">{t('Bị ngắt')}</span> : null}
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
                  title={!message.citations?.length ? t("Câu trả lời chưa có trang nguồn đã xác minh") : undefined}
                  onClick={() => void saveAnswer(message)}>
                  {annotations.some((item) => item.source === "chat_answer" && String(item.message_id) === String(message.id))
                    ? t("Đã lưu vào Ghi chú") : t("Lưu vào Ghi chú")}
                </button>
                {saveError?.id === message.id ? <span className="text-danger" role="alert">{saveError.text}</span> : null}
              </div>
            ) : null}
            {message.role === "assistant" && message.status === "interrupted"
              ? <button className="button-secondary mt-2" disabled={sending} onClick={() => retryInterrupted(message, index)}>{t('Thử lại câu hỏi')}</button>
              : null}
          </article>
        ))}
        {sending ? (
          <article className="message message-assistant" aria-live="polite">
            <div className="message-meta"><strong>{t('Trợ lý sách')}</strong><span>{chatPhase === "answering" ? t("Đang trả lời…") : chatPhase === "thinking" ? t("Đang suy nghĩ…") : t("Đang tìm trang…")}</span></div>
            <div className="message-body">{streamingText
              ? <MarkdownAnswer text={streamingText} citations={[]} citationDetails={streamingCitations} structuredCitations={book.chat_model === "claude-haiku-5-5"} labels={book.page_labels}
                  onPageChange={onPageChange} onCitation={onCitation} pending />
              : t("Đang tìm đoạn liên quan trong sách…")}</div>
          </article>
        ) : null}
        {chatError ? (
          <div className="notice-error" role="alert">
            <span>{chatError}</span>
            <button className="button-secondary" onClick={onRefreshMessages}>{t('Tải lại chat')}</button>
          </div>
        ) : null}
      </div>
      <div className="chat-compose">
        {retryError ? <div className="notice-error mb-2" role="alert">{retryError}</div> : null}
        {!mapLanguageMatches && (canSummarize || canShowProblem) ? (
          <div className="notice-warning mb-2" role="status">
            {t("Câu hỏi nhanh từ bản đồ học cần xử lý lại theo ngôn ngữ ứng dụng.")}
            <button className="button-secondary" onClick={(event) => onReprocessRequested(event.currentTarget)}>{t("Xem ước tính xử lý lại")}</button>
          </div>
        ) : null}
        {askSelection ? (
          <div className="selected-quote" ref={selectedQuoteRef} tabIndex={-1}>
            <span>{t("Đoạn đã chọn ở PDF ")}{page}: “{askSelection.slice(0, 180)}{askSelection.length > 180 ? "…" : ""}”</span>
            <button aria-label={t("Bỏ đoạn đã chọn")} onClick={onClearSelection}>{t('×')}</button>
          </div>
        ) : null}
        <div className="suggestion-list" aria-label={t("Câu hỏi nhanh")}>
          <button disabled={!ready || sending} onClick={() => void submit(t("Giải thích trang này."), { action: "explain_page" })}>{t('Giải thích trang này')}</button>
          {pageOutsideChapters ? null : <button disabled={!ready || sending || !canSummarize || !mapLanguageMatches} title={!mapLanguageMatches ? t("Câu hỏi nhanh từ bản đồ học cần xử lý lại theo ngôn ngữ ứng dụng.") : !canSummarize ? t("Tóm tắt chương chưa sẵn sàng") : undefined}
            onClick={() => void submit(t("Tóm tắt chương này."), { action: "study_map_chapter" })}>{t('Tóm tắt chương này')}</button>}
          <button disabled={!ready || sending || !canShowProblem || !mapLanguageMatches} title={!mapLanguageMatches ? t("Câu hỏi nhanh từ bản đồ học cần xử lý lại theo ngôn ngữ ứng dụng.") : !canShowProblem ? t("Tổng quan sách chưa sẵn sàng") : undefined}
            onClick={() => void submit(t("Vấn đề cốt lõi mà cuốn sách giải quyết là gì?"), { action: "study_map_problem" })}>{t('Vấn đề cốt lõi là gì?')}</button>
        </div>
        {ready && ((study.language && !mapLanguageMatches) || (book.status !== "ready" && book.status !== "completed" && (!canSummarize || !canShowProblem)))
          ? <p className="chat-prompt-note">{study.language && !mapLanguageMatches
            ? t("Câu hỏi nhanh từ bản đồ học cần xử lý lại theo ngôn ngữ ứng dụng.")
            : t("Tóm tắt và tổng quan có sau khi phân tích xong.")}</p> : null}
        {!ready ? <p className="mb-2 text-sm text-muted">{t('Chat mở sau khi sách được lập chỉ mục. Bạn vẫn có thể đọc PDF ngay.')}</p> : null}
        <div className="compose-options">
          {sending ? <div className="chat-status" role="status">
            <span>{chatPhase === "answering" ? t("Đang trả lời") : chatPhase === "thinking" ? t("Đang suy nghĩ") : t("Đang tìm trang")} · {formatNumber(elapsed)}{t(" giây")}</span>
            {chatScope ? <span>{localizeScope(chatScope)}</span> : null}
            {chatEstimate !== null ? <span>{t("Ước tính ")}{formatMoney(chatEstimate)}{chatCacheStatus ? " · " + t(chatCacheStatus === "uncached" ? "Không dùng cache" : chatCacheStatus) : ""}</span> : null}
            <button className="button-secondary" onClick={onStop}>{t('Dừng')}</button>
          </div> : null}
        </div>
        <div className="compose-row">
          <label className="sr-only" htmlFor="chat-input">{t('Câu hỏi về sách')}</label>
          <textarea id="chat-input" ref={chatInputRef} value={draft} disabled={!ready || sending}
            placeholder={ready ? t("Hỏi về sách…") : t("Đang chuẩn bị chat…")}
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
            <span>{t("Think deeper")}</span>
          </label>
          <button className="button-primary" disabled={!ready || sending || !draft.trim()} onClick={() => void submit()}>{t('Gửi')}</button>
        </div>
        <p className="compose-hint">{t('Enter gửi · Shift+Enter xuống dòng · Trích dẫn dùng số trang PDF gốc.')}</p>
      </div>
    </div>
  );
}
