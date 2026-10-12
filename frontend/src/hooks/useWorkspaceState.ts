import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { t } from "../locale";
import type { Annotation, Book, ChatMessage, CitationDetail, StudyMap, StudyTab } from "../types";

const emptyStudy: StudyMap = { chapters: [], glossary: [] };

export function useWorkspaceState(routeBookId: string | null, notify: (message: string) => void) {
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
  const chatInputRef = useRef<HTMLTextAreaElement>(null);
  const pendingChatFocusRef = useRef(false);
  const pageSaveRef = useRef<{ bookId: string; pending: number | null; running: boolean } | null>(null);
  const activeIdRef = useRef(routeBookId);
  activeIdRef.current = routeBookId;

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
        setTab(savedTab === "overview" || savedTab === "chapters" || savedTab === "terms" || savedTab === "notes" || savedTab === "practice" ? savedTab : "chat");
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

  const focusChatInputIfRequested = useCallback(() => {
    if (!pendingChatFocusRef.current) return;
    const input = chatInputRef.current;
    const target = input && !input.disabled ? input : document.querySelector<HTMLElement>(".chat-history");
    if (!target) return;
    target.focus();
    if (document.activeElement === target) pendingChatFocusRef.current = false;
  }, []);
  const requestChatFocus = useCallback(() => {
    pendingChatFocusRef.current = true;
    window.setTimeout(focusChatInputIfRequested, 0);
  }, [focusChatInputIfRequested]);
  useEffect(() => {
    pendingChatFocusRef.current = false;
  }, [routeBookId]);
  useEffect(() => {
    if (tab !== "chat") pendingChatFocusRef.current = false;
  }, [tab]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key !== "/" || !routeBookId) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true']")) return;
      event.preventDefault();
      setTab("chat");
      setMobilePane("study");
      requestChatFocus();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [routeBookId, requestChatFocus]);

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

  return {
    book, setBook, study, messages, setMessages, annotations, setAnnotations,
    annotationFocus, setAnnotationFocus, citationFocus, setCitationFocus,
    workspaceLoading, workspaceError, setWorkspaceError,
    page, tab, setTab, split, setSplit, mobilePane, setMobilePane,
    chatInputRef, focusChatInputIfRequested, requestChatFocus, activeIdRef, refreshWorkspace, pageChange, changeModel,
  };
}
