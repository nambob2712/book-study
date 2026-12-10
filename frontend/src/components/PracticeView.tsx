import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { formatDate, formatNumber, GRADE_LABELS } from "../locale";
import type { Book, PracticeItem, PracticeResponse } from "../types";

interface PracticeViewProps {
  book: Book;
  refreshToken: number;
  onOpen: (item: PracticeItem) => void;
}

const itemKey = (item: PracticeItem): string => `${item.kind}:${item.chapter_idx}:${item.question_id ?? ""}`;

export default function PracticeView({ book, refreshToken, onOpen }: PracticeViewProps) {
  const [practice, setPractice] = useState<PracticeResponse | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let active = true;
    setPractice(null);
    setError("");
    api.practice(book.id).then((result) => { if (active) setPractice(result); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load the practice list."); });
    return () => { active = false; };
  }, [book.id, refreshToken]);

  const changeReminder = async (item: PracticeItem, suppressed: boolean): Promise<void> => {
    const key = itemKey(item);
    setBusy(key);
    setError("");
    try {
      setPractice(await api.setPracticeReminder(book.id, item, suppressed));
      requestAnimationFrame(() => headingRef.current?.focus());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not change the review reminder.");
    } finally {
      setBusy(null);
    }
  };

  const rows = (items: PracticeItem[], showReminder = false) => (
    <ul className="practice-list">
      {items.map((item) => <li className="practice-row" key={itemKey(item)}>
        <div className="practice-row-main">
          <button className="practice-open" onClick={() => onOpen(item)}>
            <span className="practice-kind">{item.kind === "question" ? "Question" : item.kind === "book_question" ? "The book's questions" : "Chapter recall"}</span>
            <strong>{item.title}</strong>
            <span className="practice-go" aria-hidden="true">Practise now ›</span>
          </button>
          <span className="text-muted text-sm">{formatDate(item.latest_at)}{item.grade ? ` · ${GRADE_LABELS[item.grade]}` : ""}</span>
          {item.stale ? <span className="text-muted text-sm">Sources are stale; regenerate the question before answering.</span> : null}
        </div>
        {showReminder ? <button className="button-subtle" disabled={busy !== null}
          onClick={() => void changeReminder(item, !item.suppressed)}>
          {item.suppressed ? "Turn reminders back on" : "Solid, stop reminding"}
        </button> : null}
      </li>)}
    </ul>
  );

  return <div className="practice-view">
    <div className="study-section-heading">
      <h2 ref={headingRef} tabIndex={-1}>Practise again</h2>
      <p>Practise weak items now. Solid items are due three days after the latest attempt.</p>
    </div>
    {error ? <div className="notice-error practice-error" role="alert">{error} <button className="button-secondary" onClick={() => { setError(""); setPractice(null); api.practice(book.id).then(setPractice).catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Could not load the practice list.")); }}>Retry</button></div> : null}
    {!practice && !error ? <p className="practice-empty loading-line" role="status">Loading practice list…</p> : null}
    {practice && !practice.not_solid.length && !practice.due.length && !practice.suppressed.length
      ? <p className="practice-empty" role="status">Nothing to practise yet. Use Check understanding in the Chapter tab; answers that are not solid yet appear here.</p> : null}
    {practice && (practice.not_solid.length || practice.due.length || practice.suppressed.length) ? <>
      <p className="sr-only" role="status">{formatNumber(practice.total_count)} {"items to practise again"}</p>
      <section className="practice-group" aria-labelledby="practice-not-solid">
        <h3 id="practice-not-solid">{"Not solid yet"} <span>({formatNumber(practice.not_solid.length)})</span></h3>
        {practice.not_solid.length ? rows(practice.not_solid) : <p className="practice-empty">Nothing in this group yet.</p>}
      </section>
      <section className="practice-group" aria-labelledby="practice-due">
        <h3 id="practice-due">{"Due for review"} <span>({formatNumber(practice.due.length)})</span></h3>
        {practice.due.length ? rows(practice.due, true) : <p className="practice-empty">Nothing is due yet.</p>}
        {practice.suppressed.length ? <div className="practice-suppressed">
          <h4>Reminders paused</h4>
          {rows(practice.suppressed, true)}
        </div> : null}
      </section>
    </> : null}
  </div>;
}
