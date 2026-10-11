import { formatMoney, formatNumber, languageName, localizeScope, t } from "../locale";
import type { AppLanguage } from "../locale";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import * as Tabs from "@radix-ui/react-tabs";
import type { RefObject } from "react";
import type { Annotation, AnnotationColor, Book, BookQuestion, Chapter, ChatMessage, CitationDetail, Claim, PracticeItem, QuizAttempt, QuizQuestion, StudyMap, StudyTab } from "../types";
import NotesView from "./NotesView";
import MarkdownAnswer from "./MarkdownAnswer";
import QuizView from "./QuizView";
import RecallView from "./RecallView";
import PracticeView from "./PracticeView";
import BookQuestionsView from "./BookQuestionsView";

interface StudyPanelProps {
  book: Book;
  study: StudyMap;
  messages: ChatMessage[];
  annotations: Annotation[];
  streamingText: string;
  streamingCitations: CitationDetail[];
  sending: boolean;
  chatPhase: "finding_pages" | "thinking" | "answering";
  chatScope: string;
  chatEstimate: number | null;
  chatCacheStatus: string;
  chatError: string;
  page: number;
  tab: StudyTab;
  askSelection: string;
  chatInputRef: RefObject<HTMLTextAreaElement | null>;
  onTabChange: (tab: StudyTab) => void;
  onPageChange: (page: number) => void;
  onCitation: (citation: CitationDetail) => void;
  appLanguage: AppLanguage;
  onReprocessRequested: () => void;
  onSend: (text: string, options?: { selection?: string; action?: string; page?: number; think_deeper?: boolean }) => Promise<void>;
  onRetryMessage: (assistantId: string | number, thinkDeeper: boolean) => Promise<void>;
  onStop: () => void;
  onRetryChapter: (index: number) => void;
  onRefreshMessages: () => void;
  onClearSelection: () => void;
  onSaveMessage: (message: ChatMessage) => Promise<void>;
  onSaveQuizAttempt: (question: QuizQuestion, attempt: QuizAttempt) => Promise<void>;
  onSaveBookQuestionAttempt: (question: BookQuestion, attempt: QuizAttempt) => Promise<void>;
  onOpenAnnotation: (annotation: Annotation) => void;
  onUpdateAnnotation: (id: string | number, update: { color?: AnnotationColor; note_body?: string | null }) => Promise<void>;
  onDeleteAnnotation: (id: string | number) => Promise<void>;
}

function citationLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

function CitationButtons({ pages, labels, onPageChange }: {
  pages: number[];
  labels?: Record<string, string>;
  onPageChange: (page: number) => void;
}) {
  return (
    <span className="citation-list">
      {[...new Set(pages)].map((page) => (
        <button key={page} className="citation-chip" onClick={() => onPageChange(page)}
          title={t("Mở trang PDF ") + page}>{citationLabel(page, labels)}</button>
      ))}
    </span>
  );
}

function CitedText({ text, citations, unverifiedCitations = [], labels, onPageChange }: {
  text: string;
  citations: number[];
  unverifiedCitations?: number[];
  labels?: Record<string, string>;
  onPageChange: (page: number) => void;
}) {
  const parts = text.split(/(\[p\.\d+\])/g);
  const inline = new Set<number>();
  const verified = new Set(citations);
  const unverified = new Set(unverifiedCitations);
  return (
    <>
      {parts.map((part, index) => {
        const match = /^\[p\.(\d+)\]$/.exec(part);
        if (!match) return <span key={index}>{part}</span>;
        const page = Number(match[1]);
        inline.add(page);
        return verified.has(page)
          ? <button key={index} className="citation-chip" onClick={() => onPageChange(page)}>{citationLabel(page, labels)}</button>
          : <span key={index} className="unverified-citation" title={t("Dẫn nguồn chưa xác minh")}>[PDF {page} · {t("Chưa xác minh")}]</span>;
      })}
      {citations.some((page) => !inline.has(page))
        ? <CitationButtons pages={citations.filter((page) => !inline.has(page))} labels={labels} onPageChange={onPageChange} />
        : null}
      {[...unverified].filter((page) => !inline.has(page) && !verified.has(page)).map((page) => (
        <span key={page} className="unverified-citation">[PDF {page} · {t("Chưa xác minh")}]</span>
      ))}
    </>
  );
}

