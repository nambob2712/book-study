import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { formatMoney, formatNumber, languageName, t } from "../locale";
import type { AppLanguage } from "../locale";
import type { Book, Chapter, CitationDetail, DeconstructCandidate, DeconstructEstimate, DeconstructExample, DeconstructSession, DeconstructSummary } from "../types";

interface Props {
  book: Book;
  chapter: Chapter;
  appLanguage: AppLanguage;
  initialExample: { page: number; text: string; nonce: number } | null;
  onSelectionConsumed: (nonce: number) => void;
  onCitation: (citation: CitationDetail) => void;
}

const kindLabels = { result: "Kết quả", parts: "Thành phần", basis: "Nền tảng", change: "Thay đổi" };
const gradeLabels = { correct: "Đúng", partly: "Một phần", not_yet: "Chưa đạt" };
const candidateLabels = { code: "Đoạn mã", shell: "Lệnh tương tác", worked: "Ví dụ có lời giải" };

function pageLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

export default function DeconstructView({ book, chapter, appLanguage, initialExample, onSelectionConsumed, onCitation }: Props) {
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
      setError(reason instanceof Error ? reason.message : t("Không tải được phiên mổ xẻ."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    entryEpoch.current += 1;
    setExample(null);
    setSession(null);
    setEstimate(null);
    setNotice("");
    setGradeAnnouncement("");
    void refresh(!initialExample);
    // A new selection is handled below after the chapter data loads.
  }, [book.id, book.page_revision, chapter.idx, appLanguage]);

  useEffect(() => {
    if (!initialExample) return;
    entryEpoch.current += 1;
    setExample({ page: initialExample.page, example: initialExample.text,
      source_kind: "selection", language: appLanguage });
    setSession(null);
    setEstimate(null);
    setError("");
    setNotice("");
    setGradeAnnouncement("");
    setBusy(null);
    setLoading(false);
    headingRef.current?.focus();
    onSelectionConsumed(initialExample.nonce);
  }, [initialExample?.nonce]);

  const choose = (candidate: DeconstructCandidate): void => {
    entryEpoch.current += 1;
    setExample({ page: candidate.page, example: candidate.text, source_kind: "candidate", language: appLanguage });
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
      if (entryEpoch.current === epoch) setError(reason instanceof Error ? reason.message : t("Không lấy được ước tính."));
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
        setNotice(t("Ít hơn hai bước có nguồn hợp lệ; phiên chưa được lưu. Đã loại ") + formatNumber(result.dropped_count) + ".");
      }
    } catch (reason) {
      if (entryEpoch.current === epoch) {
        setError(reason instanceof Error ? reason.message : t("Không tạo được phiên mổ xẻ."));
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
      if (entryEpoch.current === epoch) setError(reason instanceof Error ? reason.message : t("Không mở được phiên mổ xẻ."));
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
      if (newest) setGradeAnnouncement(t(gradeLabels[newest.grade]) + ". " + newest.feedback + " " + t("Đáp án và đoạn nguồn đã được mở bên dưới."));
      setDraft("");
      requestAnimationFrame(() => stepHeadingRef.current?.focus());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không chấm được câu trả lời."));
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

  return <section className="deconstruct-view" aria-label={t("Mổ xẻ ví dụ")}>
    <div className="quiz-heading">
      <div><h4 ref={headingRef} tabIndex={-1}>{t("Mổ xẻ ví dụ")}</h4>
        <p className="text-muted">{t("Đi ngược từ ví dụ hoàn chỉnh đến khái niệm làm nó hoạt động.")}</p></div>
      {(session || example) ? <button className="button-secondary" onClick={() => {
        entryEpoch.current += 1;
        setSession(null); setExample(null); setEstimate(null); setNotice("");
        window.requestAnimationFrame(() => (listRef.current ?? headingRef.current)?.focus());
      }}>{t("Danh sách ví dụ và phiên")}</button> : null}
    </div>
    {loading ? <p role="status" className="text-muted">{t("Đang tải phiên mổ xẻ…")}</p> : null}
    {error ? <div className="notice-error quiz-notice" role="alert"><span>{error}</span>
      <button className="button-secondary" onClick={() => void refresh(false)}>{t("Tải lại")}</button></div> : null}
    {notice ? <p role="status" className="notice-warning quiz-notice">{notice}</p> : null}
    {!session && !example && !loading ? <>
      <h5>{t("Ví dụ gợi ý trong chương")}</h5>
      {candidates.length ? <ol className="deconstruct-list">{candidates.map((candidate, index) =>
        <li key={candidate.page + ":" + index}>
          <button ref={index === 0 ? listRef : undefined} className="deconstruct-row" onClick={() => choose(candidate)}>
            <span>{t(candidateLabels[candidate.kind])} · {pageLabel(candidate.page, book.page_labels)}</span>
            <span className="deconstruct-excerpt">{candidate.text}</span>
          </button>
        </li>)}</ol>
        : <p className="text-muted">{t("Chưa tìm thấy ví dụ gợi ý. Hãy chọn một đoạn trong PDF rồi bấm Mổ xẻ.")}</p>}
      <h5>{t("Các phiên đã lưu")}</h5>
      {sessions.length ? <ol className="deconstruct-list">{sessions.map((item) =>
        <li key={item.id}><button className="deconstruct-row" onClick={() => void open(item)}>
          <span>{pageLabel(item.example_page, book.page_labels)} · {formatNumber(item.answered_count)}/{formatNumber(item.step_count)} {t("bước đã trả lời")}</span>
          <span className="deconstruct-excerpt">{item.example_text}</span>
        </button></li>)}</ol> : <p className="text-muted">{t("Chưa có phiên nào trong chương này.")}</p>}
    </> : null}
    {example && !session ? <div className="deconstruct-entry">
      <p><strong>{t("Ví dụ đã chọn")}</strong> · {pageLabel(example.page, book.page_labels)}</p>
      <pre className="deconstruct-excerpt">{example.example}</pre>
      {!estimate ? <button ref={estimateTriggerRef} className="button-primary" disabled={Boolean(busy)} onClick={() => void showEstimate()}>
        {busy === "estimate" ? t("Đang tính ước tính…") : t("Xem ước tính mổ xẻ")}</button> : null}
      {estimate ? <div className="quiz-estimate" role="group" aria-label={t("Xác nhận chi phí mổ xẻ")}>
        <h5 ref={estimateHeadingRef} tabIndex={-1}>{t("Xác nhận tạo phiên")}</h5>
        <p>{estimate.model_id} · {formatNumber(estimate.prompt_tokens)} {t("token đầu vào ước tính")}</p>
        <p><strong>{t("Chi phí thường gặp (ước tính): ")}</strong>{formatMoney(estimate.estimated_cost_usd, 6)}</p>
        <p><strong>{t("Trần chi phí dự phòng: ")}</strong>{formatMoney(estimate.reservation_bound_usd, 6)} · {t("còn khả dụng: ")}{formatMoney(estimate.available_spend_usd, 6)}</p>
        <p className="text-muted">{t("Chi phí thường gặp tính một lượt tạo bằng Sonnet và bốn lượt kiểm tra nguồn bằng Haiku; trần dự phòng gồm sửa JSON và thử lại. Chi phí thực tế dựa trên token provider báo.")}</p>
        {!estimate.can_admit ? <p role="alert" className="text-danger">{t("Giới hạn ngân sách hiện không đủ để bắt đầu phiên này. Mở Cài đặt để xem giới hạn.")}</p> : null}
        <div className="quiz-actions"><button className="button-secondary" disabled={Boolean(busy)} onClick={() => { setEstimate(null); requestAnimationFrame(() => estimateTriggerRef.current?.focus()); }}>{t("Hủy")}</button>
          <button className="button-primary" disabled={Boolean(busy) || !estimate.can_admit} onClick={() => void generate()}>{busy === "generate" ? t("Đang tạo phiên…") : t("Xác nhận tạo phiên")}</button></div>
      </div> : null}
      {busy === "generate" ? <p role="status">{t("Đang tạo các bước có nguồn…")}</p> : null}
    </div> : null}
    {session && step ? <div className="deconstruct-session">
      <p className="sr-only" role="status">{gradeAnnouncement}</p>
      <p className="quiz-provenance">{languageName(session.language)} · {formatNumber(session.steps.length)} {t("bước được giữ")} · {formatNumber(session.dropped_count)} {t("bước bị loại")}</p>
      {session.stale_reason === "pages" ? <p role="status" className="notice-warning quiz-notice">{t("Tập trang đã đổi. Phiên cũ không còn nguồn hiện hành; hãy tạo phiên mới.")}</p> : null}
      {session.stale_reason === "language" ? <p role="status" className="notice-warning quiz-notice">{t("Ngôn ngữ đã đổi. Phiên cũ được giữ; hãy tạo phiên mới để tiếp tục trả lời.")}</p> : null}
      <div className="deconstruct-step-nav" aria-label={t("Điều hướng các bước")}>
        <button className="button-secondary" disabled={stepIndex === 0} onClick={() => { setStepIndex(stepIndex - 1); setDraft(""); setGradeAnnouncement(""); }}>{t("Bước trước")}</button>
        <span>{t("Bước ")}{formatNumber(stepIndex + 1)}/{formatNumber(session.steps.length)}</span>
        <button className="button-secondary" disabled={!answered || stepIndex >= session.steps.length - 1}
          onClick={() => { setStepIndex(stepIndex + 1); setDraft(""); setGradeAnnouncement(""); }}>{t("Bước tiếp")}</button>
      </div>
      <h5 ref={stepHeadingRef} tabIndex={-1} aria-label={t("Bước ") + formatNumber(stepIndex + 1) + ": " + t(kindLabels[step.kind]) + ": " + step.question}>{t(kindLabels[step.kind])}: {step.question}</h5>
      {!session.stale ? <div className="quiz-answer-form">
        <label className="field-label" htmlFor={"deconstruct-answer-" + step.id}>{answered ? t("Thử trả lời lại") : t("Câu trả lời của bạn")}</label>
        <textarea id={"deconstruct-answer-" + step.id} rows={4} value={draft} disabled={Boolean(busy)} onChange={(event) => setDraft(event.target.value)} />
        <button className="button-primary" disabled={Boolean(busy) || !draft.trim()} onClick={() => void grade()}>{busy === "grade" ? t("Đang chấm…") : t("Chấm câu trả lời")}</button>
      </div> : null}
      {step.attempts.map((attempt, index) => <div className="quiz-attempt" key={attempt.id}>
        <p className="quiz-attempt-label">{t("Lần trả lời ")}{formatNumber(index + 1)}</p>
        <p className="quiz-attempt-answer">{attempt.answer}</p>
        <p><strong>{t(gradeLabels[attempt.grade])}.</strong> {attempt.feedback}</p>
      </div>)}
      {answered ? <div className="quiz-reference">
        <p><strong>{t("Đáp án tham khảo:")}</strong> {step.model_answer}</p>
        <p><strong>{t("Tiêu chí chấm:")}</strong> {step.rubric}</p>
        {currentSource && step.citation ? <div className="quiz-source"><p className="quiz-source-heading">{t("Đoạn nguồn trong sách")}</p>
          <blockquote>{step.citation.cited_text}</blockquote>
          <button className="citation-chip" onClick={() => onCitation(step.citation!)}>{pageLabel(step.citation.page_start, book.page_labels)}</button>
        </div> : <p className="text-muted">{t("Nguồn không còn hợp lệ với tập trang hiện tại.")}</p>}
      </div> : null}
      {session.complete && session.stale_reason !== "pages" ? <div className="deconstruct-trail">
        <h5>{t("Khái niệm nền tảng cần xem lại")}</h5>
        {session.trail.length ? <ol>{session.trail.map((item, index) => <li key={index}>
          <span>{item.concept}</span> <button className="citation-chip" onClick={() => onCitation(item.citation)}>{pageLabel(item.citation.page_start, book.page_labels)}</button>
        </li>)}</ol> : <p>{t("Không có khái niệm nền tảng nào vượt qua kiểm tra nguồn trong phiên này.")}</p>}
      </div> : null}
    </div> : null}
  </section>;
}
