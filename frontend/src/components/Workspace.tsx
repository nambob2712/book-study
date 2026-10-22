import { useEffect, useRef, useState } from "react";
import type { CSSProperties, PointerEvent as ReactPointerEvent } from "react";
import { formatNumber, localizeServerText, normalizeLanguage, t } from "../locale";
import { statusText } from "../book-status";
import type { Book, ModelsResponse, Settings } from "../types";
import type { useWorkspaceState } from "../hooks/useWorkspaceState";
import type { useChatSession } from "../hooks/useChatSession";
import type { useAnnotations } from "../hooks/useAnnotations";
import ModelMenu from "./ModelMenu";
import PdfReader from "./PdfReader";
import StudyPanel from "./StudyPanel";
import bookKeeperBadge from "../assets/brand/book-keeper-badge.svg?no-inline";

interface WorkspaceProps {
  routeBookId: string;
  activeBook: Book | null;
  state: ReturnType<typeof useWorkspaceState>;
  chat: ReturnType<typeof useChatSession>;
  notes: ReturnType<typeof useAnnotations>;
  models: ModelsResponse;
  settings: Settings | null;
  onBack: () => void;
  onEditPages: (opener: HTMLButtonElement) => void;
  onResume: () => void;
  onOpenSettings: (opener: HTMLButtonElement) => void;
  onRetryChapter: (index: number) => void;
  notify: (message: string) => void;
}

export default function Workspace({ routeBookId, activeBook, state, chat, notes, models, settings,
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
  const [deconstructEntry, setDeconstructEntry] = useState<{ bookId: string; chapterIdx: number; page: number; text: string; nonce: number } | null>(null);
  useEffect(() => setDeconstructEntry(null), [routeBookId]);
  useEffect(() => { if (activeBook) titleRef.current?.focus(); }, [activeBook?.id]);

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
      <header className="workspace-header">
        <div className="workspace-title">
          <button className="button-subtle" onClick={onBack}>{t('← Thư viện')}</button>
          <span className="header-divider" aria-hidden="true" />
          <img className="workspace-brand" src={bookKeeperBadge} alt="" aria-hidden="true" />
          <div className="min-w-0">
            <h1 className="truncate font-semibold text-ink" ref={titleRef} tabIndex={-1} title={activeBook?.title}>{activeBook?.title ?? t("Đang mở sách…")}</h1>
            {activeBook ? <p className="text-xs text-muted">{formatNumber(activeBook.page_count)}{t(" trang · ")}{statusText(activeBook)}
              {activeBook.status !== "ready" && activeBook.status !== "completed" && typeof activeBook.progress === "number" ? " " + formatNumber(Math.round(activeBook.progress)) + "%" : ""}</p> : null}
          </div>
        </div>
        <div className="workspace-actions">
          {activeBook ? <button className="button-subtle" onClick={(event) => onEditPages(event.currentTarget)}>{t('Chỉnh trang AI đọc')}</button> : null}
          {activeBook && ["paused", "error", "failed", "partial"].includes(activeBook.status)
            ? <button className="button-secondary" onClick={onResume}>{t('Tiếp tục xử lý')}</button> : null}
          {activeBook ? <ModelMenu models={models.models} selected={activeBook.chat_model ?? models.default_chat_model}
            onSelect={(id) => void changeModel(id)} /> : null}
          <button className="button-subtle" onClick={(event) => onOpenSettings(event.currentTarget)}>{t('Cài đặt')}</button>
        </div>
      </header>
      {activeBook && activeBook.status !== "ready" && activeBook.status !== "completed" && typeof activeBook.progress === "number"
        ? <div className="workspace-progress" role="progressbar" aria-label={t("Tiến độ xử lý sách")} aria-valuenow={activeBook.progress} aria-valuemin={0} aria-valuemax={100}>
            <span style={{ width: Math.max(0, Math.min(100, activeBook.progress)) + "%" }} />
          </div>
        : null}
      {activeBook?.warning ? <div className="workspace-warning" role="alert">{localizeServerText(activeBook.warning, t("Có lỗi khi xử lý sách."))}</div> : null}
      {workspaceError ? <div className="notice-error m-5" role="alert"><span>{workspaceError}</span>
        <button className="button-secondary" onClick={() => void refreshWorkspace(routeBookId, true).catch((reason: unknown) => setWorkspaceError(reason instanceof Error ? reason.message : t("Vẫn chưa mở được sách.")))}>{t('Thử lại')}</button>
      </div> : null}
      {workspaceLoading && !activeBook ? <p className="workspace-loading" role="status">{t('Đang mở sách và lịch sử chat…')}</p> : null}
      {activeBook ? (
        <>
          <div className="mobile-switch" role="group" aria-label={t("Chọn khung xem")}>
            <button className={mobilePane === "reader" ? "active" : ""} aria-pressed={mobilePane === "reader"} onClick={() => setMobilePane("reader")}>PDF</button>
            <button className={mobilePane === "study" ? "active" : ""} aria-pressed={mobilePane === "study"} onClick={() => setMobilePane("study")}>{t('Học cùng sách')}</button>
          </div>
          <div className="workspace-split" ref={splitContainerRef} style={{ "--reader-width": split + "%" } as CSSProperties}>
            <div className={"workspace-reader " + (mobilePane === "reader" ? "mobile-active" : "")}>
              <PdfReader bookId={activeBook.id} page={page} pageCount={activeBook.page_count}
                pageLabels={activeBook.page_labels} chapters={study.chapters} onPageChange={pageChange}
                readingMode={readingMode} onReadingModeChange={setReadingMode} onBack={onBack}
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
                    notify(t("Chat sẽ mở sau khi lập chỉ mục xong. Đoạn đã chọn được giữ trong ô hỏi."));
                    return;
                  }
                  requestChatFocus();
                  void sendChat(t("Giải thích đoạn đã chọn."), { selection, action: "explain" }).catch(() => {});
                }}
                onAsk={(selection) => { setAskSelection(selection); setTab("chat"); setMobilePane("study"); requestChatFocus(); }}
                onDeconstruct={(selection, selectedPage) => {
                  const chapter = study.chapters.find((row) => selectedPage >= row.page_start && selectedPage <= row.page_end);
                  if (!chapter) { notify(t("Trang này chưa có chương để mổ xẻ ví dụ.")); return false; }
                  setDeconstructEntry({ bookId: activeBook.id, chapterIdx: chapter.idx, page: selectedPage,
                    text: selection, nonce: Date.now() + Math.random() });
                  setTab("chapters"); setMobilePane("study");
                  return true;
                }} />
            </div>
            <div className="split-handle" role="separator" aria-orientation="vertical" aria-label={t("Thay đổi độ rộng khung")}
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
                appLanguage={normalizeLanguage(settings?.app_language)} onReprocessRequested={onOpenSettings}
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