function ClaimBlock({ value, labels, onPageChange }: {
  value?: Claim | string | null;
  labels?: Record<string, string>;
  onPageChange: (page: number) => void;
}) {
  if (!value) return <p className="text-muted">{t('Chưa có kết quả.')}</p>;
  if (typeof value === "string") return <p>{value} <span className="unverified-citation">{t('Chưa có dẫn nguồn')}</span></p>;
  return <p><CitedText text={value.text} citations={value.citations ?? []}
    unverifiedCitations={value.unverified_citations ?? []} labels={labels} onPageChange={onPageChange} /></p>;
}

function chapterMethod(method?: string): string {
  const names: Record<string, string> = {
    outline: t("Mục lục PDF"),
    toc: t("Trang mục lục"),
    toc_page: t("Trang mục lục"),
    headings: t("Tiêu đề trong sách"),
    markdown: t("Tiêu đề trong sách"),
    windows: t("Nhóm trang"),
    window: t("Nhóm trang"),
  };
  return method ? names[method] ?? method : t("Chưa xác định");
}

function chapterStatus(status: string): string {
  const names: Record<string, string> = {
    ready: t("Hoàn tất"),
    completed: t("Hoàn tất"),
    pending: t("Đang chờ"),
    processing: t("Đang phân tích"),
    running: t("Đang phân tích"),
    paused: t("Đã tạm dừng"),
    error: t("Có lỗi"),
    failed: t("Có lỗi"),
  };
  return names[status] ?? status;
}

function ChatView({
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
}: Pick<StudyPanelProps, "book" | "study" | "messages" | "annotations" | "streamingText" | "streamingCitations" | "sending" | "chatPhase" | "chatScope" | "chatEstimate" | "chatCacheStatus" | "chatError" | "page" | "askSelection" | "chatInputRef" | "appLanguage" | "onReprocessRequested" | "onPageChange" | "onCitation" | "onSend" | "onRetryMessage" | "onStop" | "onRefreshMessages" | "onClearSelection" | "onSaveMessage">) {
  const [draft, setDraft] = useState("");
  const [thinkDeeper, setThinkDeeper] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [retryError, setRetryError] = useState("");
  const [saveError, setSaveError] = useState<{ id: string | number; text: string } | null>(null);
  const [savingMessageId, setSavingMessageId] = useState<string | number | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const previousBook = useRef("");
  const ready = book.chat_ready ?? ["ready", "completed", "summarizing"].includes(book.status);
  const chapter = study.chapters.find((item) => page >= item.page_start && page <= item.page_end);
  const canSummarize = Boolean(chapter?.summary);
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
    if (askSelection) chatInputRef.current?.focus();
  }, [askSelection, chatInputRef]);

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
        aria-label={t("Lịch sử chat của sách")}>
        {!messages.length && !streamingText ? (
          <div className="chat-empty">
            <h3 className="font-medium text-ink">{t('Hỏi từ cuốn sách này')}</h3>
            <p className="mt-1 text-sm text-muted">{t('Mỗi câu trả lời dẫn về trang PDF để bạn tự kiểm tra.')}</p>
          </div>
        ) : null}
        {messages.map((message, index) => (
          <article key={message.id} className={"message " + (message.role === "user" ? "message-user" : "message-assistant")}>
            <div className="message-meta">
              <strong>{message.role === "user" ? t("Bạn") : t("Trợ lý sách")}</strong>
              {message.model_id ? <span>{message.model_id}</span> : null}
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
            <button className="button-secondary" onClick={onReprocessRequested}>{t("Xem ước tính xử lý lại")}</button>
          </div>
        ) : null}
        {askSelection ? (
          <div className="selected-quote">
            <span>{t("Đoạn đã chọn ở PDF ")}{page}: “{askSelection.slice(0, 180)}{askSelection.length > 180 ? "…" : ""}”</span>
            <button aria-label={t("Bỏ đoạn đã chọn")} onClick={onClearSelection}>{t('×')}</button>
          </div>
        ) : null}
        <div className="suggestion-list" aria-label={t("Câu hỏi nhanh")}>
          <button disabled={!ready || sending} onClick={() => void submit(t("Giải thích trang này."), { action: "explain_page" })}>{t('Giải thích trang này')}</button>
          <button disabled={!ready || sending || !canSummarize || !mapLanguageMatches} title={!mapLanguageMatches ? t("Câu hỏi nhanh từ bản đồ học cần xử lý lại theo ngôn ngữ ứng dụng.") : !canSummarize ? t("Tóm tắt chương chưa sẵn sàng") : undefined}
            onClick={() => void submit(t("Tóm tắt chương này."), { action: "study_map_chapter" })}>{t('Tóm tắt chương này')}</button>
          <button disabled={!ready || sending || !canShowProblem || !mapLanguageMatches} title={!mapLanguageMatches ? t("Câu hỏi nhanh từ bản đồ học cần xử lý lại theo ngôn ngữ ứng dụng.") : !canShowProblem ? t("Tổng quan sách chưa sẵn sàng") : undefined}
            onClick={() => void submit(t("Vấn đề cốt lõi mà cuốn sách giải quyết là gì?"), { action: "study_map_problem" })}>{t('Vấn đề cốt lõi là gì?')}</button>
        </div>
        {!ready ? <p className="mb-2 text-sm text-muted">{t('Chat mở sau khi sách được lập chỉ mục. Bạn vẫn có thể đọc PDF ngay.')}</p> : null}
        <div className="compose-options">
          <label className="think-toggle"><input type="checkbox" checked={thinkDeeper} disabled={sending}
            onChange={(event) => setThinkDeeper(event.target.checked)} /> {t("Think deeper")}</label>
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
          <button className="button-primary" disabled={!ready || sending || !draft.trim()} onClick={() => void submit()}>{t('Gửi')}</button>
        </div>
        <p className="mt-1 text-xs text-muted">{t('Enter gửi · Shift+Enter xuống dòng · Trích dẫn dùng số trang PDF gốc.')}</p>
      </div>
    </div>
  );
}

