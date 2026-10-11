import { formatMoney, formatNumber, localizeServerText, normalizeLanguage, setLanguage, t, useLanguage } from "./locale";
import { useCallback, useEffect, useRef, useState } from "react";
import * as Toast from "@radix-ui/react-toast";
import { api, streamChat, streamRetry } from "./api";
import type { Annotation, AnnotationColor, Book, ChatMessage, CitationDetail, ModelsResponse, NewAnnotation, QuizAttempt, QuizQuestion, Settings, StudyMap, StudyTab } from "./types";
import AddBookDialog from "./components/AddBookDialog";
import DialogShell from "./components/DialogShell";
import EditPagesDialog from "./components/EditPagesDialog";
import ModelMenu from "./components/ModelMenu";
import PdfReader from "./components/PdfReader";
import SettingsDialog from "./components/SettingsDialog";
import StudyPanel from "./components/StudyPanel";
import bookKeeperBadge from "./assets/brand/book-keeper-badge.svg?no-inline";

const emptyStudy: StudyMap = { chapters: [], glossary: [] };

function bookFromHash(): string | null {
  const match = /^#\/book\/([^/]+)$/.exec(window.location.hash);
  return match ? decodeURIComponent(match[1]) : null;
}

function statusText(book: Book): string {
  const names: Record<string, string> = {
    ready: t("Sẵn sàng"),
    completed: t("Sẵn sàng"),
    processing: t("Đang phân tích"),
    indexing: t("Đang lập chỉ mục"),
    parsing: t("Đang đọc PDF"),
    summarizing: t("Đang tạo bản đồ học"),
    paused: t("Tạm dừng · Tiếp tục"),
    error: t("Có lỗi · Thử lại"),
    failed: t("Có lỗi · Thử lại"),
    partial: t("Một phần hoàn tất · Tiếp tục"),
    needs_page_check: t("Cần rà trang"),
  };
  return names[book.status] ?? book.status;
}

function Library({
  books,
  loading,
  error,
  onAdd,
  onOpen,
  onRemove,
  onRetry,
}: {
  books: Book[];
  loading: boolean;
  error: string;
  onAdd: () => void;
  onOpen: (id: string) => void;
  onRemove: (book: Book) => void;
  onRetry: () => void;
}) {
  return (
    <main className="library-page">
      <header className="library-header">
        <div>
          <h1 className="library-brand"><img src={bookKeeperBadge} alt="" aria-hidden="true" /><span>Book Keeper</span></h1>
          <p className="mt-1 text-muted">{t('Đọc PDF và đối chiếu từng nhận xét với trang gốc.')}</p>
        </div>
        <button className="button-primary" onClick={onAdd}>{t('+ Thêm sách')}</button>
      </header>
      {error ? (
        <div className="notice-error mt-6" role="alert">
          <span>{error}</span>
          <button className="button-secondary" onClick={onRetry}>{t('Thử lại')}</button>
        </div>
      ) : null}
      {loading ? <p className="library-loading" role="status">{t('Đang tải thư viện…')}</p> : null}
      {!loading && !books.length && !error ? (
        <div className="library-empty">
          <h2 className="text-lg font-medium text-ink">{t('Chưa có sách')}</h2>
          <p className="mt-2 text-muted">{t('Thêm một PDF có lớp chữ hoặc thả tệp vào cửa sổ này để bắt đầu.')}</p>
          <button className="button-primary mt-5" onClick={onAdd}>{t('Chọn PDF')}</button>
        </div>
      ) : null}
      {books.length ? (
        <section className="library-list" aria-label={t("Sách đã thêm")}>
          {books.map((book) => (
            <article className="book-row" key={book.id}>
              <div className="min-w-0">
                <h2 className="truncate font-medium text-ink">{book.title}</h2>
                <p className="mt-1 text-sm text-muted">{formatNumber(book.page_count)}{t(" trang · ")}{statusText(book)}
                  {typeof book.cost_usd === "number" ? t(" · Chi phí đã ghi $") + formatMoney(book.cost_usd).slice(1) : ""}
                </p>
                {book.warning ? <p className="mt-2 text-sm text-danger">{localizeServerText(book.warning, t("Có lỗi khi xử lý sách."))}</p> : null}
                {book.status !== "ready" && book.status !== "completed" && typeof book.progress === "number"
                  ? <div className="book-progress" aria-label={t("Tiến độ ") + Math.round(book.progress) + "%"}><span style={{ width: Math.max(0, Math.min(100, book.progress)) + "%" }} /></div>
                  : null}
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <button className="button-subtle notes-delete" onClick={() => onRemove(book)} aria-label={t("Xoá ") + book.title + t(" khỏi thư viện")}>{t('Xoá')}</button>
                <button className="button-secondary" onClick={() => onOpen(book.id)}>
                  {["processing", "parsing", "indexing", "summarizing"].includes(book.status) ? t("Đọc ngay") : t("Tiếp tục")}
                </button>
              </div>
            </article>
          ))}
        </section>
      ) : null}
      <p className="library-drop-hint">{t('Bạn cũng có thể thả một tệp PDF vào cửa sổ này.')}</p>
    </main>
  );
}

