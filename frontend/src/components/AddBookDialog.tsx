import { formatCost, formatNumber, localizeServerText, t } from "../locale";
import { useEffect, useMemo, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import pdfWorkerUrl from "../pdf-worker.ts?worker&url";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import { ApiError, api } from "../api";
import type { Estimate, Model, PreparedBook } from "../types";
import DialogShell from "./DialogShell";
import PageWindowPager from "./PageWindowPager";

pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface AddBookDialogProps {
  file: File | null;
  models: Model[];
  defaultIngestModel: string;
  onClose: () => void;
  onCreated: (id: string) => void;
  onExisting: (id: string, title?: string | null) => void;
  onChooseAnother: () => void;
  returnFocusTo?: () => HTMLElement | null;
}

function money(amount: number | undefined): string {
  return typeof amount === "number" ? formatCost(amount) : t("chưa có");
}

export default function AddBookDialog({
  file,
  models,
  defaultIngestModel,
  onClose,
  onCreated,
  onExisting,
  onChooseAnother,
  returnFocusTo,
}: AddBookDialogProps) {
  const [prepared, setPrepared] = useState<PreparedBook | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [fromPage, setFromPage] = useState(1);
  const [toPage, setToPage] = useState(1);
  const [excluded, setExcluded] = useState<Set<number>>(new Set());
  const [windowStart, setWindowStart] = useState(1);
  const [ingestModel, setIngestModel] = useState(defaultIngestModel);
  const [retryKey, setRetryKey] = useState(0);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [estimating, setEstimating] = useState(false);
  const [estimateError, setEstimateError] = useState("");
  const [estimateRetryKey, setEstimateRetryKey] = useState(0);
  const consumedTokenRef = useRef<string | null>(null);

  useEffect(() => {
    setIngestModel(defaultIngestModel);
  }, [defaultIngestModel]);

  useEffect(() => {
    if (!file) return;
    let active = true;
    let token: string | null = null;
    setPrepared(null);
    setEstimate(null);
    setError("");
    setErrorStatus(null);
    setBusy(true);
    // Let StrictMode cancel its initial effect before starting a request.
    queueMicrotask(() => {
      if (!active) return;
      api.prepare(file)
        .then((result) => {
          if (!active) {
            void api.discardPrepared(result.token).catch(() => {});
            return;
          }
          token = result.token;
          if (result.existing_book_id) {
            onExisting(result.existing_book_id, result.existing_title);
            return;
          }
          setPrepared(result);
          setEstimate(result.estimate ?? null);
          setFromPage(1);
          setToPage(result.page_count);
          setWindowStart(1);
          setExcluded(new Set(result.pages.filter((page) => page.suggested_exclude).map((page) => page.page)));
        })
        .catch((reason: unknown) => {
          if (active) {
            setError(reason instanceof Error ? reason.message : t("Không đọc được PDF này."));
            setErrorStatus(reason instanceof ApiError ? reason.status : null);
          }
        })
        .finally(() => {
          if (active) setBusy(false);
        });
    });
    return () => {
      active = false;
      if (token && token !== consumedTokenRef.current) void api.discardPrepared(token).catch(() => {});
    };
  }, [file, retryKey, onExisting]);

  const pageInfo = useMemo(
    () => new Map((prepared?.pages ?? []).map((page) => [page.page, page])),
    [prepared],
  );
  const visiblePages = useMemo(() => {
    if (!prepared) return [];
    const end = Math.min(prepared.page_count, windowStart + 11);
    return Array.from({ length: end - windowStart + 1 }, (_, index) => windowStart + index);
  }, [prepared, windowStart]);
  const includedPages = useMemo(() => {
    if (!prepared) return [];
    return Array.from({ length: toPage - fromPage + 1 }, (_, index) => fromPage + index)
      .filter((page) => !excluded.has(page));
  }, [prepared, fromPage, toPage, excluded]);
  const suggestedPages = prepared?.pages.filter((page) => page.suggested_exclude).map((page) => page.page) ?? [];
  const model = models.find((item) => item.id === ingestModel);

  useEffect(() => {
    if (!prepared || !ingestModel || !includedPages.length) return;
    let active = true;
    setEstimate(null);
    setEstimateError("");
    setEstimating(true);
    const timer = window.setTimeout(() => {
      api.prepareEstimate(prepared.token, ingestModel, includedPages)
        .then((result) => { if (active) setEstimate(result); })
        .catch((reason: unknown) => {
          if (active) setEstimateError(reason instanceof Error ? reason.message : t("Không tính được chi phí ước tính."));
        })
        .finally(() => { if (active) setEstimating(false); });
    }, 320);
    return () => { active = false; window.clearTimeout(timer); };
  }, [prepared, ingestModel, includedPages, estimateRetryKey]);

  const togglePage = (page: number): void => {
    setExcluded((previous) => {
      const next = new Set(previous);
      if (next.has(page)) next.delete(page);
      else next.add(page);
      return next;
    });
  };

  const nextSuggestion = (): void => {
    const next = suggestedPages.find((page) => page >= windowStart + 12) ?? suggestedPages[0];
    if (next) setWindowStart(Math.floor((next - 1) / 12) * 12 + 1);
  };

  const start = async (): Promise<void> => {
    if (!prepared || !includedPages.length || !model?.enabled) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.create(prepared.token, includedPages, ingestModel);
      consumedTokenRef.current = prepared.token;
      onCreated(result.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không thêm được sách."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <DialogShell
      open={Boolean(file)}
      onOpenChange={(open) => { if (!open) onClose(); }}
      title={t("Thêm sách PDF")}
      description={t("Kiểm tra những trang AI sẽ đọc. Các trang không chọn vẫn ở nguyên trong PDF.")}
      returnFocusTo={returnFocusTo}
      wide
    >
      <div className="dialog-body">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <p className="font-medium text-ink">{prepared?.title ?? file?.name}</p>
            <p className="text-sm text-muted">{prepared ? formatNumber(prepared.page_count) + t(" trang PDF") : error ? "" : t("Đang kiểm tra tệp…")}</p>
          </div>
          {prepared?.warning ? <p className="notice-warning" role="alert">{localizeServerText(prepared.warning, t("Có cảnh báo về PDF này."))}</p> : null}
        </div>

        {busy && !prepared ? <div className="loading-line" role="status">{t('Đang đọc trang và tìm gợi ý…')}</div> : null}
        {error ? (
          <div className="notice-error" role="alert">
            <span>{error}</span>
            {!prepared && errorStatus === 400 ? <button className="button-secondary" onClick={onChooseAnother}>{t("Chọn tệp khác")}</button> : null}
            {!prepared && errorStatus !== 400 ? <button className="button-secondary" onClick={() => setRetryKey((key) => key + 1)}>{t('Thử lại')}</button> : null}
          </div>
        ) : null}

        {prepared ? (
          <>
            <section className="space-y-3" aria-label={t("Dải trang cho AI")}>
              <div className="flex items-center justify-between">
                <h3 className="font-medium text-ink">{t('Dải trang AI đọc')}</h3>
                <span className="text-sm text-muted">{t('Trang PDF gốc')}</span>
              </div>
              <div className="range-fields">
                <label>{t('Từ trang')}<input
                    type="number" min={1} max={toPage} value={fromPage}
                    onChange={(event) => setFromPage(Math.max(1, Math.min(toPage, Number(event.target.value) || 1)))}
                  />
                </label>
                <label>{t('Đến trang')}<input
                    type="number" min={fromPage} max={prepared.page_count} value={toPage}
                    onChange={(event) => setToPage(Math.max(fromPage, Math.min(prepared.page_count, Number(event.target.value) || fromPage)))}
                  />
                </label>
              </div>
            </section>

            <section className="space-y-3" aria-label={t("Rà trang")}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-medium text-ink">{t('Rà trang sẽ bỏ khỏi phần AI đọc')}</h3>
                  <p className="text-sm text-muted">{t("Trang xám không vào AI. Nhấp để đổi.")}</p>
                </div>
                <div className="flex items-center gap-2">
                  {suggestedPages.length ? <button className="button-subtle" onClick={nextSuggestion}>{t('Gợi ý tiếp')}</button> : null}
                  <PageWindowPager pageCount={prepared.page_count} windowStart={windowStart} onWindowStart={setWindowStart} />
                </div>
              </div>
              <Document file={file} className="thumbnail-strip" suspense={false} loading={<p className="text-sm text-muted">{t('Đang tạo ảnh xem trang…')}</p>}>
                {visiblePages.map((page) => {
                  const info = pageInfo.get(page);
                  const outside = page < fromPage || page > toPage;
                  const excludedHere = excluded.has(page);
                  const omitted = excludedHere || outside;
                  return (
                    <button
                      key={page}
                      type="button"
                      className={"thumbnail-item " + (omitted ? "thumbnail-excluded" : "")}
                      aria-pressed={omitted}
                      aria-label={t("Trang ") + page + (omitted ? t(", không cho AI đọc") : t(", AI sẽ đọc"))}
                      disabled={outside}
                      onClick={() => togglePage(page)}
                      title={outside ? t("Ngoài dải trang") : info?.reason ? localizeServerText(info.reason) : t("Nhấp để đổi quyết định")}
                    >
                      <Page pageNumber={page} width={90} renderTextLayer={false} renderAnnotationLayer={false}
                        loading={<span className="thumbnail-placeholder">{t("Trang ")}{page}</span>} />
                      <span className="thumbnail-caption">{info?.label ? info.label + " · " : ""}PDF {page}</span>
                      
                      {info?.reason ? <span className="thumbnail-reason">{localizeServerText(info.reason)}</span> : null}
                    </button>
                  );
                })}
              </Document>
            </section>

          </>
        ) : null}
      </div>
      {prepared ? <section className="add-summary" aria-label={t("Ước tính")}>
        <div>
          <p className="font-medium text-ink">{t("AI sẽ đọc ")}{formatNumber(includedPages.length)} / {formatNumber(prepared.page_count)}{t(" trang")}</p>
          <p className="text-sm text-muted">{estimating ? t("Đang tính chi phí…") : t("Ước tính chi phí: ") + money(estimate?.cost_usd)}. {t("Chi phí thật phụ thuộc nội dung và model.")}</p>
          {estimateError ? <p className="text-sm text-danger" role="alert">{estimateError} <button className="button-secondary" onClick={() => setEstimateRetryKey((key) => key + 1)}>{t('Thử lại')}</button></p> : null}
        </div>
        <label className="field-label">{t('Model phân tích')}<select value={ingestModel} onChange={(event) => setIngestModel(event.target.value)}>
            {models.filter((item) => item.can_ingest).map((item) => (
              <option key={item.id} value={item.id} disabled={!item.enabled}>{item.label}{item.enabled ? "" : " · " + (item.reason ? localizeServerText(item.reason) : t("Chưa có key"))}</option>
            ))}
          </select>
        </label>
      </section> : null}
      <div className="dialog-actions">
        <button className="button-secondary" onClick={onClose}>{t('Hủy')}</button>
        <button className="button-primary" disabled={!prepared || busy || estimating || !estimate || !includedPages.length || !model?.enabled} onClick={start}>
          {busy && prepared ? t("Đang thêm…") : t("Bắt đầu đọc")}
        </button>
      </div>
    </DialogShell>
  );
}
