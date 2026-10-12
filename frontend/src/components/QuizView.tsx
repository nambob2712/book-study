import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { formatDate, formatMoney, formatNumber, languageName, t } from "../locale";
import type { AppLanguage } from "../locale";
import type { Annotation, Book, Chapter, CitationDetail, QuizAttempt, QuizEstimate, QuizQuestion, QuizResponse } from "../types";

interface QuizViewProps {
  book: Book;
  chapter: Chapter;
  appLanguage: AppLanguage;
  annotations: Annotation[];
  onCitation: (citation: CitationDetail) => void;
  onSaveAttempt: (question: QuizQuestion, attempt: QuizAttempt) => Promise<void>;
  onPractised: () => void;
  focusQuestionId?: number | null;
}

const levelLabels = {
  recall: "Ghi nhớ",
  explain: "Giải thích",
  apply: "Áp dụng",
};

const gradeLabels = {
  correct: "Đúng",
  partly: "Một phần",
  not_yet: "Chưa đạt",
};

function answerKey(questionId: number, stage: "initial" | "follow_up", parentAttemptId?: number): string {
  return stage === "follow_up" ? `${questionId}:follow_up:${parentAttemptId}` : `${questionId}:initial`;
}

function pageLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

function sourceIsCurrent(question: QuizQuestion, chapter: Chapter, book: Book, stale: boolean): boolean {
  const citation = question.citation;
  if (stale || !citation?.verified || !citation.cited_text?.trim()) return false;
  if (!Number.isInteger(citation.page_start) || !Number.isInteger(citation.page_end)
    || citation.page_start > citation.page_end || citation.page < citation.page_start || citation.page > citation.page_end
    || citation.page_start < chapter.page_start || citation.page_end > chapter.page_end) return false;
  const citedPages = citation.pages?.length
    ? citation.pages
    : Array.from({ length: citation.page_end - citation.page_start + 1 }, (_, offset) => citation.page_start + offset);
  if (citedPages.some((page) => !Number.isInteger(page) || page < chapter.page_start || page > chapter.page_end
    || (book.included_pages && !book.included_pages.includes(page)))) return false;
  return true;
}

