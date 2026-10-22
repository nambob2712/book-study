import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import * as Toast from "@radix-ui/react-toast";
import { api } from "./api";
import { setLanguage, t, useLanguage } from "./locale";
import type { Book, ModelsResponse, Settings } from "./types";
import DialogShell from "./components/DialogShell";
import Library from "./components/Library";
import LazyErrorBoundary from "./components/LazyErrorBoundary";
import { useBookRoute } from "./hooks/useBookRoute";
import { useWorkspaceState } from "./hooks/useWorkspaceState";
import { useChatSession } from "./hooks/useChatSession";
import { useAnnotations } from "./hooks/useAnnotations";

const Workspace = lazy(() => import("./components/Workspace"));
const AddBookDialog = lazy(() => import("./components/AddBookDialog"));
const EditPagesDialog = lazy(() => import("./components/EditPagesDialog"));
const SettingsDialog = lazy(() => import("./components/SettingsDialog"));

export default function App() {
  useLanguage();
  const { routeBookId, navigate } = useBookRoute();
  const [books, setBooks] = useState<Book[]>([]);
  const [removeTarget, setRemoveTarget] = useState<Book | null>(null);
  const [removing, setRemoving] = useState(false);
  const [models, setModels] = useState<ModelsResponse>({ models: [], default_ingest_model: "", default_chat_model: "" });
  const [settings, setSettings] = useState<Settings | null>(null);
  const [libraryLoading, setLibraryLoading] = useState(true);
  const [libraryError, setLibraryError] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [addDialogSeen, setAddDialogSeen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsDialogSeen, setSettingsDialogSeen] = useState(false);
  const [editPagesOpen, setEditPagesOpen] = useState(false);
  const [editPagesDialogSeen, setEditPagesDialogSeen] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [toastMessage, setToastMessage] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const uploadOpenerRef = useRef<HTMLButtonElement | null>(null);
  const settingsOpenerRef = useRef<HTMLButtonElement | null>(null);
  const editPagesOpenerRef = useRef<HTMLButtonElement | null>(null);

  const notify = useCallback((message: string) => setToastMessage(message), []);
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
  useEffect(() => {
    void refreshLibrary();
    api.models().then(setModels).catch((reason: unknown) => notify(reason instanceof Error ? reason.message : t("Không tải được danh sách model.")));
    api.settings().then((fresh) => { setLanguage(fresh.app_language); setSettings(fresh); }).catch(() => {});
  }, [refreshLibrary, notify]);

  const workspace = useWorkspaceState(routeBookId, notify);
  const chat = useChatSession({
    book: workspace.book, page: workspace.page, routeBookId,
    activeIdRef: workspace.activeIdRef, setMessages: workspace.setMessages, notify,
  });
  const notes = useAnnotations({
    book: workspace.book, activeIdRef: workspace.activeIdRef,
    setAnnotations: workspace.setAnnotations, setAnnotationFocus: workspace.setAnnotationFocus,
    setCitationFocus: workspace.setCitationFocus, setMobilePane: workspace.setMobilePane,
    pageChange: workspace.pageChange, notify,
  });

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

  const openFile = (file: File): void => {
    setAddDialogSeen(true);
    setUploadFile(file);
  };
  useEffect(() => {
    const onOpenShortcut = (event: KeyboardEvent): void => {
      const modifier = event.metaKey || (event.ctrlKey && !navigator.platform.includes("Mac"));
      if (event.key.toLowerCase() !== "o" || !modifier || event.shiftKey || event.altKey || routeBookId) return;
      if (document.querySelector('[role="dialog"]') || (event.target as HTMLElement | null)?.closest("input, textarea, select, [contenteditable='true']")) return;
      event.preventDefault();
      uploadOpenerRef.current = document.activeElement instanceof HTMLButtonElement ? document.activeElement : null;
      fileInputRef.current?.click();
    };
    window.addEventListener("keydown", onOpenShortcut);
    return () => window.removeEventListener("keydown", onOpenShortcut);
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
      uploadOpenerRef.current = null;
      const file = event.dataTransfer.files[0];
      if (file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")) openFile(file);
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

  const openSettings = (opener: HTMLButtonElement): void => {
    settingsOpenerRef.current = opener;
    setSettingsDialogSeen(true);
    setSettingsOpen(true);
    api.settings().then((fresh) => { setLanguage(fresh.app_language); setSettings(fresh); }).catch((reason: unknown) => notify(reason instanceof Error ? reason.message : t("Không tải được cài đặt.")));
  };
  const resume = async (): Promise<void> => {
    if (!workspace.book) return;
    try {
      await api.resume(workspace.book.id);
      await workspace.refreshWorkspace(workspace.book.id);
      notify(t("Đã tiếp tục xử lý sách."));
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : t("Không tiếp tục được."));
    }
  };
  const retryChapter = (index: number): void => {
    if (!workspace.book) return;
    const id = workspace.book.id;
    void api.retryChapter(id, index)
      .then(() => workspace.refreshWorkspace(id))
      .catch((reason: unknown) => notify(reason instanceof Error ? reason.message : t("Không thử lại được chương.")));
  };
  const onCreated = useCallback((id: string) => {
    setUploadFile(null);
    void refreshLibrary();
    navigate(id);
  }, [navigate, refreshLibrary]);
  const onExisting = useCallback((id: string, title?: string | null) => {
    setUploadFile(null);
    void refreshLibrary();
    navigate(id);
    notify(title
      ? t("Sách này đã có trong thư viện với tên ") + "“" + title + "”" + t("; đã mở lại sách đó.")
      : t("Sách này đã có trong thư viện; mở lại lịch sử cũ."));
  }, [navigate, refreshLibrary, notify]);

  const activeBook = routeBookId && workspace.book?.id === routeBookId ? workspace.book : null;
  return (
    <Toast.Provider swipeDirection="right">
      <div className="app-shell">
        {routeBookId ? (
          <LazyErrorBoundary message={t("Không mở được sách.")}>
            <Suspense fallback={<main className="workspace"><p className="workspace-loading" role="status">{t('Đang mở sách và lịch sử chat…')}</p></main>}>
              <Workspace routeBookId={routeBookId} activeBook={activeBook} state={workspace} chat={chat} notes={notes}
                models={models} settings={settings}
                onBack={() => { navigate(null); void refreshLibrary(); }}
                onEditPages={(opener) => { editPagesOpenerRef.current = opener; setEditPagesDialogSeen(true); setEditPagesOpen(true); }}
                onResume={() => void resume()} onOpenSettings={openSettings} onRetryChapter={retryChapter} notify={notify} />
            </Suspense>
          </LazyErrorBoundary>
        ) : (
          <Library books={books} loading={libraryLoading} error={libraryError} onRetry={() => void refreshLibrary()}
            onAdd={(opener) => { uploadOpenerRef.current = opener; fileInputRef.current?.click(); }} onOpen={navigate} onRemove={setRemoveTarget} />
        )}
        {dragActive ? <div className="drop-overlay" aria-hidden="true">{t('Thả PDF để thêm sách')}</div> : null}
        <input ref={fileInputRef} className="sr-only" type="file" accept=".pdf,application/pdf" tabIndex={-1} aria-hidden="true"
          onChange={(event) => { const file = event.target.files?.[0]; if (file) openFile(file); event.target.value = ""; }} />
        {addDialogSeen ? <LazyErrorBoundary open={Boolean(uploadFile)} onClose={() => setUploadFile(null)}
          returnFocusTo={() => uploadOpenerRef.current}
          title={t("Thêm sách PDF")} message={t("Không đọc được PDF này.")}>
          <Suspense fallback={<DialogShell open={Boolean(uploadFile)} onOpenChange={(open) => { if (!open) setUploadFile(null); }}
            title={t("Thêm sách PDF")} description={t("Kiểm tra những trang AI sẽ đọc. Các trang không chọn vẫn ở nguyên trong PDF.")} wide
            returnFocusTo={() => uploadOpenerRef.current}>
            <p className="loading-line" role="status">{t('Đang kiểm tra tệp…')}</p>
          </DialogShell>}>
            <AddBookDialog file={uploadFile} models={models.models} defaultIngestModel={settings?.default_ingest_model ?? models.default_ingest_model}
              returnFocusTo={() => uploadOpenerRef.current}
              onClose={() => setUploadFile(null)} onCreated={onCreated} onExisting={onExisting}
              onChooseAnother={() => fileInputRef.current?.click()} />
          </Suspense>
        </LazyErrorBoundary> : null}
        <DialogShell open={Boolean(removeTarget)} onOpenChange={(open) => { if (!open && !removing) setRemoveTarget(null); }}
          title={t("Xoá sách khỏi thư viện?")} description={removeTarget?.title}>
          <p className="text-muted">{t("Bản đồ học tập, đoạn chat và ghi chú của sách này sẽ bị xoá và không khôi phục được.")}{" "}
            {t("Tệp PDF gốc trên máy bạn không bị ảnh hưởng; thêm lại cùng tệp sẽ dùng lại kết quả AI đã lưu.")}</p>
          <div className="mt-5 flex justify-end gap-2">
            <button className="button-secondary" disabled={removing} onClick={() => setRemoveTarget(null)}>{t('Giữ lại')}</button>
            <button className="button-primary" disabled={removing} onClick={() => void removeBook()}>{removing ? t("Đang xoá…") : t("Xoá sách")}</button>
          </div>
        </DialogShell>
        {settingsDialogSeen ? <LazyErrorBoundary open={settingsOpen} onClose={() => setSettingsOpen(false)}
          returnFocusTo={() => settingsOpenerRef.current}
          title={t("Cài đặt")} message={t("Không tải được cài đặt.")}>
          <Suspense fallback={<DialogShell open={settingsOpen} onOpenChange={(open) => { if (!open) setSettingsOpen(false); }}
            title={t("Cài đặt")} description={t("Key được lưu trong tệp .env ở backend. Giao diện chỉ hiển thị trạng thái.")} wide
            returnFocusTo={() => settingsOpenerRef.current}>
            <p className="loading-line" role="status">{t('Đang tải cài đặt…')}</p>
          </DialogShell>}>
            <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} settings={settings} studyLanguage={workspace.study.language ?? null}
              returnFocusTo={() => settingsOpenerRef.current}
              models={models.models} book={activeBook} onUpdated={(updated) => { setLanguage(updated.app_language); setSettings(updated); notify(t("Đã lưu cài đặt.")); }}
              onReprocessed={() => { if (activeBook) void workspace.refreshWorkspace(activeBook.id); }} />
          </Suspense>
        </LazyErrorBoundary> : null}
        {activeBook && editPagesDialogSeen ? <LazyErrorBoundary open={editPagesOpen} onClose={() => setEditPagesOpen(false)}
          returnFocusTo={() => editPagesOpenerRef.current}
          title={t("Chỉnh trang AI đọc")} message={t("Không lấy được danh sách trang.")}>
          <Suspense fallback={<DialogShell open={editPagesOpen} onOpenChange={(open) => { if (!open) setEditPagesOpen(false); }}
            title={t("Chỉnh trang AI đọc")} description={t("Bạn có thể đổi quyết định trước lần phân tích tiếp. PDF gốc luôn được giữ nguyên.")} wide
            returnFocusTo={() => editPagesOpenerRef.current}>
            <p className="loading-line" role="status">{t('Đang tải các trang đã chọn…')}</p>
          </DialogShell>}>
            <EditPagesDialog open={editPagesOpen} book={activeBook} onClose={() => setEditPagesOpen(false)}
              returnFocusTo={() => editPagesOpenerRef.current}
              onSaved={(updated) => { workspace.setBook(updated); void workspace.refreshWorkspace(updated.id, true); notify(t("Đã cập nhật tập trang AI đọc.")); }} />
          </Suspense>
        </LazyErrorBoundary> : null}
      </div>
      <Toast.Root className="toast-root" open={Boolean(toastMessage)} onOpenChange={(open) => { if (!open) setToastMessage(""); }} duration={6000}>
        <Toast.Title>{toastMessage}</Toast.Title>
      </Toast.Root>
      <Toast.Viewport className="toast-viewport" />
    </Toast.Provider>
  );
}
