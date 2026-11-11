import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { formatDate, formatNumber, t } from "../locale";
import type { AppLanguage } from "../locale";
import type { Book, Chapter, RecallResponse } from "../types";

interface RecallViewProps {
  book: Book;
  chapter: Chapter;
  appLanguage: AppLanguage;
  onPageChange: (page: number) => void;
  onDraftChange: (open: boolean) => void;
  onPractised: () => void;
}

const statusLabels = { recalled: "Đã nhớ", partly: "Nhớ một phần", missed: "Chưa nhớ" };

function pageLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? `p. ${printed} (PDF ${page})` : `PDF ${page}`;
}

export default function RecallView({ book, chapter, appLanguage, onPageChange, onDraftChange, onPractised }: RecallViewProps) {
  const [recall, setRecall] = useState<RecallResponse | null>(null);
  const [draftOpen, setDraftOpen] = useState(true);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const resultHeadingRef = useRef<HTMLHeadingElement>(null);
  const focusResult = (): void => { requestAnimationFrame(() => resultHeadingRef.current?.focus()); };

  useEffect(() => {
    let active = true;
    setRecall(null);
    setError("");
    setDraftOpen(true);
    onDraftChange(true);
    api.recall(book.id, chapter.idx)
      .then((result) => {
        if (!active) return;
        setRecall(result);
        if (!result.available) { setDraftOpen(false); onDraftChange(false); }
      })
      .catch((reason: unknown) => {
        if (!active) return;
        setDraftOpen(false);
        onDraftChange(false);
        setError(reason instanceof Error ? reason.message : t("Không tải được bài nhớ lại tự do."));
      });
    return () => { active = false; };
  }, [book.id, book.page_revision, chapter.idx, appLanguage, onDraftChange]);

  const submit = async (): Promise<void> => {
    const answer = draft.trim();
    if (!answer || busy || !recall?.available) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.submitRecall(book.id, chapter.idx, answer);
      setRecall(result);
      setDraft("");
      setDraftOpen(false);
      onDraftChange(false);
      setAnnouncement(t("Đã đối chiếu bài nhớ lại."));
      focusResult();
      onPractised();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không chấm được bài nhớ lại tự do."));
      // A completed paid call may lose its HTTP response. Reconcile persisted attempts.
      try {
        const fresh = await api.recall(book.id, chapter.idx);
        setRecall(fresh);
        if (fresh.attempts.length > recall.attempts.length) {
          setDraft("");
          setDraftOpen(false);
          onDraftChange(false);
          onPractised();
          setError("");
          setAnnouncement(t("Đã đối chiếu bài nhớ lại."));
          focusResult();
        }
      } catch { /* Keep the draft and original error. */ }
    } finally {
      setBusy(false);
    }
  };

  const retryLoad = async (): Promise<void> => {
    setBusy(true);
    setError("");
    setDraftOpen(true);
    onDraftChange(true);
    try {
      const result = await api.recall(book.id, chapter.idx);
      setRecall(result);
      if (!result.available) { setDraftOpen(false); onDraftChange(false); }
    } catch (reason) {
      setDraftOpen(false);
      onDraftChange(false);
      setError(reason instanceof Error ? reason.message : t("Không tải được bài nhớ lại tự do."));
    } finally {
      setBusy(false);
    }
  };

  const toggleReminder = async (): Promise<void> => {
    if (!recall) return;
    setBusy(true);
    setError("");
    try {
      await api.setPracticeReminder(book.id, { kind: "chapter", chapter_idx: chapter.idx, question_id: null }, !recall.suppressed);
      setRecall({ ...recall, suppressed: !recall.suppressed });
      onPractised();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không đổi được lời nhắc ôn tập."));
    } finally {
      setBusy(false);
    }
  };

  const latest = recall?.attempts.at(-1);
  const isSolid = latest && latest.points.every((point) => point.status !== "missed");
  const startAgain = (): void => { setDraftOpen(true); onDraftChange(true); setError(""); };

  return <section className="recall-view" aria-label={t("Nhớ lại tự do")}>
    <div className="quiz-heading">
      <div><h4>{t("Nhớ lại tự do")}</h4><p className="text-muted">{t("Viết những gì bạn còn nhớ về chương, rồi đối chiếu từng điểm chính.")}</p></div>
    </div>
    <p className="sr-only" role="status">{announcement}</p>
    {!recall && !error ? <p className="loading-line" role="status">{t("Đang tải bài nhớ lại…")}</p> : null}
    {error ? <div className="notice-error quiz-notice" role="alert">{error}
      {!recall ? <button className="button-secondary" disabled={busy} onClick={() => void retryLoad()}>{t("Tải lại bài nhớ lại")}</button> : null}
    </div> : null}
    {recall && !recall.available ? <p className="notice-warning quiz-notice" role="status">{t("Chương này cần xử lý lại hoặc chưa có điểm chính với trang nguồn để nhớ lại tự do.")}</p> : null}
    {recall?.available && draftOpen ? <div className="quiz-answer-form recall-draft">
      <label className="field-label" htmlFor={`recall-answer-${chapter.idx}`}>{t("Bạn nhớ được những gì?")}</label>
      <textarea id={`recall-answer-${chapter.idx}`} rows={7} value={draft} disabled={busy} autoFocus
        onChange={(event) => setDraft(event.target.value)} />
      <div className="quiz-actions">
        <button className="button-primary" disabled={busy || !draft.trim()} onClick={() => void submit()}>{busy ? t("Đang đối chiếu…") : t("Đối chiếu với điểm chính")}</button>
        {latest ? <button className="button-subtle" disabled={busy} onClick={() => { setDraftOpen(false); onDraftChange(false); focusResult(); }}>{t("Hủy lần này")}</button> : null}
      </div>
    </div> : null}
    {recall?.available && !draftOpen && latest ? <div className="recall-result" aria-live="polite">
      <p className="text-muted text-sm">{t("Lần gần nhất: ")}{formatDate(latest.created_at)} · {formatNumber(recall.attempts.length)} {t("lượt đã làm")}</p>
      <p className="quiz-attempt-answer"><strong>{t("Bài làm của bạn")}: </strong>{latest.answer}</p>
      <h5 ref={resultHeadingRef} tabIndex={-1}>{t("Đối chiếu điểm chính")}</h5>
      <ul className="recall-points">{latest.points.map((point, index) => <li key={index}>
        <strong className={`recall-status recall-${point.status}`}>{t(statusLabels[point.status])}</strong>
        <span>{point.text}</span>
        <span className="citation-list">{point.citations.map((page) => <button className="citation-chip" key={page}
          onClick={() => onPageChange(page)}>{pageLabel(page, book.page_labels)}</button>)}</span>
      </li>)}</ul>
      {latest.contradictions.length ? <div className="recall-contradictions"><h6>{t("Điểm cần kiểm tra lại")}</h6><ul>{latest.contradictions.map((item, index) => <li key={index}>{item}</li>)}</ul></div> : null}
      <div className="quiz-actions recall-actions">
        <button className="button-primary" onClick={startAgain}>{t("Nhớ lại lần nữa")}</button>
        {isSolid ? <button className="button-subtle" disabled={busy} onClick={() => void toggleReminder()}>
          {recall.suppressed ? t("Bật nhắc lại") : t("Đã vững, thôi nhắc")}
        </button> : null}
      </div>
    </div> : null}
  </section>;
}
