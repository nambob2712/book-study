import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { formatDate, formatNumber, RECALL_STATUS_LABELS } from "../locale";
import type { Book, Chapter, RecallResponse } from "../types";

interface RecallViewProps {
  book: Book;
  chapter: Chapter;
  onPageChange: (page: number) => void;
  onDraftChange: (open: boolean) => void;
  onPractised: () => void;
}

function pageLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? `p. ${printed} (PDF ${page})` : `PDF ${page}`;
}

export default function RecallView({ book, chapter, onPageChange, onDraftChange, onPractised }: RecallViewProps) {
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
        setError(reason instanceof Error ? reason.message : "Could not load free recall.");
      });
    return () => { active = false; };
  }, [book.id, book.page_revision, chapter.idx, onDraftChange]);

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
      setAnnouncement("Free recall compared.");
      focusResult();
      onPractised();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not compare the free recall answer.");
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
          setAnnouncement("Free recall compared.");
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
      setError(reason instanceof Error ? reason.message : "Could not load free recall.");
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
      setError(reason instanceof Error ? reason.message : "Could not change the review reminder.");
    } finally {
      setBusy(false);
    }
  };

  const latest = recall?.attempts.at(-1);
  const isSolid = latest && latest.points.every((point) => point.status !== "missed");
  const startAgain = (): void => { setDraftOpen(true); onDraftChange(true); setError(""); };

  return <section className="recall-view" aria-label="Free recall">
    <div className="quiz-heading">
      <div><h4>Free recall</h4><p className="text-muted">Write what you remember about the chapter, then compare each key point.</p></div>
    </div>
    <p className="sr-only" role="status">{announcement}</p>
    {!recall && !error ? <p className="loading-line" role="status">Loading free recall…</p> : null}
    {error ? <div className="notice-error quiz-notice" role="alert">{error}
      {!recall ? <button className="button-secondary" disabled={busy} onClick={() => void retryLoad()}>Reload free recall</button> : null}
    </div> : null}
    {recall && !recall.available ? <p className="notice-warning quiz-notice" role="status">This chapter needs reprocessing or has no source-backed key points for free recall.</p> : null}
    {recall?.available && draftOpen ? <div className="quiz-answer-form recall-draft">
      <label className="field-label" htmlFor={`recall-answer-${chapter.idx}`}>What do you remember?</label>
      <textarea id={`recall-answer-${chapter.idx}`} rows={7} value={draft} disabled={busy} autoFocus
        onChange={(event) => setDraft(event.target.value)} />
      <div className="quiz-actions">
        <button className="button-primary" disabled={busy || !draft.trim()} onClick={() => void submit()}>{busy ? "Comparing…" : "Compare with key points"}</button>
        {latest ? <button className="button-subtle" disabled={busy} onClick={() => { setDraftOpen(false); onDraftChange(false); focusResult(); }}>Cancel this attempt</button> : null}
      </div>
    </div> : null}
    {recall?.available && !draftOpen && latest ? <div className="recall-result" aria-live="polite">
      <p className="text-muted text-sm">{"Latest attempt: "}{formatDate(latest.created_at)} · {formatNumber(recall.attempts.length)} {"attempts"}</p>
      <p className="quiz-attempt-answer"><strong>{"Your response"}: </strong>{latest.answer}</p>
      <h5 ref={resultHeadingRef} tabIndex={-1}>Key point comparison</h5>
      <ul className="recall-points">{latest.points.map((point, index) => <li key={index}>
        <strong className={`recall-status recall-${point.status}`}>{RECALL_STATUS_LABELS[point.status]}</strong>
        <span>{point.text}</span>
        <span className="citation-list">{point.citations.map((page) => <button className="citation-chip" key={page}
          onClick={() => onPageChange(page)}>{pageLabel(page, book.page_labels)}</button>)}</span>
      </li>)}</ul>
      {latest.contradictions.length ? <div className="recall-contradictions"><h6>Statements to check again</h6><ul>{latest.contradictions.map((item, index) => <li key={index}>{item}</li>)}</ul></div> : null}
      <div className="quiz-actions recall-actions">
        <button className="button-primary" onClick={startAgain}>Recall again</button>
        {isSolid ? <button className="button-subtle" disabled={busy} onClick={() => void toggleReminder()}>
          {recall.suppressed ? "Turn reminders back on" : "Solid, stop reminding"}
        </button> : null}
      </div>
    </div> : null}
  </section>;
}