export default function App() {
  useLanguage();
  const [routeBookId, setRouteBookId] = useState<string | null>(bookFromHash);
  const [books, setBooks] = useState<Book[]>([]);
  const [removeTarget, setRemoveTarget] = useState<Book | null>(null);
  const [removing, setRemoving] = useState(false);
  const [models, setModels] = useState<ModelsResponse>({ models: [], default_ingest_model: "", default_chat_model: "" });
  const [settings, setSettings] = useState<Settings | null>(null);
  const [libraryLoading, setLibraryLoading] = useState(true);
  const [libraryError, setLibraryError] = useState("");
  const [book, setBook] = useState<Book | null>(null);
  const [study, setStudy] = useState<StudyMap>(emptyStudy);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [annotations, setAnnotations] = useState<Annotation[]>([]);
  const [annotationFocus, setAnnotationFocus] = useState<{ id: string | number; page: number; nonce: number } | null>(null);
  const [citationFocus, setCitationFocus] = useState<{ citation: CitationDetail; nonce: number } | null>(null);
  const [workspaceLoading, setWorkspaceLoading] = useState(false);
  const [workspaceError, setWorkspaceError] = useState("");
  const [page, setPage] = useState(1);
  const [tab, setTab] = useState<StudyTab>("chat");
  const [split, setSplit] = useState(56);
  const [preferencesBookId, setPreferencesBookId] = useState<string | null>(null);
  const [mobilePane, setMobilePane] = useState<"reader" | "study">("reader");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [editPagesOpen, setEditPagesOpen] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [toastMessage, setToastMessage] = useState("");
  const [streamingText, setStreamingText] = useState("");
  const [streamingCitations, setStreamingCitations] = useState<CitationDetail[]>([]);
  const [sending, setSending] = useState(false);
  const [chatPhase, setChatPhase] = useState<"finding_pages" | "thinking" | "answering">("finding_pages");
  const [chatScope, setChatScope] = useState("");
  const [chatEstimate, setChatEstimate] = useState<number | null>(null);
  const [chatCacheStatus, setChatCacheStatus] = useState("");
  const [chatError, setChatError] = useState("");
  const [askSelection, setAskSelection] = useState("");
  const [deconstructEntry, setDeconstructEntry] = useState<{ bookId: string; chapterIdx: number; page: number; text: string; nonce: number } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const chatInputRef = useRef<HTMLTextAreaElement>(null);
  const splitContainerRef = useRef<HTMLDivElement>(null);
  const pageSaveRef = useRef<{ bookId: string; pending: number | null; running: boolean } | null>(null);
  const chatAbortRef = useRef<AbortController | null>(null);
  const activeIdRef = useRef(routeBookId);
  activeIdRef.current = routeBookId;

  const notify = useCallback((message: string) => setToastMessage(message), []);
  const navigate = useCallback((id: string | null) => {
    window.location.hash = id ? "/book/" + encodeURIComponent(id) : "/";
    setRouteBookId(id);
  }, []);
  const refreshLibrary = useCallback(async () => {
    setLibraryLoading(true);
    setLibraryError("");
    try {
      setBooks(await api.books());
    } catch (reason) {
      setLibraryError(reason instanceof Error ? reason.message : t("Không tải được thư viện."));
    } finally {
      setLibraryLoading(false);
    }
  }, []);
  const removeBook = async (): Promise<void> => {
    if (!removeTarget) return;
    setRemoving(true);
    try {
      await api.deleteBook(removeTarget.id);
      notify(t("Đã xoá \u201c") + removeTarget.title + t("\u201d khỏi thư viện."));
      setRemoveTarget(null);
      await refreshLibrary();
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : t("Không xoá được sách."));
    } finally {
      setRemoving(false);
    }
  };
  const refreshWorkspace = useCallback(async (id: string, includeMessages = false) => {
    const [freshBook, freshStudy, freshMessages, freshAnnotations] = await Promise.all([
      api.book(id),
      api.study(id),
      includeMessages ? api.messages(id) : Promise.resolve(null),
      api.annotations(id),
    ]);
    if (activeIdRef.current !== id) return freshBook;
    setBook(freshBook);
    setStudy(freshStudy);
    if (freshMessages) setMessages(freshMessages);
    setAnnotations(freshAnnotations);
    return freshBook;
  }, []);

  useEffect(() => {
    const onHashChange = (): void => setRouteBookId(bookFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    void refreshLibrary();
    api.models().then(setModels).catch((reason: unknown) => notify(reason instanceof Error ? reason.message : t("Không tải được danh sách model.")));
    api.settings().then((fresh) => { setLanguage(fresh.app_language); setSettings(fresh); }).catch(() => {});
  }, [refreshLibrary, notify]);

  useEffect(() => {
    if (!routeBookId) {
      setPreferencesBookId(null);
      setBook(null);
      setStudy(emptyStudy);
      setMessages([]);
      setAnnotations([]);
      setAnnotationFocus(null);
      setCitationFocus(null);
      return;
    }
    let active = true;
    setWorkspaceLoading(true);
    setWorkspaceError("");
    Promise.all([api.book(routeBookId), api.study(routeBookId), api.messages(routeBookId), api.annotations(routeBookId)])
      .then(([freshBook, freshStudy, freshMessages, freshAnnotations]) => {
        if (!active) return;
        setBook(freshBook);
        setStudy(freshStudy);
        setMessages(freshMessages);
        setAnnotations(freshAnnotations);
        setAnnotationFocus(null);
        setCitationFocus(null);
        setPage(Math.max(1, Math.min(freshBook.page_count, freshBook.last_page || 1)));
        const savedTab = localStorage.getItem("book-study:tab:" + routeBookId);
        setTab(savedTab === "overview" || savedTab === "chapters" || savedTab === "terms" || savedTab === "notes" ? savedTab : "chat");
        const savedSplit = Number(localStorage.getItem("book-study:split:" + routeBookId));
        setSplit(Number.isFinite(savedSplit) && savedSplit >= 35 && savedSplit <= 75 ? savedSplit : 56);
        setPreferencesBookId(routeBookId);
      })
      .catch((reason: unknown) => {
        if (active) setWorkspaceError(reason instanceof Error ? reason.message : t("Không mở được sách."));
      })
      .finally(() => {
        if (active) setWorkspaceLoading(false);
      });
    return () => { active = false; };
  }, [routeBookId]);

  useEffect(() => () => chatAbortRef.current?.abort(), [routeBookId]);

  useEffect(() => {
    if (!book || !routeBookId || ["ready", "completed"].includes(book.status)) return;
    const timer = window.setInterval(() => {
      void refreshWorkspace(routeBookId).catch(() => {});
    }, 4000);
    return () => window.clearInterval(timer);
  }, [book?.status, book?.id, routeBookId, refreshWorkspace]);

  useEffect(() => {
    if (!routeBookId || preferencesBookId !== routeBookId) return;
    localStorage.setItem("book-study:tab:" + routeBookId, tab);
  }, [routeBookId, preferencesBookId, tab]);
  useEffect(() => {
    if (!routeBookId || preferencesBookId !== routeBookId) return;
    localStorage.setItem("book-study:split:" + routeBookId, String(split));
  }, [routeBookId, preferencesBookId, split]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key !== "/" || !routeBookId) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true']")) return;
      event.preventDefault();
      setTab("chat");
      setMobilePane("study");
      window.setTimeout(() => chatInputRef.current?.focus(), 0);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [routeBookId]);

  useEffect(() => {
    const onDragOver = (event: DragEvent): void => {
      if (event.dataTransfer?.types.includes("Files")) {
        event.preventDefault();
        setDragActive(true);
      }
    };
    const onDrop = (event: DragEvent): void => {
      if (!event.dataTransfer?.files.length) return;
      event.preventDefault();
      setDragActive(false);
      const file = event.dataTransfer.files[0];
      if (file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")) setUploadFile(file);
      else notify(t("Chỉ nhận tệp PDF."));
    };
    const onLeave = (event: DragEvent): void => {
      if (!event.relatedTarget) setDragActive(false);
    };
    window.addEventListener("dragover", onDragOver);
    window.addEventListener("drop", onDrop);
    window.addEventListener("dragleave", onLeave);
    return () => {
      window.removeEventListener("dragover", onDragOver);
      window.removeEventListener("drop", onDrop);
      window.removeEventListener("dragleave", onLeave);
    };
  }, [notify]);

  const openSettings = (): void => {
    setSettingsOpen(true);
    api.settings().then((fresh) => { setLanguage(fresh.app_language); setSettings(fresh); }).catch((reason: unknown) => notify(reason instanceof Error ? reason.message : t("Không tải được cài đặt.")));
  };
  const pageChange = useCallback((next: number) => {
    if (!book) return;
    const target = Math.max(1, Math.min(book.page_count, next));
    setPage(target);
    let save = pageSaveRef.current;
    if (!save || save.bookId !== book.id) {
      save = { bookId: book.id, pending: null, running: false };
      pageSaveRef.current = save;
    }
    save.pending = target;
    if (save.running) return;
    save.running = true;
    const queue = save;
    void (async () => {
      while (queue.pending !== null) {
        const latest = queue.pending;
        queue.pending = null;
        try {
          const updated = await api.reader(queue.bookId, { last_page: latest });
          setBook((current) => current?.id === updated.id ? { ...current, last_page: updated.last_page } : current);
        } catch (reason) {
          notify(reason instanceof Error ? reason.message : t("Không lưu được trang đang đọc."));
        }
      }
      queue.running = false;
    })();
  }, [book, notify]);
  const changeModel = async (id: string): Promise<void> => {
    if (!book) return;
    const old = book.chat_model;
    setBook({ ...book, chat_model: id });
    try {
      await api.reader(book.id, { chat_model: id });
      notify(t("Model mới sẽ dùng từ câu hỏi tiếp theo."));
    } catch (reason) {
      setBook((current) => current ? { ...current, chat_model: old } : current);
      notify(reason instanceof Error ? reason.message : t("Không lưu được model."));
    }
  };

  const addAnnotation = async (input: NewAnnotation): Promise<void> => {
    if (!book) return;
    const id = book.id;
    const saved = await api.createAnnotation(id, input);
    if (activeIdRef.current === id) setAnnotations((current) => [saved, ...current]);
  };
  const updateAnnotation = async (annotationId: string | number, update: { color?: AnnotationColor; note_body?: string | null }): Promise<void> => {
    if (!book) return;
    const id = book.id;
    const saved = await api.updateAnnotation(id, annotationId, update);
    if (activeIdRef.current === id) setAnnotations((current) => current.map((item) => item.id === saved.id ? saved : item));
  };
  const deleteAnnotation = async (annotationId: string | number): Promise<void> => {
    if (!book) return;
    const id = book.id;
    await api.deleteAnnotation(id, annotationId);
    if (activeIdRef.current === id) setAnnotations((current) => current.filter((item) => item.id !== annotationId));
  };
  const saveMessageToNotes = async (message: ChatMessage): Promise<void> => {
    if (!book || message.role !== "assistant" || message.status !== "complete") return;
    const firstPage = message.citations?.[0];
    if (!firstPage) throw new Error(t("Câu trả lời chưa có trang nguồn đã xác minh để lưu."));
    await addAnnotation({
      page: firstPage, kind: "note", color: "yellow", quote: message.content,
      rects: [], note_body: message.content, source: "chat_answer", message_id: message.id,
    });
    notify(t("Đã lưu câu trả lời vào Ghi chú."));
  };
  const saveQuizAttemptToNotes = async (question: QuizQuestion, attempt: QuizAttempt): Promise<void> => {
    if (!book || !question.citation.verified) throw new Error(t("Không lưu được bài làm vào Ghi chú."));
    await addAnnotation({
      page: question.citation.page_start, kind: "note", color: "yellow", quote: attempt.answer,
      rects: [],
      note_body: t("Câu hỏi: ") + question.question + "\n" + t("Bài làm: ") + attempt.answer + "\n" + t("Nhận xét: ") + attempt.feedback,
      source: "quiz_answer", message_id: null, quiz_attempt_id: attempt.id,
    });
    notify(t("Đã lưu bài làm vào Ghi chú."));
  };
  const jumpToAnnotation = (annotation: Annotation): void => {
    pageChange(annotation.page);
    setAnnotationFocus({ id: annotation.id, page: annotation.page, nonce: Date.now() });
    setMobilePane("reader");
  };
  const jumpToCitation = (citation: CitationDetail): void => {
    pageChange(citation.page_start || citation.page);
    setCitationFocus({ citation, nonce: Date.now() + Math.random() });
    setMobilePane("reader");
  };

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
  const resume = async (): Promise<void> => {
    if (!book) return;
    try {
      await api.resume(book.id);
      await refreshWorkspace(book.id);
      notify(t("Đã tiếp tục xử lý sách."));
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : t("Không tiếp tục được."));
    }
  };
  const retryChapter = (index: number): void => {
    if (!book) return;
    void api.retryChapter(book.id, index)
      .then(() => refreshWorkspace(book.id))
      .catch((reason: unknown) => notify(reason instanceof Error ? reason.message : t("Không thử lại được chương.")));
  };
  const onCreated = useCallback((id: string) => {
    setUploadFile(null);
    void refreshLibrary();
    navigate(id);
  }, [navigate, refreshLibrary]);
  const onExisting = useCallback((id: string) => {
    setUploadFile(null);
    void refreshLibrary();
    navigate(id);
    notify(t("Sách này đã có trong thư viện; mở lại lịch sử cũ."));
  }, [navigate, refreshLibrary, notify]);

  const beginResize = (event: React.PointerEvent<HTMLDivElement>): void => {
    event.preventDefault();
    const area = splitContainerRef.current;
    if (!area) return;
    const move = (pointer: PointerEvent): void => {
      const rect = area.getBoundingClientRect();
      const next = ((pointer.clientX - rect.left) / rect.width) * 100;
      setSplit(Math.max(35, Math.min(75, Math.round(next))));
    };
    const stop = (): void => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop, { once: true });
  };

  const activeBook = routeBookId && book?.id === routeBookId ? book : null;
  return (
    <Toast.Provider swipeDirection="right">
      <div className="app-shell">
        {routeBookId ? (
          <main className="workspace">
            <header className="workspace-header">
              <div className="workspace-title">
                <button className="button-subtle" onClick={() => { navigate(null); void refreshLibrary(); }}>{t('← Thư viện')}</button>
                <span className="header-divider" aria-hidden="true" />
                <img className="workspace-brand" src={bookKeeperBadge} alt="" aria-hidden="true" />
                <div className="min-w-0">
                  <h1 className="truncate font-semibold text-ink">{activeBook?.title ?? t("Đang mở sách…")}</h1>
                  {activeBook ? <p className="text-xs text-muted">{formatNumber(activeBook.page_count)}{t(" trang · ")}{statusText(activeBook)}</p> : null}
                </div>
              </div>
              <div className="workspace-actions">
                {activeBook ? <button className="button-subtle" onClick={() => setEditPagesOpen(true)}>{t('Chỉnh trang AI đọc')}</button> : null}
                {activeBook && ["paused", "error", "failed", "partial"].includes(activeBook.status)
                  ? <button className="button-secondary" onClick={() => void resume()}>{t('Tiếp tục xử lý')}</button> : null}
                {activeBook ? <ModelMenu models={models.models} selected={activeBook.chat_model ?? models.default_chat_model}
                  onSelect={(id) => void changeModel(id)} /> : null}
                <button className="button-subtle" onClick={openSettings}>{t('Cài đặt')}</button>
              </div>
            </header>
            {activeBook && activeBook.status !== "ready" && activeBook.status !== "completed" && typeof activeBook.progress === "number"
              ? <div className="workspace-progress" role="progressbar" aria-label={t("Tiến độ xử lý sách")} aria-valuenow={activeBook.progress} aria-valuemin={0} aria-valuemax={100}>
                  <span style={{ width: Math.max(0, Math.min(100, activeBook.progress)) + "%" }} />
                </div>
              : null}
            {activeBook?.warning ? <div className="workspace-warning" role="alert">{localizeServerText(activeBook.warning, t("Có lỗi khi xử lý sách."))}</div> : null}
            {workspaceError ? <div className="notice-error m-5" role="alert"><span>{workspaceError}</span>
              <button className="button-secondary" onClick={() => { if (routeBookId) void refreshWorkspace(routeBookId, true).catch((reason: unknown) => setWorkspaceError(reason instanceof Error ? reason.message : t("Vẫn chưa mở được sách."))); }}>{t('Thử lại')}</button>
            </div> : null}
            {workspaceLoading && !activeBook ? <p className="workspace-loading" role="status">{t('Đang mở sách và lịch sử chat…')}</p> : null}
            {activeBook ? (
              <>
                <div className="mobile-switch" role="group" aria-label={t("Chọn khung xem")}>
                  <button className={mobilePane === "reader" ? "active" : ""} onClick={() => setMobilePane("reader")}>PDF</button>
                  <button className={mobilePane === "study" ? "active" : ""} onClick={() => setMobilePane("study")}>{t('Học cùng sách')}</button>
                </div>
                <div className="workspace-split" ref={splitContainerRef} style={{ "--reader-width": split + "%" } as React.CSSProperties}>
                  <div className={"workspace-reader " + (mobilePane === "reader" ? "mobile-active" : "")}>
                    <PdfReader bookId={activeBook.id} page={page} pageCount={activeBook.page_count}
                      pageLabels={activeBook.page_labels} chapters={study.chapters} onPageChange={pageChange}
                      pageIncluded={activeBook.included_pages?.includes(page) ?? false}
                      labelUncertainPages={activeBook.label_uncertain_pages}
                      annotations={annotations} annotationFocus={annotationFocus} citationFocus={citationFocus}
                      onCreateAnnotation={addAnnotation} onUpdateAnnotation={updateAnnotation} onDeleteAnnotation={deleteAnnotation}
                      onExplain={(selection) => {
                        setTab("chat");
                        setMobilePane("study");
                        if (!activeBook.chat_ready) {
                          setAskSelection(selection);
                          notify(t("Chat sẽ mở sau khi lập chỉ mục xong. Đoạn đã chọn được giữ trong ô hỏi."));
                          return;
                        }
                        void sendChat(t("Giải thích đoạn đã chọn."), { selection, action: "explain" }).catch(() => {});
                      }}
                      onAsk={(selection) => { setAskSelection(selection); setTab("chat"); setMobilePane("study"); }}
                      onDeconstruct={(selection, selectedPage) => {
                        const chapter = study.chapters.find((row) => selectedPage >= row.page_start && selectedPage <= row.page_end);
                        if (!chapter) { notify(t("Trang này chưa có chương để mổ xẻ ví dụ.")); return; }
                        setDeconstructEntry({ bookId: activeBook.id, chapterIdx: chapter.idx, page: selectedPage,
                          text: selection, nonce: Date.now() + Math.random() });
                        setTab("chapters"); setMobilePane("study");
                      }} />
                  </div>
                  <div className="split-handle" role="separator" aria-orientation="vertical" aria-label={t("Thay đổi độ rộng khung")}
                    tabIndex={0} onPointerDown={beginResize}
                    onKeyDown={(event) => {
                      if (event.key === "ArrowLeft") setSplit((value) => Math.max(35, value - 2));
                      if (event.key === "ArrowRight") setSplit((value) => Math.min(75, value + 2));
                    }} />
                  <div className={"workspace-study " + (mobilePane === "study" ? "mobile-active" : "")}>
                    <StudyPanel book={activeBook} study={study} messages={messages} streamingText={streamingText}
                      streamingCitations={streamingCitations} chatScope={chatScope} chatEstimate={chatEstimate} chatCacheStatus={chatCacheStatus}
                      appLanguage={normalizeLanguage(settings?.app_language)} onReprocessRequested={openSettings}
                      sending={sending} chatPhase={chatPhase} onStop={() => chatAbortRef.current?.abort()}
                      chatError={chatError} page={page} tab={tab} askSelection={askSelection}
                      annotations={annotations} onSaveMessage={saveMessageToNotes} onSaveQuizAttempt={saveQuizAttemptToNotes} onOpenAnnotation={jumpToAnnotation}
                      initialDeconstruct={deconstructEntry?.bookId === activeBook.id ? deconstructEntry : null}
                      onDeconstructConsumed={(nonce) => setDeconstructEntry((current) => current?.nonce === nonce ? null : current)}
                      onUpdateAnnotation={updateAnnotation} onDeleteAnnotation={deleteAnnotation}
                      chatInputRef={chatInputRef} onTabChange={setTab} onPageChange={(next) => { pageChange(next); setMobilePane("reader"); }} onCitation={jumpToCitation}
                      onSend={sendChat} onRetryMessage={retryChat} onRetryChapter={retryChapter} onRefreshMessages={refreshMessages}
                      onClearSelection={() => setAskSelection("")} />
                  </div>
                </div>
              </>
            ) : null}
          </main>
        ) : (
          <Library books={books} loading={libraryLoading} error={libraryError} onRetry={() => void refreshLibrary()}
            onAdd={() => fileInputRef.current?.click()} onOpen={navigate} onRemove={setRemoveTarget} />
        )}
        {dragActive ? <div className="drop-overlay" aria-hidden="true">{t('Thả PDF để thêm sách')}</div> : null}
        <input ref={fileInputRef} className="sr-only" type="file" accept=".pdf,application/pdf" tabIndex={-1}
          onChange={(event) => { const file = event.target.files?.[0]; if (file) setUploadFile(file); event.target.value = ""; }} />
        <AddBookDialog file={uploadFile} models={models.models} defaultIngestModel={settings?.default_ingest_model ?? models.default_ingest_model}
          onClose={() => setUploadFile(null)} onCreated={onCreated} onExisting={onExisting} />
        <DialogShell open={Boolean(removeTarget)} onOpenChange={(open) => { if (!open && !removing) setRemoveTarget(null); }}
          title={t("Xoá sách khỏi thư viện?")} description={removeTarget?.title}>
          <p className="text-muted">{t("Bản đồ học tập, đoạn chat và ghi chú của sách này sẽ bị xoá và không khôi phục được.")}{" "}
            {t("Tệp PDF gốc trên máy bạn không bị ảnh hưởng; thêm lại cùng tệp sẽ dùng lại kết quả AI đã lưu.")}</p>
          <div className="mt-5 flex justify-end gap-2">
            <button className="button-secondary" disabled={removing} onClick={() => setRemoveTarget(null)}>{t('Giữ lại')}</button>
            <button className="button-primary" disabled={removing} onClick={() => void removeBook()}>{removing ? t("Đang xoá…") : t("Xoá sách")}</button>
          </div>
        </DialogShell>
        <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} settings={settings} studyLanguage={study.language ?? null}
          models={models.models} book={activeBook} onUpdated={(updated) => { setLanguage(updated.app_language); setSettings(updated); notify(t("Đã lưu cài đặt.")); }}
          onReprocessed={() => { if (activeBook) void refreshWorkspace(activeBook.id); }} />
        {activeBook ? <EditPagesDialog open={editPagesOpen} book={activeBook} onClose={() => setEditPagesOpen(false)}
          onSaved={(updated) => { setBook(updated); void refreshWorkspace(updated.id, true); notify(t("Đã cập nhật tập trang AI đọc.")); }} /> : null}
      </div>
      <Toast.Root className="toast-root" open={Boolean(toastMessage)} onOpenChange={(open) => { if (!open) setToastMessage(""); }} duration={6000}>
        <Toast.Title>{toastMessage}</Toast.Title>
      </Toast.Root>
      <Toast.Viewport className="toast-viewport" />
    </Toast.Provider>
  );
}
