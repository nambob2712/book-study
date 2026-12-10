import { useEffect, useEffectEvent, useRef, useState } from "react";
import { api } from "../api";
import { CANDIDATE_KIND_LABELS, DECONSTRUCT_KIND_LABELS, formatMoney, formatNumber, GRADE_LABELS, languageName } from "../locale";
import type { Book, Chapter, CitationDetail, DeconstructCandidate, DeconstructEstimate, DeconstructExample, DeconstructSession, DeconstructSummary } from "../types";

interface Props {
  book: Book;
  chapter: Chapter;
  initialExample: { page: number; text: string; nonce: number } | null;
  onSelectionConsumed: (nonce: number) => void;
  onCitation: (citation: CitationDetail) => void;
}

function pageLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

export default function DeconstructView({ book, chapter, initialExample, onSelectionConsumed, onCitation }: Props) {
  const [candidates, setCandidates] = useState<DeconstructCandidate[]>([]);
  const [sessions, setSessions] = useState<DeconstructSummary[]>([]);
  const [example, setExample] = useState<DeconstructExample | null>(null);
  const [estimate, setEstimate] = useState<DeconstructEstimate | null>(null);
  const [session, setSession] = useState<DeconstructSession | null>(null);
  const [stepIndex, setStepIndex] = useState(0);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<"estimate" | "generate" | "grade" | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [gradeAnnouncement, setGradeAnnouncement] = useState("");
  const headingRef = useRef<HTMLHeadingElement>(null);
  const estimateHeadingRef = useRef<HTMLHeadingElement>(null);
  const estimateTriggerRef = useRef<HTMLButtonElement>(null);
  const stepHeadingRef = useRef<HTMLHeadingElement>(null);
  const listRef = useRef<HTMLButtonElement>(null);
  const entryEpoch = useRef(0);

  const refresh = async (openLatest: boolean): Promise<void> => {
    setLoading(true);
    setError("");
    try {
      const result = await api.deconstruct(book.id, chapter.idx);
      setCandidates(result.candidates);
      setSessions(result.sessions);
      if (openLatest && result.sessions.length) {
        const latest = await api.deconstructSession(book.id, chapter.idx, result.sessions[0].id);
        setSession(latest);
        const firstUnanswered = latest.steps.findIndex((step) => !step.attempts.length);
        setStepIndex(firstUnanswered < 0 ? Math.max(0, latest.steps.length - 1) : firstUnanswered);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load deconstruction sessions.");
    } finally {
      setLoading(false);
    }
  };

  // Fired when the chapter or its page set changes. A pending selection is opened by
  // openSelection below, so the latest session is only reopened when there is none.
  const enterChapter = useEffectEvent(() => {
    entryEpoch.current += 1;
    setExample(null);
    setSession(null);
    setEstimate(null);
    setNotice("");
    setGradeAnnouncement("");
    void refresh(!initialExample);
  });

  // Fired once per new PDF selection (identified by its nonce).
  const openSelection = useEffectEvent(() => {
    if (!initialExample) return;
    entryEpoch.current += 1;
    setExample({ page: initialExample.page, example: initialExample.text,
      source_kind: "selection" });
    setSession(null);
    setEstimate(null);
    setError("");
    setNotice("");
    setGradeAnnouncement("");
    setBusy(null);
    setLoading(false);
    headingRef.current?.focus();
    onSelectionConsumed(initialExample.nonce);
  });

  useEffect(() => {
    enterChapter();
  }, [book.id, book.page_revision, chapter.idx]);

  const selectionNonce = initialExample?.nonce;
  useEffect(() => {
    if (selectionNonce !== undefined) openSelection();
  }, [selectionNonce]);

  const choose = (candidate: DeconstructCandidate): void => {
    entryEpoch.current += 1;
    setExample({ page: candidate.page, example: candidate.text, source_kind: "candidate" });
    setSession(null);
    setEstimate(null);
    setError("");
    setNotice("");
    setGradeAnnouncement("");
    setBusy(null);
    headingRef.current?.focus();
  };

  const showEstimate = async (): Promise<void> => {
    if (!example || busy) return;
    const epoch = entryEpoch.current;
    setBusy("estimate");
    setError("");
    setEstimate(null);
    try {
      const next = await api.deconstructEstimate(book.id, chapter.idx, example);
      if (entryEpoch.current === epoch) setEstimate(next);
    } catch (reason) {
      if (entryEpoch.current === epoch) setError(reason instanceof Error ? reason.message : "Could not get the estimate.");
    } finally {
      if (entryEpoch.current === epoch) setBusy(null);
    }
  };

  const generate = async (): Promise<void> => {
    if (!example || !estimate || busy) return;
    const epoch = entryEpoch.current;
    setBusy("generate");
    setError("");
    setNotice("");
    try {
      const result = await api.generateDeconstruct(book.id, chapter.idx, example, estimate.page_revision);
      if (entryEpoch.current !== epoch) return;
      setEstimate(null);
      if (result.session) {
        setSession(result.session);
        setStepIndex(0);
        setExample(null);
        setDraft("");
        await refresh(false);
      } else {
        setNotice("Fewer than two steps had valid sources; no session was saved. Dropped " + formatNumber(result.dropped_count) + ".");
      }
    } catch (reason) {
      if (entryEpoch.current === epoch) {
        setError(reason instanceof Error ? reason.message : "Could not generate the session.");
        await refresh(false);
      }
    } finally {
      if (entryEpoch.current === epoch) setBusy(null);
    }
  };

  const open = async (summary: DeconstructSummary): Promise<void> => {
    entryEpoch.current += 1;
    const epoch = entryEpoch.current;
    setLoading(true);
    setError("");
    try {
      const opened = await api.deconstructSession(book.id, chapter.idx, summary.id);
      if (entryEpoch.current !== epoch) return;
      setSession(opened);
      setExample(null);
      setEstimate(null);
      const firstUnanswered = opened.steps.findIndex((step) => !step.attempts.length);
      setStepIndex(firstUnanswered < 0 ? Math.max(0, opened.steps.length - 1) : firstUnanswered);
      headingRef.current?.focus();
    } catch (reason) {
      if (entryEpoch.current === epoch) setError(reason instanceof Error ? reason.message : "Could not open the session.");
    } finally {
      if (entryEpoch.current === epoch) setLoading(false);
    }
  };

  const grade = async (): Promise<void> => {
    const step = session?.steps[stepIndex];
    const answer = draft.trim();
    if (!session || !step || !answer || busy) return;
    setBusy("grade");
    setError("");
    setGradeAnnouncement("");
    try {
      const graded = await api.gradeDeconstruct(book.id, chapter.idx, session.id, step.id, answer);
      setSession(graded);
      const newest = graded.steps[stepIndex]?.attempts.at(-1);
      if (newest) setGradeAnnouncement(GRADE_LABELS[newest.grade] + ". " + newest.feedback + " " + "The model answer and source passage are now available below.");
      setDraft("");
      requestAnimationFrame(() => stepHeadingRef.current?.focus());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not grade the answer.");
      try { setSession(await api.deconstructSession(book.id, chapter.idx, session.id)); } catch { /* Keep the original error. */ }
    } finally {
      setBusy(null);
    }
  };

  const step = session?.steps[stepIndex];
  useEffect(() => { if (estimate) estimateHeadingRef.current?.focus(); }, [estimate]);
  useEffect(() => {
    if (session?.id) stepHeadingRef.current?.focus();
  }, [session?.id, stepIndex]);
  const answered = Boolean(step?.attempts.length);
  const currentSource = session?.stale_reason !== "pages" && step?.citation?.verified
    && step.citation.pages?.every((page) => book.included_pages?.includes(page) ?? true);

  return <section className="deconstruct-view" aria-label="Deconstruct example">
    <div className="quiz-heading">
      <div><h4 ref={headingRef} tabIndex={-1}>Deconstruct example</h4>
        <p className="text-muted">Work backward from a finished example to the concepts that make it work.</p></div>
      {(session || example) ? <button className="button-secondary" onClick={() => {
        entryEpoch.current += 1;
        setSession(null); setExample(null); setEstimate(null); setNotice("");
        window.requestAnimationFrame(() => (listRef.current ?? headingRef.current)?.focus());
      }}>Examples and sessions</button> : null}
    </div>
    {loading ? <p role="status" className="text-muted">Loading deconstruction sessions…</p> : null}
    {error ? <div className="notice-error quiz-notice" role="alert"><span>{error}</span>
      <button className="button-secondary" onClick={() => void refresh(false)}>Reload</button></div> : null}
    {notice ? <p role="status" className="notice-warning quiz-notice">{notice}</p> : null}
    {!session && !example && !loading ? <>
      <h5>Suggested examples in this chapter</h5>
      {candidates.length ? <ol className="deconstruct-list">{candidates.map((candidate, index) =>
        <li key={candidate.page + ":" + index}>
          <button ref={index === 0 ? listRef : undefined} className="deconstruct-row" onClick={() => choose(candidate)}>
            <span>{CANDIDATE_KIND_LABELS[candidate.kind]} · {pageLabel(candidate.page, book.page_labels)}</span>
            <span className="deconstruct-excerpt">{candidate.text}</span>
          </button>
        </li>)}</ol>
        : <p className="text-muted">No suggested examples found. Select text in the PDF and choose Deconstruct.</p>}
      <h5>Saved sessions</h5>
      {sessions.length ? <ol className="deconstruct-list">{sessions.map((item) =>
        <li key={item.id}><button className="deconstruct-row" onClick={() => void open(item)}>
          <span>{pageLabel(item.example_page, book.page_labels)} · {formatNumber(item.answered_count)}/{formatNumber(item.step_count)} {"steps answered"}</span>
          <span className="deconstruct-excerpt">{item.example_text}</span>
        </button></li>)}</ol> : <p className="text-muted">No sessions have been saved for this chapter.</p>}
    </> : null}
    {example && !session ? <div className="deconstruct-entry">
      <p><strong>Selected example</strong> · {pageLabel(example.page, book.page_labels)}</p>
      <pre className="deconstruct-excerpt">{example.example}</pre>
      {!estimate ? <button ref={estimateTriggerRef} className="button-primary" disabled={Boolean(busy)} onClick={() => void showEstimate()}>
        {busy === "estimate" ? "Calculating estimate…" : "Review deconstruction estimate"}</button> : null}
      {estimate ? <div className="quiz-estimate" role="group" aria-label="Confirm deconstruction cost">
        <h5 ref={estimateHeadingRef} tabIndex={-1}>Confirm session generation</h5>
        <p>{estimate.model_id} · {formatNumber(estimate.prompt_tokens)} {"estimated input tokens"}</p>
        <p><strong>{"Typical cost (estimate): "}</strong>{formatMoney(estimate.estimated_cost_usd, 6)}</p>
        <p><strong>{"Conservative cost bound: "}</strong>{formatMoney(estimate.reservation_bound_usd, 6)} · {"available: "}{formatMoney(estimate.available_spend_usd, 6)}</p>
        <p className="text-muted">The typical cost assumes one Sonnet generation and four Haiku source checks; the bound includes JSON repair and retries. Actual cost follows provider-reported tokens.</p>
        {!estimate.can_admit ? <p role="alert" className="text-danger">The current budget limit cannot admit this session. Open Settings to review the limit.</p> : null}
        <div className="quiz-actions"><button className="button-secondary" disabled={Boolean(busy)} onClick={() => { setEstimate(null); requestAnimationFrame(() => estimateTriggerRef.current?.focus()); }}>Cancel</button>
          <button className="button-primary" disabled={Boolean(busy) || !estimate.can_admit} onClick={() => void generate()}>{busy === "generate" ? "Generating session…" : "Confirm session generation"}</button></div>
      </div> : null}
      {busy === "generate" ? <p role="status">Generating cited steps…</p> : null}
    </div> : null}
    {session && step ? <div className="deconstruct-session">
      <p className="sr-only" role="status">{gradeAnnouncement}</p>
      <p className="quiz-provenance">{languageName(session.language)} · {formatNumber(session.steps.length)} {"steps kept"} · {formatNumber(session.dropped_count)} {"steps dropped"}</p>
      {session.stale_reason === "pages" ? <p role="status" className="notice-warning quiz-notice">The page selection changed. This session has no current sources; create a new one.</p> : null}
      {session.stale_reason === "language" ? <p role="status" className="notice-warning quiz-notice">The app language changed. This session remains saved; create a new one to continue answering.</p> : null}
      <div className="deconstruct-step-nav" aria-label="Step navigation">
        <button className="button-secondary" disabled={stepIndex === 0} onClick={() => { setStepIndex(stepIndex - 1); setDraft(""); setGradeAnnouncement(""); }}>Previous step</button>
        <span>{"Step "}{formatNumber(stepIndex + 1)}/{formatNumber(session.steps.length)}</span>
        <button className="button-secondary" disabled={!answered || stepIndex >= session.steps.length - 1}
          onClick={() => { setStepIndex(stepIndex + 1); setDraft(""); setGradeAnnouncement(""); }}>Next step</button>
      </div>
      <h5 ref={stepHeadingRef} tabIndex={-1} aria-label={"Step " + formatNumber(stepIndex + 1) + ": " + DECONSTRUCT_KIND_LABELS[step.kind] + ": " + step.question}>{DECONSTRUCT_KIND_LABELS[step.kind]}: {step.question}</h5>
      {!session.stale ? <div className="quiz-answer-form">
        <label className="field-label" htmlFor={"deconstruct-answer-" + step.id}>{answered ? "Try answering again" : "Your answer"}</label>
        <textarea id={"deconstruct-answer-" + step.id} rows={4} value={draft} disabled={Boolean(busy)} onChange={(event) => setDraft(event.target.value)} />
        <button className="button-primary" disabled={Boolean(busy) || !draft.trim()} onClick={() => void grade()}>{busy === "grade" ? "Grading…" : "Grade answer"}</button>
      </div> : null}
      {step.attempts.map((attempt, index) => <div className="quiz-attempt" key={attempt.id}>
        <p className="quiz-attempt-label">{"Attempt "}{formatNumber(index + 1)}</p>
        <p className="quiz-attempt-answer">{attempt.answer}</p>
        <p><strong>{GRADE_LABELS[attempt.grade]}.</strong> {attempt.feedback}</p>
      </div>)}
      {answered ? <div className="quiz-reference">
        <p><strong>Model answer:</strong> {step.model_answer}</p>
        <p><strong>Grading rubric:</strong> {step.rubric}</p>
        {currentSource && step.citation ? <div className="quiz-source"><p className="quiz-source-heading">Source passage in the book</p>
          <blockquote>{step.citation.cited_text}</blockquote>
          <button className="citation-chip" onClick={() => onCitation(step.citation!)}>{pageLabel(step.citation.page_start, book.page_labels)}</button>
        </div> : <p className="text-muted">The source is no longer valid for the current page selection.</p>}
      </div> : null}
      {session.complete && session.stale_reason !== "pages" ? <div className="deconstruct-trail">
        <h5>Basis concepts to revisit</h5>
        {session.trail.length ? <ol>{session.trail.map((item, index) => <li key={index}>
          <span>{item.concept}</span> <button className="citation-chip" onClick={() => onCitation(item.citation)}>{pageLabel(item.citation.page_start, book.page_labels)}</button>
        </li>)}</ol> : <p>No basis concept passed the source check in this session.</p>}
      </div> : null}
    </div> : null}
  </section>;
}