export default function StudyPanel({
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
  tab,
  askSelection,
  chatInputRef,
  onTabChange,
  onPageChange,
  onCitation,
  appLanguage,
  onReprocessRequested,
  onSend,
  onRetryMessage,
  onStop,
  onRetryChapter,
  onRefreshMessages,
  onClearSelection,
  onSaveMessage,
  onSaveQuizAttempt,
  onSaveBookQuestionAttempt,
  onOpenAnnotation,
  onUpdateAnnotation,
  onDeleteAnnotation,
}: StudyPanelProps) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const [quizChapter, setQuizChapter] = useState<number | null>(null);
  const [bookQuestionsChapter, setBookQuestionsChapter] = useState<number | null>(null);
  const [recallChapter, setRecallChapter] = useState<number | null>(null);
  const [recallDraftOpen, setRecallDraftOpen] = useState(false);
  const [practiceVersion, setPracticeVersion] = useState(0);
  const [focusQuestionId, setFocusQuestionId] = useState<number | null>(null);
  const [focusBookQuestionId, setFocusBookQuestionId] = useState<number | null>(null);
  const onPractised = useCallback(() => setPracticeVersion((value) => value + 1), []);
  const onRecallDraftChange = useCallback((open: boolean) => setRecallDraftOpen(open), []);
  const openPracticeItem = (item: PracticeItem): void => {
    setExpanded(item.chapter_idx);
    onTabChange("chapters");
    if (item.kind === "question") {
      setRecallChapter(null);
      setRecallDraftOpen(false);
      setBookQuestionsChapter(null);
      setQuizChapter(item.chapter_idx);
      setFocusQuestionId(item.question_id);
      setFocusBookQuestionId(null);
    } else if (item.kind === "book_question") {
      setRecallChapter(null);
      setRecallDraftOpen(false);
      setQuizChapter(null);
      setFocusQuestionId(null);
      setBookQuestionsChapter(item.chapter_idx);
      setFocusBookQuestionId(item.question_id);
    } else {
      setQuizChapter(null);
      setFocusQuestionId(null);
      setBookQuestionsChapter(null);
      setFocusBookQuestionId(null);
      setRecallChapter(item.chapter_idx);
      setRecallDraftOpen(true);
    }
  };
  const [termQuery, setTermQuery] = useState("");
  const [openTerm, setOpenTerm] = useState<string | null>(null);
  const currentChapter = study.chapters.find((chapter) => page >= chapter.page_start && page <= chapter.page_end);
  useEffect(() => {
    if (currentChapter) setExpanded(currentChapter.idx);
  }, [currentChapter?.idx]);
  useEffect(() => { setQuizChapter(null); setBookQuestionsChapter(null); setRecallChapter(null); setRecallDraftOpen(false); }, [book.id]);
  const [showIndexOnly, setShowIndexOnly] = useState(false);
  // Back-of-book index entries far outnumber defined terms; listing them first
  // would bury the definitions. A search still covers every entry.
  const { terms, hiddenIndexOnly } = useMemo(() => {
    const query = termQuery.toLocaleLowerCase();
    const matching = study.glossary.filter((term) => term.term.toLocaleLowerCase().includes(query));
    const defined = matching.filter((term) => term.definition);
    const indexOnly = matching.filter((term) => !term.definition);
    const showAll = showIndexOnly || query.length > 0;
    return { terms: showAll ? [...defined, ...indexOnly] : defined, hiddenIndexOnly: showAll ? 0 : indexOnly.length };
  }, [study.glossary, termQuery, showIndexOnly]);
  const indexOnlyCount = useMemo(() => study.glossary.filter((term) => !term.definition).length, [study.glossary]);

  return (
    <section className="study-pane" aria-label={t("Học cùng sách")}>
      <Tabs.Root value={tab} onValueChange={(value) => onTabChange(value as StudyTab)} className="study-tabs">
        <Tabs.List className="tab-list" aria-label={t("Nội dung học")}>
          <Tabs.Trigger value="chat">{t("Chat")}</Tabs.Trigger>
          <Tabs.Trigger value="overview">{t('Tổng quan')}</Tabs.Trigger>
          <Tabs.Trigger value="chapters">{t('Chương')}</Tabs.Trigger>
          <Tabs.Trigger value="terms">{t('Thuật ngữ')}</Tabs.Trigger>
          <Tabs.Trigger value="notes">{t('Ghi chú')}</Tabs.Trigger>
          <Tabs.Trigger value="practice">{t('Cần luyện lại')}</Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="chat" className="tab-content chat-tab">
          <ChatView book={book} study={study} messages={messages} annotations={annotations} streamingText={streamingText} sending={sending}
            streamingCitations={streamingCitations} chatScope={chatScope} chatEstimate={chatEstimate} chatCacheStatus={chatCacheStatus} onCitation={onCitation}
            chatPhase={chatPhase} onRetryMessage={onRetryMessage} onStop={onStop}
            chatError={chatError} page={page} askSelection={askSelection} chatInputRef={chatInputRef}
            appLanguage={appLanguage} onReprocessRequested={onReprocessRequested}
            onPageChange={onPageChange} onSend={onSend} onRefreshMessages={onRefreshMessages}
            onClearSelection={onClearSelection} onSaveMessage={onSaveMessage} />
        </Tabs.Content>
        <Tabs.Content value="overview" className="tab-content study-scroll">
          <div className="study-language">{t("Ngôn ngữ bản đồ học: ")}{languageName(study.language)}
            {study.language !== appLanguage ? <button className="button-secondary" onClick={onReprocessRequested}>{t('Xem ước tính xử lý lại')}</button> : null}
          </div>
          <div className="study-section-heading">
            <h2>{t('Tổng quan cuốn sách')}</h2>
            <p>{t('Nhận xét đang được tạo dần. Hãy mở trang nguồn để kiểm tra.')}</p>
          </div>
          {study.overview?.status === "error" || study.overview?.status === "failed"
            ? <div className="notice-error">{t('Tổng quan chưa xử lý được. Dùng Tiếp tục ở đầu trang để thử lại.')}</div>
            : null}
          <div className="overview-section">
            <h3>{t('Chủ đề')}</h3>
            <ClaimBlock value={study.overview?.topic} labels={book.page_labels} onPageChange={onPageChange} />
          </div>
          <div className="overview-section">
            <h3>{t('Vấn đề cốt lõi')}</h3>
            <ClaimBlock value={study.overview?.central_problem} labels={book.page_labels} onPageChange={onPageChange} />
          </div>
          <div className="overview-section">
            <h3>{t('Luận điểm chính')}</h3>
            <ClaimBlock value={study.overview?.thesis} labels={book.page_labels} onPageChange={onPageChange} />
          </div>
          <div className="overview-section">
            <h3>{t('Ý chính')}</h3>
            {study.overview?.key_ideas?.length
              ? <ol className="claim-list">{study.overview.key_ideas.map((idea, index) => (
                  <li key={index}><CitedText text={idea.text} citations={idea.citations ?? []}
                    unverifiedCitations={idea.unverified_citations ?? []} labels={book.page_labels} onPageChange={onPageChange} /></li>
                ))}</ol>
              : <p className="text-muted">{t('Các ý chính sẽ xuất hiện khi phân tích xong.')}</p>}
          </div>
        </Tabs.Content>
        <Tabs.Content value="chapters" className="tab-content study-scroll">
          <div className="study-language">{t("Ngôn ngữ bản đồ học: ")}{languageName(study.language)}
            {study.language !== appLanguage ? <button className="button-secondary" onClick={onReprocessRequested}>{t('Xem ước tính xử lý lại')}</button> : null}
          </div>
          <div className="study-section-heading">
            <h2>{t('Chương')}</h2>
            <p>{currentChapter ? <span className="chapter-location-hint">{t("Bạn đang ở ") + currentChapter.title + "."}</span> : t("Cấu trúc sách sẽ hiện dần.")} {t("Nhấp số trang để đối chiếu.")}</p>
          </div>
          {study.chapters.length ? study.chapters.map((chapter: Chapter) => (
            <section key={chapter.idx} className={"chapter-section " + (currentChapter?.idx === chapter.idx ? "chapter-current" : "")}>
              <button className="chapter-heading" aria-expanded={expanded === chapter.idx} onClick={() => setExpanded(expanded === chapter.idx ? null : chapter.idx)}>
                <span>
                  <strong>{chapter.title}</strong>
                  <small>PDF {chapter.page_start}–{chapter.page_end} · {chapterMethod(chapter.method)}</small>
                </span>
                <span className="chapter-status">{chapterStatus(chapter.status)}</span>
              </button>
              {expanded === chapter.idx ? (
                <div className="chapter-body">
                  <button className="citation-chip" onClick={() => onPageChange(chapter.page_start)}>{t('Mở đầu chương')}</button>
                  <button className="button-secondary chapter-quiz-toggle" aria-expanded={quizChapter === chapter.idx}
                    onClick={() => { setQuizChapter(quizChapter === chapter.idx ? null : chapter.idx); setBookQuestionsChapter(null); setRecallChapter(null); setRecallDraftOpen(false); setFocusQuestionId(null); setFocusBookQuestionId(null); }}>{t("Kiểm tra mức hiểu")}</button>
                  <BookQuestionsView key={book.id + ":book:" + chapter.idx} book={book} chapter={chapter}
                    annotations={annotations} open={bookQuestionsChapter === chapter.idx} focusQuestionId={focusBookQuestionId}
                    onToggle={() => { setBookQuestionsChapter(bookQuestionsChapter === chapter.idx ? null : chapter.idx);
                      setQuizChapter(null); setRecallChapter(null); setRecallDraftOpen(false); setFocusBookQuestionId(null); }}
                    onPageChange={onPageChange} onCitation={onCitation} onSaveAttempt={onSaveBookQuestionAttempt} onPractised={onPractised} />
                  {chapter.status === "ready" && chapter.summary && chapter.key_points?.some((point) => point.citation_status === "verified" && point.citations?.length) && study.language === appLanguage
                    ? <button className="button-secondary chapter-quiz-toggle" aria-expanded={recallChapter === chapter.idx}
                      onClick={() => { const opening = recallChapter !== chapter.idx; setRecallChapter(opening ? chapter.idx : null); setRecallDraftOpen(opening); setQuizChapter(null); setBookQuestionsChapter(null); }}>
                      {t("Nhớ lại tự do")}
                    </button>
                    : chapter.status === "ready" && chapter.summary && (!chapter.key_points?.some((point) => point.citation_status === "verified" && point.citations?.length) || study.language !== appLanguage)
                      ? <p className="mt-3 text-muted">{t("Chương này cần xử lý lại hoặc chưa có điểm chính với trang nguồn để nhớ lại tự do.")}
                        <button className="button-subtle" onClick={onReprocessRequested}>{t("Xem ước tính xử lý lại")}</button></p> : null}
                  {["failed", "error"].includes(chapter.status) ? (
                    <p className="mt-3">{t('Chương này gặp lỗi.')}<button className="button-secondary" onClick={() => onRetryChapter(chapter.idx)}>{t('Thử lại chương')}</button></p>
                  ) : null}
                  {chapter.summary && !(recallChapter === chapter.idx && recallDraftOpen) ? <div className="mt-4"><h3>{t('Tóm tắt')}</h3><ClaimBlock value={chapter.summary} labels={book.page_labels} onPageChange={onPageChange} /></div> : null}
                  {chapter.key_points?.length && !(recallChapter === chapter.idx && recallDraftOpen) ? <div className="mt-4"><h3>{t('Điểm chính')}</h3><ul className="claim-list">{chapter.key_points.map((point, index) => (
                    <li key={index}><CitedText text={point.text} citations={point.citations ?? []}
                      unverifiedCitations={point.unverified_citations ?? []} labels={book.page_labels} onPageChange={onPageChange} /></li>
                  ))}</ul></div> : null}
                  {chapter.terms?.length && !(recallChapter === chapter.idx && recallDraftOpen) ? <div className="mt-4"><h3>{t('Thuật ngữ')}</h3><ul className="claim-list">{chapter.terms.map((term) => (
                    <li key={term.term}><strong>{term.term}</strong> — {term.definition} <button className="citation-chip" onClick={() => onPageChange(term.page)}>{citationLabel(term.page, book.page_labels)}</button></li>
                  ))}</ul></div> : null}
                  {!chapter.summary && !["failed", "error"].includes(chapter.status)
                    ? <p className="mt-3 text-muted">{t('Tóm tắt sẽ xuất hiện sau khi phân tích chương này.')}</p> : null}
                  {quizChapter === chapter.idx ? <QuizView key={book.id + ":" + chapter.idx} book={book} chapter={chapter}
                    appLanguage={appLanguage} annotations={annotations} onCitation={onCitation} onSaveAttempt={onSaveQuizAttempt}
                    onPractised={onPractised} focusQuestionId={focusQuestionId} /> : null}
                  {recallChapter === chapter.idx ? <RecallView key={book.id + ":" + chapter.idx} book={book} chapter={chapter}
                    appLanguage={appLanguage} onPageChange={onPageChange} onDraftChange={onRecallDraftChange} onPractised={onPractised} /> : null}
                </div>
              ) : null}
            </section>
          )) : <p className="p-5 text-muted">{t('Chưa có ranh giới chương. Bạn có thể đọc PDF trong lúc chờ.')}</p>}
        </Tabs.Content>
        <Tabs.Content value="terms" className="tab-content study-scroll">
          <div className="study-section-heading">
            <h2>{t('Thuật ngữ')}</h2>
            <p>{t('Tìm khái niệm và mở trang gốc của định nghĩa.')}</p>
          </div>
          <label className="field-label block px-5 pb-3">{t('Tìm thuật ngữ')}<input type="search" value={termQuery} onChange={(event) => setTermQuery(event.target.value)} placeholder={t("Nhập từ cần tìm")} />
          </label>
          {terms.length ? <div className="term-list">{terms.map((term) => (
            <section key={term.term} className="term-row">
              <button aria-expanded={openTerm === term.term} onClick={() => setOpenTerm(openTerm === term.term ? null : term.term)}>
                <strong>{term.term}</strong>
                <span className="text-sm text-muted">{citationLabel(term.page, book.page_labels)}</span>
              </button>
              {openTerm === term.term ? (
                <div className="term-definition">
                  <p>{term.definition || t("Chưa tìm được định nghĩa trong các trang đã chọn.")}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <CitationButtons pages={[term.page, ...(term.also_pages ?? [])]} labels={book.page_labels} onPageChange={onPageChange} />
                  </div>
                </div>
              ) : null}
            </section>
          ))}</div> : <p className="p-5 text-muted">{termQuery ? t("Không có thuật ngữ khớp.") : hiddenIndexOnly ? t("Chưa có thuật ngữ nào có định nghĩa.") : t("Thuật ngữ sẽ xuất hiện khi các chương được phân tích.")}</p>}
          {indexOnlyCount && !termQuery ? (
            <div className="px-5 py-4">
              <button className="button-subtle" aria-pressed={showIndexOnly} onClick={() => setShowIndexOnly((value) => !value)}>
                {showIndexOnly
                  ? t("Ẩn ") + formatNumber(indexOnlyCount) + t(" mục chỉ có trong index")
                  : t("Hiện thêm ") + formatNumber(hiddenIndexOnly) + t(" mục chỉ có trong index (chưa có định nghĩa)")}
              </button>
            </div>
          ) : null}
        </Tabs.Content>
        <Tabs.Content value="notes" className="tab-content">
          <NotesView book={book} chapters={study.chapters} annotations={annotations}
            onOpen={onOpenAnnotation} onUpdate={onUpdateAnnotation} onDelete={onDeleteAnnotation} />
        </Tabs.Content>
        <Tabs.Content value="practice" className="tab-content study-scroll">
          <PracticeView book={book} refreshToken={practiceVersion} onOpen={openPracticeItem} />
        </Tabs.Content>
      </Tabs.Root>
    </section>
  );
}
