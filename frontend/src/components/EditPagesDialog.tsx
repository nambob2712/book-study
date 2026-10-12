import { formatMoney, formatNumber, localizeServerText, t } from "../locale";
import { useEffect, useMemo, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import { api } from "../api";
import type { Book, BookPages, Estimate } from "../types";
import DialogShell from "./DialogShell";

pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface EditPagesDialogProps {
  open: boolean;
  book: Book;
  onClose: () => void;
  onSaved: (book: Book) => void;
  returnFocusTo?: () => HTMLElement | null;
}

export default function EditPagesDialog({ open, book, onClose, onSaved, returnFocusTo }: EditPagesDialogProps) {
  const [data, setData] = useState<BookPages | null>(null);
  const [fromPage, setFromPage] = useState(1);
  const [toPage, setToPage] = useState(1);
  const [excluded, setExcluded] = useState<Set<number>>(new Set());
  const [windowStart, setWindowStart] = useState(1);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [retryKey, setRetryKey] = useState(0);
  const estimateButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    let active = true;
    setData(null);
    setError("");
    setBusy(true);
    // Let StrictMode cancel its initial effect before starting a request.
    queueMicrotask(() => {
      if (!active) return;
      api.bookPages(book.id)
        .then((result) => {
          if (!active) return;
          const included = new Set(result.included_pages);
          const start = Math.min(...result.included_pages);
          const end = Math.max(...result.included_pages);
          setFromPage(Number.isFinite(start) ? start : 1);
          setToPage(Number.isFinite(end) ? end : result.page_count);
          setExcluded(new Set(Array.from({ length: result.page_count }, (_, index) => index + 1).filter((page) => !included.has(page))));
          setWindowStart(1);
          setData(result);
        })
        .catch((reason: unknown) => {
          if (active) setError(reason instanceof Error ? reason.message : t("Không lấy được danh sách trang."));
        })
        .finally(() => {
          if (active) setBusy(false);
        });
    });
    return () => { active = false; };
  }, [open, book.id, retryKey]);

  const pageInfo = useMemo(() => new Map((data?.pages ?? []).map((page) => [page.page, page])), [data]);
  const includedPages = useMemo(() => {
    if (!data) return [];
    return Array.from({ length: toPage - fromPage + 1 }, (_, index) => fromPage + index)
      .filter((page) => !excluded.has(page));
  }, [data, fromPage, toPage, excluded]);
  const visiblePages = useMemo(() => {
    if (!data) return [];
    return Array.from({ length: Math.min(12, data.page_count - windowStart + 1) }, (_, index) => windowStart + index);
  }, [data, windowStart]);
  const changed = data ? includedPages.join(",") !== data.included_pages.join(",") : false;

  const toggle = (page: number): void => {
    setExcluded((previous) => {
      const next = new Set(previous);
      if (next.has(page)) next.delete(page);
      else next.add(page);
      return next;
    });
  };

  const showEstimate = async (): Promise<void> => {
    if (!book.ingest_model || !includedPages.length || !changed) return;
    setBusy(true);
    setError("");
    try {
      setEstimate(await api.estimate(book.id, book.ingest_model, includedPages));
      setConfirmOpen(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không lấy được ước tính trước khi lưu."));
    } finally {
      setBusy(false);
    }
  };

  const save = async (): Promise<void> => {
    setBusy(true);
    setError("");
    try {
      const updated = await api.updateBookPages(book.id, includedPages);
      setConfirmOpen(false);
      onSaved(updated);
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không lưu được tập trang."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <DialogShell open={open} onOpenChange={(value) => { if (!value) onClose(); }}
        title={t("Chỉnh trang AI đọc")} description={t("Bạn có thể đổi quyết định trước lần phân tích tiếp. PDF gốc luôn được giữ nguyên.")} wide
        returnFocusTo={returnFocusTo}>
        <div className="dialog-body">
          {error ? <div className="notice-error" role="alert"><span>{error}</span>
            {!data ? <button className="button-secondary" onClick={() => setRetryKey((key) => key + 1)}>{t('Thử lại')}</button> : null}
          </div> : null}
          {!data ? <p className="loading-line" role="status">{t('Đang tải các trang đã chọn…')}</p> : (
            <>
              <section className="space-y-3">
                <h3 className="font-medium text-ink">{t('Dải trang')}</h3>
                <div className="range-fields">
                  <label>{t('Từ trang')}<input type="number" min={1} max={toPage} value={fromPage}
                      onChange={(event) => setFromPage(Math.max(1, Math.min(toPage, Number(event.target.value) || 1)))} />
                  </label>
                  <label>{t('Đến trang')}<input type="number" min={fromPage} max={data.page_count} value={toPage}
                      onChange={(event) => setToPage(Math.max(fromPage, Math.min(data.page_count, Number(event.target.value) || fromPage)))} />
                  </label>
                </div>
                <div className="range-pair">
                  <input aria-label={t("Từ trang")} type="range" min={1} max={data.page_count} value={fromPage}
                    onChange={(event) => setFromPage(Math.min(toPage, Number(event.target.value)))} />
                  <input aria-label={t("Đến trang")} type="range" min={1} max={data.page_count} value={toPage}
                    onChange={(event) => setToPage(Math.max(fromPage, Number(event.target.value)))} />
                </div>
              </section>
              <section className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-medium text-ink">{t('Rà trang')}</h3>
                  <div className="flex items-center gap-2">
                    <button className="button-subtle" disabled={windowStart <= 1} onClick={() => setWindowStart(Math.max(1, windowStart - 12))}>{t('Trước')}</button>
                    <span className="text-sm text-muted">{windowStart}–{Math.min(data.page_count, windowStart + 11)}</span>
                    <button className="button-subtle" disabled={windowStart + 12 > data.page_count} onClick={() => setWindowStart(windowStart + 12)}>{t("Sau")}</button>
                  </div>
                </div>
                <label className="flex items-center gap-2 text-sm text-muted">{t("Xem quanh trang")}
                  <input className="page-jump" type="number" min={1} max={data.page_count} value={windowStart}
                    onChange={(event) => {
                      const page = Math.max(1, Math.min(data.page_count, Number(event.target.value) || 1));
                      setWindowStart(Math.floor((page - 1) / 12) * 12 + 1);
                    }} />
                </label>
                <Document file={"/api/books/" + encodeURIComponent(book.id) + "/pdf"} className="thumbnail-strip"
                  loading={<p className="text-sm text-muted">{t('Đang hiện trang…')}</p>}>
                  {visiblePages.map((page) => {
                    const info = pageInfo.get(page);
                    const omitted = excluded.has(page) || page < fromPage || page > toPage;
                    return (
                      <button key={page} type="button" className={"thumbnail-item " + (omitted ? "thumbnail-excluded" : "")}
                        aria-pressed={omitted}
                        aria-label={t("Trang ") + page + (omitted ? t(", không cho AI đọc") : t(", AI sẽ đọc"))}
                        disabled={page < fromPage || page > toPage}
                        onClick={() => toggle(page)}
                        title={page < fromPage || page > toPage ? t("Ngoài dải trang") : info?.reason ? localizeServerText(info.reason) : t("Nhấp để đổi quyết định")}>
                        <Page pageNumber={page} width={90} renderTextLayer={false} renderAnnotationLayer={false}
                          loading={<span className="thumbnail-placeholder">{t("Trang ")}{page}</span>} />
                        <span className="thumbnail-caption">{info?.label ? info.label + " · " : ""}PDF {page}</span>
                        {info?.label_uncertain ? <span className="thumbnail-uncertain">{t('Nhãn in chưa chắc')}</span> : null}
                        {info?.reason ? <span className="thumbnail-reason">{localizeServerText(info.reason)}</span> : null}
                      </button>
                    );
                  })}
                </Document>
                <p className="text-sm text-muted">{t("Trang xám không vào AI. Nhấp để đổi; PDF gốc không bị sửa.")}</p>
              </section>
              <p className="add-summary font-medium text-ink">{t("AI sẽ đọc ")}{formatNumber(includedPages.length)} / {formatNumber(data.page_count)}{t(" trang.")}</p>
            </>
          )}
        </div>
        <div className="dialog-actions">
          <button className="button-secondary" onClick={onClose}>{t('Hủy')}</button>
          <button ref={estimateButtonRef} className="button-primary" disabled={busy || !data || !changed || !includedPages.length || !book.ingest_model}
            onClick={showEstimate}>{t('Xem ước tính và xác nhận')}</button>
        </div>
      </DialogShell>
      <DialogShell open={confirmOpen} onOpenChange={setConfirmOpen} title={t("Xác nhận tập trang mới")}
        description={t("Bản đồ học có thể cần xử lý lại; chương không đổi có thể dùng kết quả đã cache.")}
        returnFocusTo={() => estimateButtonRef.current}>
        <div className="dialog-body space-y-3">
          <p>{t('AI sẽ đọc')} <strong>{formatNumber(includedPages.length)}</strong> {t('trang PDF gốc.')}</p>
          <p className="text-sm text-muted">{t("Ước tính cho tập trang này: ")}{typeof estimate?.tokens === "number" ? formatNumber(estimate.tokens) : t("chưa có")} token ·
            {typeof estimate?.cost_usd === "number" ? " " + formatMoney(estimate.cost_usd) : t(" chưa có chi phí")}. {t("Chi phí thực tế có thể khác.")}</p>
          {error ? <p className="notice-error" role="alert">{error}</p> : null}
        </div>
        <div className="dialog-actions">
          <button className="button-secondary" onClick={() => setConfirmOpen(false)}>{t('Quay lại')}</button>
          <button className="button-primary" disabled={busy || !estimate} onClick={save}>{busy ? t("Đang lưu…") : t("Lưu tập trang")}</button>
        </div>
      </DialogShell>
    </>
  );
}
