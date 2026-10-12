import { useEffect, useState } from "react";
import { api } from "../api";
import { formatDate, formatNumber, t } from "../locale";
import type { Annotation, Book, BookQuestion, BookQuestionsResponse, Chapter, CitationDetail, QuizAttempt } from "../types";

interface Props {
  book: Book;
  chapter: Chapter;
  annotations: Annotation[];
  open: boolean;
  focusQuestionId: number | null;
  onToggle: () => void;
  onPageChange: (page: number) => void;
  onCitation: (citation: CitationDetail) => void;
  onSaveAttempt: (question: BookQuestion, attempt: QuizAttempt) => Promise<void>;
  onPractised: () => void;
}

const gradeLabels = { correct: "Đúng", partly: "Một phần", not_yet: "Chưa đạt" };

function pageLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

function answerKey(id: number, stage: "initial" | "follow_up", parentId?: number): string {
  return `${id}:${stage}:${parentId ?? ""}`;
}

export default function BookQuestionsView({ book, chapter, annotations, open, focusQuestionId,
  onToggle, onPageChange, onCitation, onSaveAttempt, onPractised }: Props) {
  const [result, setResult] = useState<BookQuestionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [retrying, setRetrying] = useState<Record<number, boolean>>({});
  const [selectedAttempts, setSelectedAttempts] = useState<Record<number, number>>({});
  const [saveError, setSaveError] = useState<{ id: number; message: string } | null>(null);
  const [savingId, setSavingId] = useState<number | null>(null);
  const focusQuestion = (id: number): void => {
    requestAnimationFrame(() => document.getElementById("book-question-" + id)?.focus());
  };

  const load = async (): Promise<void> => {
    setLoading(true);
    setError("");
    try { setResult(await api.bookQuestions(book.id, chapter.idx)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : t("Không tải được câu hỏi của sách.")); }
    finally { setLoading(false); }
  };

  useEffect(() => {
    let active = true;
    setLoading(true);
    setResult(null);
    setError("");
    api.bookQuestions(book.id, chapter.idx)
      .then((fresh) => { if (active) { setResult(fresh); setLoading(false); } })
      .catch((reason: unknown) => { if (active) {
        setError(reason instanceof Error ? reason.message : t("Không tải được câu hỏi của sách."));
        setLoading(false);
      } });
    return () => { active = false; };
  }, [book.id, book.page_revision, chapter.idx, chapter.status]);

  useEffect(() => {
    if (open && result && focusQuestionId !== null) {
      document.getElementById("book-question-" + focusQuestionId)?.focus();
    }
  }, [open, focusQuestionId, result?.questions.length]);

  const grade = async (question: BookQuestion, stage: "initial" | "follow_up", parentId?: number): Promise<void> => {
    if (stage === "follow_up" && parentId == null) return;
    const key = answerKey(question.id, stage, parentId);
    const answer = drafts[key]?.trim();
    if (!answer || busy) return;
    setBusy(key);
    setError("");
    setAnnouncement("");
    try {
      const fresh = await api.gradeBookQuestion(book.id, chapter.idx, question.id, answer, stage, parentId);
      setResult(fresh);
      setDrafts((current) => ({ ...current, [key]: "" }));
      if (stage === "initial") {
        setRetrying((current) => ({ ...current, [question.id]: false }));
        setSelectedAttempts((current) => { const next = { ...current }; delete next[question.id]; return next; });
      }
      const attempt = fresh.questions.find((item) => item.id === question.id)?.attempts.at(-1);
      setAnnouncement(t("Đã chấm câu trả lời.") + (attempt ? " " + t(gradeLabels[attempt.grade]) + "." : ""));
      focusQuestion(question.id);
      onPractised();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không chấm được câu trả lời."));
      // A completed paid call can lose its HTTP response; reload before allowing another attempt.
      try {
        const fresh = await api.bookQuestions(book.id, chapter.idx);
        setResult(fresh);
        const after = fresh.questions.find((item) => item.id === question.id)?.attempts ?? [];
        if (after.some((attempt) => !question.attempts.some((old) => old.id === attempt.id)
          && attempt.stage === stage && (stage === "initial" || attempt.parent_attempt_id === parentId))) {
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
    } finally { setBusy(null); }
  };

  const toggleReminder = async (question: BookQuestion): Promise<void> => {
    const key = "reminder:" + question.id;
    setBusy(key);
    setError("");
    try {
      await api.setPracticeReminder(book.id, { kind: "book_question", chapter_idx: chapter.idx, question_id: question.id }, !question.remind_suppressed);
      setResult((current) => current && ({ ...current, questions: current.questions.map((item) => item.id === question.id
        ? { ...item, remind_suppressed: !item.remind_suppressed } : item) }));
      onPractised();
    } catch (reason) { setError(reason instanceof Error ? reason.message : t("Không đổi được lời nhắc ôn tập.")); }
    finally { setBusy(null); }
  };

  const saveAttempt = async (question: BookQuestion, attempt: QuizAttempt): Promise<void> => {
    if (savingId !== null) return;
    setSavingId(attempt.id);
    setSaveError(null);
    try { await onSaveAttempt(question, attempt); }
    catch (reason) { setSaveError({ id: attempt.id, message: reason instanceof Error ? reason.message : t("Không lưu được bài làm vào Ghi chú.") }); }
    finally { setSavingId(null); }
  };

  if (!loading && !error && !result?.questions.length) return null;
  return <section className="book-questions-view" aria-label={t("Câu hỏi của sách")}>
    {loading ? <p className="sr-only" role="status">{t("Đang tải câu hỏi của sách…")}</p> : null}
    {error ? <div className="notice-error quiz-notice" role="alert">{error} <button className="button-secondary" onClick={() => void load()}>{t("Thử lại")}</button></div> : null}
    {result?.questions.length ? <button className="button-secondary chapter-quiz-toggle" aria-expanded={open} onClick={onToggle}>
      {t("Câu hỏi của sách")} ({formatNumber(result.questions.length)})
    </button> : null}
    <p className="sr-only" role="status">{announcement}</p>
    {open && result?.questions.length ? <div className="book-questions-content">
      <p className="text-muted">{t("Câu hỏi và đáp án giữ nguyên ngôn ngữ in trong sách. Chỉ xem đáp án sau khi chấm.")}</p>
      <ol className="quiz-question-list">
        {result.questions.map((question) => {
          const initials = question.attempts.filter((attempt) => attempt.stage === "initial");
          const latestInitial = initials.at(-1);
          const latestAttempt = question.attempts.at(-1);
          const latestCycleId = latestAttempt?.stage === "follow_up" ? latestAttempt.parent_attempt_id : latestAttempt?.id;
          const initial = initials.find((attempt) => attempt.id === selectedAttempts[question.id])
            ?? initials.find((attempt) => attempt.id === latestCycleId) ?? latestInitial;
          const followUp = question.attempts.find((attempt) => attempt.stage === "follow_up" && attempt.parent_attempt_id === initial?.id);
          const isLatestCycle = initial?.id === latestCycleId;
          const isRetrying = Boolean(retrying[question.id]);
          const cited = Boolean(question.citation?.verified && question.citation.cited_text?.trim()
            && (!book.included_pages || (book.included_pages.includes(question.question_page)
              && (question.citation.pages?.length ? question.citation.pages : [question.citation.page]).every((page) => book.included_pages?.includes(page)))));
          return <li className="quiz-question book-question" key={question.id}>
            <div className="quiz-question-meta">{t("Câu hỏi")} {formatNumber(question.number)}</div>
            <h4 id={"book-question-" + question.id} tabIndex={-1}>{question.question}</h4>
            <button className="citation-chip" onClick={() => onPageChange(question.question_page)}
              title={t("Mở trang có câu hỏi: ") + pageLabel(question.question_page, book.page_labels)}>
              {pageLabel(question.question_page, book.page_labels)}
            </button>
            {initials.length && !isRetrying ? <div className="quiz-history" role="group" aria-label={t("Lịch sử bài làm")}>
              <span>{t("Lịch sử bài làm")}</span>
              {initials.map((attempt, index) => {
                const paired = question.attempts.find((item) => item.stage === "follow_up" && item.parent_attempt_id === attempt.id);
                const graded = paired ?? attempt;
                const label = `${t("Lượt")} ${formatNumber(index + 1)} · ${t(gradeLabels[graded.grade])} · ${formatDate(graded.created_at)}`;
                return <button key={attempt.id} className="quiz-history-dot" title={label} data-date={label}
                  aria-label={label} aria-pressed={initial?.id === attempt.id}
                  onClick={() => setSelectedAttempts((current) => ({ ...current, [question.id]: attempt.id }))}>
                  {graded.grade === "correct" ? "●" : graded.grade === "partly" ? "◐" : "○"}
                </button>;
              })}
            </div> : null}
            {latestInitial && !isRetrying ? <div className="quiz-actions">
              <button className="button-secondary" disabled={Boolean(busy)} onClick={() => {
                setRetrying((current) => ({ ...current, [question.id]: true }));
                setDrafts((current) => ({ ...current, [answerKey(question.id, "initial")]: "" }));
                setAnnouncement("");
              }}>{t("Trả lời lại")}</button>
              {isLatestCycle && latestAttempt?.grade === "correct" ? <button className="button-subtle" disabled={Boolean(busy)}
                onClick={() => void toggleReminder(question)}>{question.remind_suppressed ? t("Bật nhắc lại") : t("Đã vững, thôi nhắc")}</button> : null}
            </div> : null}
            {(!latestInitial || isRetrying) ? <div className="quiz-answer-form">
              <label className="field-label" htmlFor={"book-question-answer-" + question.id}>{t("Câu trả lời của bạn")}</label>
              <textarea id={"book-question-answer-" + question.id} rows={3} autoFocus={isRetrying}
                value={drafts[answerKey(question.id, "initial")] ?? ""} disabled={Boolean(busy)}
                onChange={(event) => setDrafts((current) => ({ ...current, [answerKey(question.id, "initial")]: event.target.value }))} />
              <div className="quiz-actions"><button className="button-primary" disabled={Boolean(busy) || !drafts[answerKey(question.id, "initial")]?.trim()}
                onClick={() => void grade(question, "initial")}>{busy === answerKey(question.id, "initial") ? t("Đang chấm…") : t("Chấm câu trả lời")}</button>
                {isRetrying ? <button className="button-subtle" disabled={Boolean(busy)}
                  onClick={() => { setRetrying((current) => ({ ...current, [question.id]: false })); focusQuestion(question.id); }}>{t("Hủy lần này")}</button> : null}</div>
            </div> : null}
            {initial && !isRetrying ? <div className="quiz-result" aria-live="polite">
              {[initial, followUp].filter((attempt): attempt is QuizAttempt => Boolean(attempt)).map((attempt) => {
                const saved = annotations.some((annotation) => annotation.source === "book_question_answer" && annotation.book_question_attempt_id === attempt.id);
                return <div className="quiz-attempt" key={attempt.id}>
                  <p className="quiz-attempt-label">{attempt.stage === "follow_up" ? t("Trả lời câu hỏi thêm") : t("Bài làm của bạn")}</p>
                  <p className="quiz-attempt-answer">{attempt.answer}</p>
                  <p><strong>{t(gradeLabels[attempt.grade])}.</strong> {attempt.feedback}</p>
                  {(attempt.grade === "partly" || attempt.grade === "not_yet") && cited ? <div className="quiz-actions">
                    <button className="button-subtle" disabled={saved || savingId !== null} onClick={() => void saveAttempt(question, attempt)}>
                      {saved ? t("Đã lưu vào Ghi chú") : savingId === attempt.id ? t("Đang lưu…") : t("Lưu bài làm vào Ghi chú")}
                    </button>
                    {saveError?.id === attempt.id ? <span className="text-danger" role="alert">{saveError.message}</span> : null}
                  </div> : null}
                </div>;
              })}
              {initial.follow_up_question && !followUp ? <div className="quiz-answer-form quiz-follow-up">
                <label className="field-label" htmlFor={"book-question-follow-up-" + question.id}>{t("Câu hỏi thêm: ")}{initial.follow_up_question}</label>
                <textarea key={initial.id} id={"book-question-follow-up-" + question.id} rows={3}
                  value={drafts[answerKey(question.id, "follow_up", initial.id)] ?? ""} disabled={Boolean(busy)}
                  onChange={(event) => setDrafts((current) => ({ ...current, [answerKey(question.id, "follow_up", initial.id)]: event.target.value }))} />
                <button className="button-primary" disabled={Boolean(busy) || !drafts[answerKey(question.id, "follow_up", initial.id)]?.trim()}
                  onClick={() => void grade(question, "follow_up", initial.id)}>{busy === answerKey(question.id, "follow_up", initial.id) ? t("Đang chấm…") : t("Trả lời thêm một lần")}</button>
              </div> : null}
              <div className="quiz-reference">
                <p><strong>{t("Đáp án trong sách:")}</strong> {question.model_answer}</p>
                {cited ? <div className="quiz-source">
                  <p className="quiz-source-heading">{t("Đoạn đáp án trong sách")}</p>
                  <blockquote>{question.citation.cited_text}</blockquote>
                  <button className="citation-chip" onClick={() => onCitation(question.citation)}
                    title={t("Mở và tô sáng đoạn đáp án trên ") + pageLabel(question.citation.page, book.page_labels)}>
                    {pageLabel(question.citation.page, book.page_labels)}
                  </button>
                </div> : <p className="text-muted">{t("Nguồn không còn hợp lệ với tập trang hiện tại.")}</p>}
              </div>
            </div> : null}
          </li>;
        })}
      </ol>
    </div> : null}
  </section>;
}