export default function QuizView({ book, chapter, appLanguage, annotations, onCitation, onSaveAttempt, onPractised, focusQuestionId }: QuizViewProps) {
  const [quiz, setQuiz] = useState<QuizResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [estimate, setEstimate] = useState<QuizEstimate | null>(null);
  const [estimating, setEstimating] = useState(false);
  const [confirmation, setConfirmation] = useState<"initial" | "regenerate" | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [retrying, setRetrying] = useState<Record<number, boolean>>({});
  const [selectedAttempts, setSelectedAttempts] = useState<Record<number, number>>({});
  const [error, setError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const [saveError, setSaveError] = useState<{ id: number; message: string } | null>(null);
  const [savingId, setSavingId] = useState<number | null>(null);
  const estimateHeadingRef = useRef<HTMLHeadingElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const initialEstimateButtonRef = useRef<HTMLButtonElement>(null);
  const regenerationButtonRef = useRef<HTMLButtonElement>(null);
  const focusQuestion = (id: number): void => {
    requestAnimationFrame(() => document.getElementById("quiz-question-" + id)?.focus());
  };
  useEffect(() => { if (confirmation) estimateHeadingRef.current?.focus(); }, [confirmation]);

  const load = async (): Promise<void> => {
    setLoading(true);
    setError("");
    try {
      setQuiz(await api.quiz(book.id, chapter.idx));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không tải được bài kiểm tra."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    setLoading(true);
    setQuiz(null);
    setEstimate(null);
    setConfirmation(null);
    setError("");
    api.quiz(book.id, chapter.idx)
      .then((result) => { if (active) { setQuiz(result); setLoading(false); } })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : t("Không tải được bài kiểm tra."));
          setLoading(false);
        }
      });
    return () => { active = false; };
  }, [book.id, book.page_revision, chapter.idx, appLanguage]);

  useEffect(() => {
    if (quiz && focusQuestionId != null) document.getElementById("quiz-question-" + focusQuestionId)?.focus();
  }, [quiz?.generation?.id, focusQuestionId]);

  const showEstimate = async (mode: "initial" | "regenerate"): Promise<void> => {
    if (estimating || busy) return;
    setEstimating(true);
    setEstimate(null);
    setConfirmation(mode);
    setError("");
    try {
      setEstimate(await api.quizEstimate(book.id, chapter.idx));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không lấy được ước tính bài kiểm tra."));
    } finally {
      setEstimating(false);
    }
  };

  const generate = async (): Promise<void> => {
    if (!confirmation || !estimate || busy) return;
    setBusy("generate");
    setError("");
    try {
      setQuiz(await api.generateQuiz(book.id, chapter.idx, confirmation === "regenerate"));
      setConfirmation(null);
      setEstimate(null);
      setDrafts({});
      setRetrying({});
      setSelectedAttempts({});
      requestAnimationFrame(() => headingRef.current?.focus());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không tạo được bài kiểm tra."));
      // A lost HTTP response may follow a completed paid call. Read persisted state before another request.
      try { setQuiz(await api.quiz(book.id, chapter.idx)); } catch { /* Keep the original error. */ }
      setConfirmation(null);
      setEstimate(null);
    } finally {
      setBusy(null);
    }
  };

  const grade = async (question: QuizQuestion, stage: "initial" | "follow_up", parentAttemptId?: number): Promise<void> => {
    if (stage === "follow_up" && parentAttemptId == null) return;
    const key = answerKey(question.id, stage, parentAttemptId);
    const answer = drafts[key]?.trim();
    if (!answer || busy) return;
    setBusy(key);
    setError("");
    setAnnouncement("");
    try {
      const fresh = await api.gradeQuiz(book.id, chapter.idx, question.id, answer, stage, parentAttemptId);
      setQuiz(fresh);
      setDrafts((current) => ({ ...current, [key]: "" }));
      if (stage === "initial") {
        setRetrying((current) => ({ ...current, [question.id]: false }));
        setSelectedAttempts((current) => { const next = { ...current }; delete next[question.id]; return next; });
      }
      const result = fresh.generation?.questions.find((item) => item.id === question.id)?.attempts.at(-1);
      setAnnouncement(t("Đã chấm câu trả lời.") + (result ? " " + t(gradeLabels[result.grade]) + "." : ""));
      focusQuestion(question.id);
      onPractised();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không chấm được câu trả lời."));
      try {
        const fresh = await api.quiz(book.id, chapter.idx);
        setQuiz(fresh);
        const after = fresh.generation?.questions.find((item) => item.id === question.id)?.attempts ?? [];
        if (after.some((attempt) => !question.attempts.some((old) => old.id === attempt.id)
          && attempt.stage === stage && (stage === "initial" || attempt.parent_attempt_id === parentAttemptId))) {
          setDrafts((current) => ({ ...current, [key]: "" }));
          if (stage === "initial") {
            setRetrying((current) => ({ ...current, [question.id]: false }));
            setSelectedAttempts((current) => { const next = { ...current }; delete next[question.id]; return next; });
          }
          setError("");
          setAnnouncement(t("Đã chấm câu trả lời."));
          focusQuestion(question.id);
          onPractised();
        }
      } catch { /* Keep the draft and original error. */ }
    } finally {
      setBusy(null);
    }
  };

  const toggleReminder = async (question: QuizQuestion): Promise<void> => {
    const key = "reminder:" + question.id;
    setBusy(key);
    setError("");
    try {
      await api.setPracticeReminder(book.id, { kind: "question", chapter_idx: chapter.idx, question_id: question.id }, !question.remind_suppressed);
      setQuiz((current) => current?.generation ? { ...current, generation: { ...current.generation,
        questions: current.generation.questions.map((item) => item.id === question.id ? { ...item, remind_suppressed: !item.remind_suppressed } : item),
      } } : current);
      onPractised();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không đổi được lời nhắc ôn tập."));
    } finally {
      setBusy(null);
    }
  };

  const saveAttempt = async (question: QuizQuestion, attempt: QuizAttempt): Promise<void> => {
    if (savingId !== null) return;
    setSavingId(attempt.id);
    setSaveError(null);
    try {
      await onSaveAttempt(question, attempt);
    } catch (reason) {
      setSaveError({ id: attempt.id, message: reason instanceof Error ? reason.message : t("Không lưu được bài làm vào Ghi chú.") });
    } finally {
      setSavingId(null);
    }
  };

  const generation = quiz?.generation;
  const questions = generation?.questions ?? [];
  const showSource = (question: QuizQuestion): boolean => sourceIsCurrent(question, chapter, book, generation?.stale_reason === "pages");

  return (
    <section className="quiz-view" aria-label={t("Kiểm tra mức hiểu") }>
      <div className="quiz-heading">
        <div>
          <h4 ref={headingRef} tabIndex={-1}>{t("Kiểm tra mức hiểu")}</h4>
          <p className="text-muted">{t("Tự trả lời trước khi xem nguồn và đáp án mẫu. Kết quả chấm chỉ để ôn tập.")}</p>
        </div>
        {generation ? <button ref={regenerationButtonRef} className="button-secondary" disabled={Boolean(busy) || estimating}
          onClick={() => void showEstimate("regenerate")}>{t("Tạo lại câu hỏi")}</button> : null}
      </div>
      {loading ? <p role="status" className="text-muted">{t("Đang tải bài kiểm tra…")}</p> : null}
      <p className="sr-only" role="status">{announcement}</p>
      {!loading && error ? <div className="notice-error quiz-notice" role="alert"><span>{error}</span>
        <button className="button-secondary" onClick={() => void load()}>{t("Tải lại bài kiểm tra")}</button>
      </div> : null}
      {!loading && !generation && !quiz && !error ? <button className="button-secondary" onClick={() => void load()}>{t("Tải lại bài kiểm tra")}</button> : null}
      {!loading && quiz && !generation ? (
        <div className="quiz-start">
          <p>{t("Chưa có câu hỏi cho chương này. AI sẽ đề xuất một câu ghi nhớ, một câu giải thích và một câu áp dụng; câu thiếu nguồn hỗ trợ sẽ bị loại.")}</p>
          {!confirmation ? <button ref={initialEstimateButtonRef} className="button-primary" disabled={Boolean(busy)} onClick={() => void showEstimate("initial")}>{t("Xem ước tính tạo câu hỏi")}</button> : null}
        </div>
      ) : null}
      {confirmation ? (
        <div className="quiz-estimate" role="group" aria-label={t("Xác nhận chi phí bài kiểm tra")}>
          <h5 ref={estimateHeadingRef} tabIndex={-1}>{confirmation === "regenerate" ? t("Tạo lại bộ câu hỏi") : t("Tạo bộ câu hỏi đầu tiên")}</h5>
          {estimating ? <p role="status">{t("Đang tính chi phí ước tính…")}</p> : null}
          {estimate ? <>
            <p>{estimate.model_id} · {formatNumber(estimate.prompt_tokens)} {t("token đầu vào ước tính")}</p>
            <p><strong>{t("Chi phí thường gặp (ước tính): ")}</strong>{formatMoney(estimate.estimated_cost_usd, 6)}</p>
            <p><strong>{t("Trần chi phí dự phòng: ")}</strong>{formatMoney(estimate.reservation_bound_usd, 6)}</p>
            <p className="text-muted">{t("Chi phí thường gặp tính ba lượt tạo, hai lượt đọc cache nếu đủ điều kiện và ba lượt kiểm tra nguồn; trần dự phòng gồm thử lại. Chi phí thực tế dựa trên token provider báo.")}</p>
          </> : null}
          <div className="quiz-actions">
            <button className="button-secondary" disabled={busy === "generate"} onClick={() => {
              setConfirmation(null); setEstimate(null);
              requestAnimationFrame(() => (generation ? regenerationButtonRef.current : initialEstimateButtonRef.current)?.focus());
            }}>{t("Hủy")}</button>
            {estimate ? <button className="button-primary" disabled={Boolean(busy)} onClick={() => void generate()}>{busy === "generate" ? t("Đang tạo câu hỏi…") : t("Xác nhận tạo câu hỏi")}</button> : null}
            {!estimating && !estimate ? <button className="button-secondary" onClick={() => void showEstimate(confirmation)}>{t("Thử lại ước tính")}</button> : null}
          </div>
        </div>
      ) : null}
      {busy === "generate" ? <p role="status" className="text-muted">{t("Đang tạo câu hỏi có nguồn…")}</p> : null}
      {generation ? <>
        <p className="quiz-provenance">{t("Bộ câu hỏi bằng ")}{languageName(generation.language)} · {t("Đã giữ ")}{formatNumber(generation.survived_count ?? questions.length)}/3 · {t("Đã loại ")}{formatNumber(generation.dropped_count)} {t(appLanguage === "en" && generation.dropped_count === 1 ? "câu (số ít)." : "câu.")}</p>
        {generation.language !== appLanguage ? <div className="notice-warning quiz-notice" role="status">{t("Bộ câu hỏi này dùng ngôn ngữ cũ. Tạo lại nếu muốn dùng ngôn ngữ ứng dụng hiện tại.")}</div> : null}
        {generation.stale_reason === "pages" ? <div className="notice-warning quiz-notice" role="status">{t("Tập trang AI đọc đã đổi. Nguồn của bộ câu hỏi này đã cũ; hãy tạo lại trước khi trả lời.")}</div> : null}
        {!questions.length && !generation.stale ? <p className="text-muted">{t("Không giữ được câu hỏi nào trong ba mức dự kiến.")}</p> : null}
        <ol className="quiz-question-list">
          {questions.map((question, index) => {
            const initials = question.attempts.filter((attempt) => attempt.stage === "initial");
            const latestInitial = initials.at(-1);
            const latestAttempt = question.attempts.at(-1);
            const latestCycleId = latestAttempt?.stage === "follow_up" ? latestAttempt.parent_attempt_id : latestAttempt?.id;
            const initial = initials.find((attempt) => attempt.id === selectedAttempts[question.id])
              ?? initials.find((attempt) => attempt.id === latestCycleId) ?? latestInitial;
            const followUp = question.attempts.find((attempt) => attempt.stage === "follow_up" && attempt.parent_attempt_id === initial?.id);
            const isLatestCycle = initial?.id === latestCycleId;
            const isRetrying = Boolean(retrying[question.id]);
            const cited = showSource(question);
            return <li key={question.id} className="quiz-question">
              <div className="quiz-question-meta"><span>{formatNumber(index + 1)}. {t(levelLabels[question.level] ?? question.level)}</span></div>
              <h4 id={"quiz-question-" + question.id} aria-level={5} tabIndex={-1}>{question.question}</h4>
              {initials.length > 0 && !isRetrying ? <div className="quiz-history" role="group" aria-label={t("Lịch sử bài làm")}>
                <span>{t("Lịch sử bài làm")}</span>
                {initials.map((attempt, attemptIndex) => {
                  const paired = question.attempts.find((item) => item.stage === "follow_up" && item.parent_attempt_id === attempt.id);
                  const result = paired ?? attempt;
                  const label = `${t("Lượt")} ${formatNumber(attemptIndex + 1)} · ${t(gradeLabels[result.grade])} · ${formatDate(result.created_at)}`;
                  const mark = result.grade === "correct" ? "●" : result.grade === "partly" ? "◐" : "○";
                  return <button key={attempt.id} className="quiz-history-dot" title={label} data-date={label}
                    aria-label={label} aria-pressed={initial?.id === attempt.id}
                    onClick={() => setSelectedAttempts((current) => ({ ...current, [question.id]: attempt.id }))}>{mark}</button>;
                })}
              </div> : null}
              {latestInitial && !generation.stale && !isRetrying ? <div className="quiz-actions">
                <button className="button-secondary" disabled={Boolean(busy)} onClick={() => {
                  setRetrying((current) => ({ ...current, [question.id]: true }));
                  setDrafts((current) => ({ ...current, [answerKey(question.id, "initial")]: "" }));
                  setAnnouncement("");
                }}>{t("Trả lời lại")}</button>
                {isLatestCycle && latestAttempt?.grade === "correct" ? <button className="button-subtle" disabled={Boolean(busy)} onClick={() => void toggleReminder(question)}>
                  {question.remind_suppressed ? t("Bật nhắc lại") : t("Đã vững, thôi nhắc")}
                </button> : null}
              </div> : null}
              {(!latestInitial || isRetrying) && !generation.stale ? <div className="quiz-answer-form">
                <label className="field-label" htmlFor={"quiz-answer-" + question.id}>{t("Câu trả lời của bạn")}</label>
                <textarea id={"quiz-answer-" + question.id} rows={3} value={drafts[answerKey(question.id, "initial")] ?? ""} autoFocus={isRetrying}
                  disabled={Boolean(busy)} onChange={(event) => setDrafts((current) => ({ ...current, [answerKey(question.id, "initial")]: event.target.value }))} />
                <div className="quiz-actions"><button className="button-primary" disabled={Boolean(busy) || !drafts[answerKey(question.id, "initial")]?.trim()}
                  onClick={() => void grade(question, "initial")}>{busy === answerKey(question.id, "initial") ? t("Đang chấm…") : t("Chấm câu trả lời")}</button>
                  {isRetrying ? <button className="button-subtle" disabled={Boolean(busy)} onClick={() => { setRetrying((current) => ({ ...current, [question.id]: false })); focusQuestion(question.id); }}>{t("Hủy lần này")}</button> : null}
                </div>
              </div> : null}
              {initial && !isRetrying ? <div className="quiz-result" aria-live="polite">
                {[initial, followUp].filter((attempt): attempt is QuizAttempt => Boolean(attempt)).map((attempt) => {
                  const saved = annotations.some((annotation) => annotation.source === "quiz_answer" && annotation.quiz_attempt_id === attempt.id);
                  return <div className="quiz-attempt" key={attempt.id}>
                    <p className="quiz-attempt-label">{attempt.stage === "follow_up" ? t("Trả lời câu hỏi thêm") : t("Bài làm của bạn")}</p>
                    <p className="quiz-attempt-answer">{attempt.answer}</p>
                    <p><strong>{t(gradeLabels[attempt.grade] ?? attempt.grade)}.</strong> {attempt.feedback}</p>
                    {(attempt.grade === "partly" || attempt.grade === "not_yet") && cited ? <div className="quiz-actions">
                      <button className="button-subtle" disabled={saved || savingId !== null || !cited} onClick={() => void saveAttempt(question, attempt)}>
                        {saved ? t("Đã lưu vào Ghi chú") : savingId === attempt.id ? t("Đang lưu…") : t("Lưu bài làm vào Ghi chú")}
                      </button>
                      {saveError?.id === attempt.id ? <span className="text-danger" role="alert">{saveError.message}</span> : null}
                    </div> : null}
                  </div>;
                })}
                {!generation.stale && initial.follow_up_question && !followUp ? <div className="quiz-answer-form quiz-follow-up">
                  <label className="field-label" htmlFor={"quiz-follow-up-" + question.id}>{t("Câu hỏi thêm: ")}{initial.follow_up_question}</label>
                  <textarea key={initial.id} id={"quiz-follow-up-" + question.id} rows={3} value={drafts[answerKey(question.id, "follow_up", initial.id)] ?? ""}
                    disabled={Boolean(busy)} onChange={(event) => setDrafts((current) => ({ ...current, [answerKey(question.id, "follow_up", initial.id)]: event.target.value }))} />
                  <button className="button-primary" disabled={Boolean(busy) || !drafts[answerKey(question.id, "follow_up", initial.id)]?.trim()}
                    onClick={() => void grade(question, "follow_up", initial.id)}>{busy === answerKey(question.id, "follow_up", initial.id) ? t("Đang chấm…") : t("Trả lời thêm một lần")}</button>
                </div> : null}
                <div className="quiz-reference">
                  <p><strong>{t("Đáp án tham khảo:")}</strong> {question.model_answer}</p>
                  <p><strong>{t("Tiêu chí chấm:")}</strong> {question.rubric}</p>
                  {cited ? <div className="quiz-source">
                    <p className="quiz-source-heading">{t("Đoạn nguồn trong sách")}</p>
                    <blockquote>{question.citation.cited_text}</blockquote>
                    <button className="citation-chip" onClick={() => onCitation(question.citation)}
                      title={t("Mở và tô sáng đoạn nguồn trên ") + pageLabel(question.citation.page, book.page_labels)}>
                      {pageLabel(question.citation.page, book.page_labels)}
                    </button>
                  </div> : <p className="text-muted">{t("Nguồn không còn hợp lệ với tập trang hiện tại.")}</p>}
                </div>
              </div> : null}
            </li>;
          })}
        </ol>
      </> : null}
    </section>
  );
}
