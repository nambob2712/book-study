import { useEffect, useRef, useState } from "react";
import type { CSSProperties, PointerEvent as ReactPointerEvent } from "react";
import { formatNumber, localizeServerText } from "../locale";
import { statusText } from "../book-status";
import type { Book, ModelsResponse } from "../types";
import type { useWorkspaceState } from "../hooks/useWorkspaceState";
import type { useChatSession } from "../hooks/useChatSession";
import type { useAnnotations } from "../hooks/useAnnotations";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import PdfReader from "./PdfReader";
import StudyPanel from "./StudyPanel";
import bookStudyBadge from "../assets/brand/book-study-badge.svg?no-inline";

interface WorkspaceProps {
  routeBookId: string;
  activeBook: Book | null;
  state: ReturnType<typeof useWorkspaceState>;
  chat: ReturnType<typeof useChatSession>;
  notes: ReturnType<typeof useAnnotations>;
  models: ModelsResponse;
  onBack: () => void;
  onEditPages: (opener: HTMLButtonElement) => void;
  onResume: () => void;
  onOpenSettings: (opener: HTMLButtonElement) => void;
  onRetryChapter: (index: number) => void;
  notify: (message: string) => void;
}

export default function Workspace({ routeBookId, activeBook, state, chat, notes, models,
  onBack, onEditPages, onResume, onOpenSettings, onRetryChapter, notify }: WorkspaceProps) {
  const { study, messages, annotations, annotationFocus, citationFocus, workspaceLoading, workspaceError,
    setWorkspaceError, page, tab, setTab, split, setSplit, mobilePane, setMobilePane, readingMode, setReadingMode,
    chatInputRef, focusChatInputIfRequested, requestChatFocus, refreshWorkspace, pageChange, changeModel } = state;
  const { streamingText, streamingCitations, chatScope, chatEstimate, chatCacheStatus, sending,
    chatPhase, chatError, askSelection, setAskSelection, chatAbortRef, sendChat, retryChat, refreshMessages } = chat;
  const { addAnnotation, updateAnnotation, deleteAnnotation, saveMessageToNotes, saveQuizAttemptToNotes,
    saveBookQuestionAttemptToNotes,
    jumpToAnnotation, jumpToCitation } = notes;
  const splitContainerRef = useRef<HTMLDivElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const menuTriggerRef = useRef<HTMLButtonElement>(null);
  const [barSlot, setBarSlot] = useState<HTMLElement | null>(null);
  const [deconstructEntry, setDeconstructEntry] = useState<{ bookId: string; chapterIdx: number; page: number; text: string; nonce: number } | null>(null);
  useEffect(() => setDeconstructEntry(null), [routeBookId]);
  const activeBookId = activeBook?.id;
  useEffect(() => { if (activeBookId) titleRef.current?.focus(); }, [activeBookId]);

  const beginResize = (event: ReactPointerEvent<HTMLDivElement>): void => {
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

  return (
    <main className={"workspace" + (readingMode ? " reading-mode" : "")}>
      <header className="workspace-header reader-toolbar">
        <div className="workspace-title">
          <button className="button-subtle reader-back" aria-label="← Library" onClick={onBack}><span aria-hidden="true">←</span><span className="reader-back-text"> {"Library"}</span></button>
          <img className="workspace-brand" src={bookStudyBadge} alt="" aria-hidden="true" />
          <div className="min-w-0 workspace-title-text">
            <h1 className="truncate font-semibold text-ink" ref={titleRef} tabIndex={-1} title={activeBook?.title}>{activeBook?.title ?? "Opening book…"}</h1>
            {activeBook && activeBook.status !== "ready" && activeBook.status !== "completed"
              ? <p className="text-xs text-muted">{statusText(activeBook)}{typeof activeBook.progress === "number" ? " " + formatNumber(Math.round(activeBook.progress)) + "%" : ""}</p> : null}
          </div>
        </div>
        <div className="bar-slot" ref={setBarSlot} />
        <div className="workspace-actions">
          {activeBook && ["paused", "error", "failed", "partial"].includes(activeBook.status)
            ? <button className="button-secondary" onClick={onResume}>Resume processing</button> : null}
          {activeBook ? (
            <DropdownMenu.Root>
              <DropdownMenu.Trigger asChild>
                <button ref={menuTriggerRef} className="button-subtle bar-menu-trigger" aria-label="Book options">⋯</button>
              </DropdownMenu.Trigger>
              <DropdownMenu.Portal>
                <DropdownMenu.Content className="book-menu" align="end" sideOffset={4}>
                  <DropdownMenu.Item className="book-menu-item" onSelect={() => { if (menuTriggerRef.current) onEditPages(menuTriggerRef.current); }}>Edit pages AI reads</DropdownMenu.Item>
                  <DropdownMenu.Separator className="book-menu-separator" />
                  <DropdownMenu.Label className="book-menu-label">Chat model</DropdownMenu.Label>
                  <DropdownMenu.RadioGroup value={activeBook.chat_model ?? models.default_chat_model} onValueChange={(id) => void changeModel(id)}>
                    {models.models.filter((model) => model.can_chat).map((model) => (
                      <DropdownMenu.RadioItem key={model.id} value={model.id} className="book-menu-item book-menu-model" disabled={!model.enabled}
                        title={model.enabled ? model.provider : model.reason ? localizeServerText(model.reason) : "Key not set"}>
                        <span>{model.label}</span>
                        <small>{model.provider}{model.enabled ? "" : " · " + (model.reason ? localizeServerText(model.reason) : "Key not set")}</small>
                        <DropdownMenu.ItemIndicator className="book-menu-check" aria-hidden="true">
                          <svg viewBox="0 0 16 16" width="16" height="16" focusable="false"><path d="M3.5 8.5 6.5 11.5 12.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
                        </DropdownMenu.ItemIndicator>
                      </DropdownMenu.RadioItem>
                    ))}
                  </DropdownMenu.RadioGroup>
                  <DropdownMenu.Separator className="book-menu-separator" />
                  <DropdownMenu.Item className="book-menu-item" onSelect={() => { if (menuTriggerRef.current) onOpenSettings(menuTriggerRef.current); }}>Settings</DropdownMenu.Item>
                </DropdownMenu.Content>
              </DropdownMenu.Portal>
            </DropdownMenu.Root>
          ) : null}
        </div>
      </header>
      {activeBook && activeBook.status !== "ready" && activeBook.status !== "completed" && typeof activeBook.progress === "number"
        ? <div className="workspace-progress" role="progressbar" aria-label="Book processing progress" aria-valuenow={activeBook.progress} aria-valuemin={0} aria-valuemax={100}>
            <span style={{ width: Math.max(0, Math.min(100, activeBook.progress)) + "%" }} />
          </div>
        : null}
      {activeBook?.warning ? <div className="workspace-warning" role="alert">{localizeServerText(activeBook.warning, "The book could not be processed.")}</div> : null}
      {workspaceError ? <div className="notice-error m-5" role="alert"><span>{workspaceError}</span>
        <button className="button-secondary" onClick={() => void refreshWorkspace(routeBookId, true).catch((reason: unknown) => setWorkspaceError(reason instanceof Error ? reason.message : "The book still could not be opened."))}>Retry</button>
      </div> : null}
      {workspaceLoading && !activeBook ? <p className="workspace-loading" role="status">Opening book and chat history…</p> : null}
      {activeBook ? (
        <>
          <div className="mobile-switch" role="group" aria-label="Choose a pane">
            <button className={mobilePane === "reader" ? "active" : ""} aria-pressed={mobilePane === "reader"} onClick={() => setMobilePane("reader")}>PDF</button>
            <button className={mobilePane === "study" ? "active" : ""} aria-pressed={mobilePane === "study"} onClick={() => setMobilePane("study")}>Study with this book</button>
          </div>
          <div className="workspace-split" ref={splitContainerRef} style={{ "--reader-width": split + "%" } as CSSProperties}>
            <div className={"workspace-reader " + (mobilePane === "reader" ? "mobile-active" : "")}>
              <PdfReader bookId={activeBook.id} page={page} pageCount={activeBook.page_count}
                pageLabels={activeBook.page_labels} chapters={study.chapters} onPageChange={pageChange}
                readingMode={readingMode} onReadingModeChange={setReadingMode} barSlot={barSlot}
                onReviewChapter={() => {
                  setReadingMode(false);
                  setTab("chapters");
                  setMobilePane("study");
                  requestAnimationFrame(() => document.querySelector<HTMLElement>(".workspace-study .chapter-actions button")?.focus());
                }}
                pageIncluded={activeBook.included_pages?.includes(page) ?? false}
                labelUncertainPages={activeBook.label_uncertain_pages}
                annotations={annotations} annotationFocus={annotationFocus} citationFocus={citationFocus}
                onCreateAnnotation={addAnnotation} onUpdateAnnotation={updateAnnotation} onDeleteAnnotation={deleteAnnotation}
                onExplain={(selection) => {
                  setTab("chat");
                  setMobilePane("study");
                  if (!activeBook.chat_ready) {
                    setAskSelection(selection);
                    requestChatFocus();
                    notify("Chat becomes available after indexing. The selected text stays in the question box.");
                    return;
                  }
                  requestChatFocus();
                  void sendChat("Explain the selected text.", { selection, action: "explain" }).catch(() => {});
                }}
                onAsk={(selection) => { setAskSelection(selection); setTab("chat"); setMobilePane("study"); requestChatFocus(); }}
                onDeconstruct={(selection, selectedPage) => {
                  const chapter = study.chapters.find((row) => selectedPage >= row.page_start && selectedPage <= row.page_end);
                  if (!chapter) { notify("This page has no chapter available for deconstruction."); return false; }
                  setDeconstructEntry({ bookId: activeBook.id, chapterIdx: chapter.idx, page: selectedPage,
                    text: selection, nonce: Date.now() + Math.random() });
                  setTab("chapters"); setMobilePane("study");
                  return true;
                }} />
            </div>
            <div className="split-handle" role="separator" aria-orientation="vertical" aria-label="Resize panes"
              aria-valuemin={35} aria-valuemax={75} aria-valuenow={split}
              tabIndex={0} onPointerDown={beginResize}
              onKeyDown={(event) => {
                if (event.key === "ArrowLeft") { event.preventDefault(); setSplit((value) => Math.max(35, value - 2)); }
                if (event.key === "ArrowRight") { event.preventDefault(); setSplit((value) => Math.min(75, value + 2)); }
                if (event.key === "Home") { event.preventDefault(); setSplit(35); }
                if (event.key === "End") { event.preventDefault(); setSplit(75); }
              }} />
            <div className={"workspace-study " + (mobilePane === "study" ? "mobile-active" : "")}>
              <StudyPanel book={activeBook} study={study} messages={messages} streamingText={streamingText}
                streamingCitations={streamingCitations} chatScope={chatScope} chatEstimate={chatEstimate} chatCacheStatus={chatCacheStatus}
                onReprocessRequested={onOpenSettings}
                sending={sending} chatPhase={chatPhase} onStop={() => chatAbortRef.current?.abort()}
                chatError={chatError} page={page} tab={tab} askSelection={askSelection}
                annotations={annotations} onSaveMessage={saveMessageToNotes} onSaveQuizAttempt={saveQuizAttemptToNotes}
                onSaveBookQuestionAttempt={saveBookQuestionAttemptToNotes} onOpenAnnotation={jumpToAnnotation}
                initialDeconstruct={deconstructEntry?.bookId === activeBook.id ? deconstructEntry : null}
                onDeconstructConsumed={(nonce) => setDeconstructEntry((current) => current?.nonce === nonce ? null : current)}
                onUpdateAnnotation={updateAnnotation} onDeleteAnnotation={deleteAnnotation}
                chatInputRef={chatInputRef} focusChatInputIfRequested={focusChatInputIfRequested} onTabChange={setTab} onPageChange={(next) => { pageChange(next); setMobilePane("reader"); }} onCitation={jumpToCitation}
                onSend={sendChat} onRetryMessage={retryChat} onRetryChapter={onRetryChapter} onRefreshMessages={refreshMessages}
                onClearSelection={() => setAskSelection("")} />
            </div>
          </div>
        </>
      ) : null}
    </main>
  );
}
