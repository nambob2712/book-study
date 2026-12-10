import { formatCost, formatNumber, localizeServerText } from "../locale";
import { useEffect, useMemo, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import pdfWorkerUrl from "../pdf-worker.ts?worker&url";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import { api } from "../api";
import type { Book, BookPages, Estimate } from "../types";
import DialogShell from "./DialogShell";
import PageWindowPager from "./PageWindowPager";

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
          if (active) setError(reason instanceof Error ? reason.message : "Could not get the page list.");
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
      setError(reason instanceof Error ? reason.message : "Could not get an estimate before saving.");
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
      setError(reason instanceof Error ? reason.message : "Could not save the page selection.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <DialogShell open={open} onOpenChange={(value) => { if (!value) onClose(); }}
        title="Edit pages AI reads" description="You can change this decision before the next analysis. The original PDF is always preserved." wide
        returnFocusTo={returnFocusTo}>
        <div className="dialog-body">
          {error ? <div className="notice-error" role="alert"><span>{error}</span>
            {!data ? <button className="button-secondary" onClick={() => setRetryKey((key) => key + 1)}>Retry</button> : null}
          </div> : null}
          {!data ? <p className="loading-line" role="status">Loading selected pages…</p> : (
            <>
              <section className="space-y-3">
                <h3 className="font-medium text-ink">Page range</h3>
                <div className="range-fields">
                  <label>From page<input type="number" min={1} max={toPage} value={fromPage}
                      onChange={(event) => setFromPage(Math.max(1, Math.min(toPage, Number(event.target.value) || 1)))} />
                  </label>
                  <label>To page<input type="number" min={fromPage} max={data.page_count} value={toPage}
                      onChange={(event) => setToPage(Math.max(fromPage, Math.min(data.page_count, Number(event.target.value) || fromPage)))} />
                  </label>
                </div>
              </section>
              <section className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-medium text-ink">Review pages</h3>
                    <p className="text-sm text-muted">Gray pages are excluded from AI. Click to change.</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <PageWindowPager pageCount={data.page_count} windowStart={windowStart} onWindowStart={setWindowStart} />
                  </div>
                </div>
                <Document file={"/api/books/" + encodeURIComponent(book.id) + "/pdf"} className="thumbnail-strip" suspense={false}
                  loading={<p className="text-sm text-muted">Showing pages…</p>}>
                  {visiblePages.map((page) => {
                    const info = pageInfo.get(page);
                    const omitted = excluded.has(page) || page < fromPage || page > toPage;
                    return (
                      <button key={page} type="button" className={"thumbnail-item " + (omitted ? "thumbnail-excluded" : "")}
                        aria-pressed={omitted}
                        aria-label={"Page " + page + (omitted ? ", excluded from AI" : ", AI will read")}
                        disabled={page < fromPage || page > toPage}
                        onClick={() => toggle(page)}
                        title={page < fromPage || page > toPage ? "Outside the page range" : info?.reason ? localizeServerText(info.reason) : "Click to change selection"}>
                        <Page pageNumber={page} width={90} renderTextLayer={false} renderAnnotationLayer={false}
                          loading={<span className="thumbnail-placeholder">{"Page "}{page}</span>} />
                        <span className="thumbnail-caption">{info?.label ? info.label + " · " : ""}PDF {page}</span>
                        {info?.label_uncertain ? <span className="thumbnail-uncertain">Printed page label uncertain</span> : null}
                        {info?.reason ? <span className="thumbnail-reason">{localizeServerText(info.reason)}</span> : null}
                      </button>
                    );
                  })}
                </Document>
              </section>
              <p className="add-summary font-medium text-ink">{"AI will read "}{formatNumber(includedPages.length)} / {formatNumber(data.page_count)}{" pages."}</p>
            </>
          )}
        </div>
        <div className="dialog-actions">
          <button className="button-secondary" onClick={onClose}>Cancel</button>
          <button ref={estimateButtonRef} className="button-primary" disabled={busy || !data || !changed || !includedPages.length || !book.ingest_model}
            onClick={showEstimate}>Review estimate and confirm</button>
        </div>
      </DialogShell>
      <DialogShell open={confirmOpen} onOpenChange={setConfirmOpen} title="Confirm new page selection"
        description="The study map may need reprocessing; unchanged chapters may reuse cached results."
        returnFocusTo={() => estimateButtonRef.current}>
        <div className="dialog-body space-y-3">
          <p>{"AI will read"} <strong>{formatNumber(includedPages.length)}</strong> {"original PDF pages."}</p>
          <p className="text-sm text-muted">{"Estimate for these pages: "}
            {typeof estimate?.cost_usd === "number" ? formatCost(estimate.cost_usd) : " cost not available"}. {"Actual cost may differ."}</p>
          {error ? <p className="notice-error" role="alert">{error}</p> : null}
        </div>
        <div className="dialog-actions">
          <button className="button-secondary" onClick={() => setConfirmOpen(false)}>Back</button>
          <button className="button-primary" disabled={busy || !estimate} onClick={save}>{busy ? "Saving…" : "Save page selection"}</button>
        </div>
      </DialogShell>
    </>
  );
}
