import { useEffect, useState } from "react";
import { api } from "../api";
import { formatMoney, formatNumber, languageName, t } from "../locale";
import type { AppLanguage } from "../locale";
import type { Annotation, Book, Chapter, CitationDetail, QuizAttempt, QuizEstimate, QuizQuestion, QuizResponse } from "../types";

interface QuizViewProps {
  book: Book;
  chapter: Chapter;
  appLanguage: AppLanguage;
  annotations: Annotation[];
  onCitation: (citation: CitationDetail) => void;
  onSaveAttempt: (question: QuizQuestion, attempt: QuizAttempt) => Promise<void>;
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

export default function QuizView({ book, chapter, appLanguage, annotations, onCitation, onSaveAttempt }: QuizViewProps) {
  const [quiz, setQuiz] = useState<QuizResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [estimate, setEstimate] = useState<QuizEstimate | null>(null);
  const [estimating, setEstimating] = useState(false);
  const [confirmation, setConfirmation] = useState<"initial" | "regenerate" | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [saveError, setSaveError] = useState<{ id: number; message: string } | null>(null);
  const [savingId, setSavingId] = useState<number | null>(null);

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

  const grade = async (question: QuizQuestion, stage: "initial" | "follow_up"): Promise<void> => {
    const key = question.id + ":" + stage;
    const answer = drafts[key]?.trim();
    if (!answer || busy) return;
    setBusy(key);
    setError("");
    try {
      setQuiz(await api.gradeQuiz(book.id, chapter.idx, question.id, answer, stage));
      setDrafts((current) => ({ ...current, [key]: "" }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không chấm được câu trả lời."));
      try { setQuiz(await api.quiz(book.id, chapter.idx)); } catch { /* Keep the original error. */ }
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
          <h3>{t("Kiểm tra mức hiểu")}</h3>
          <p className="text-muted">{t("Tự trả lời trước khi xem nguồn và đáp án mẫu. Kết quả chấm chỉ để ôn tập.")}</p>
        </div>
        {generation ? <button className="button-secondary" disabled={Boolean(busy) || estimating}
          onClick={() => void showEstimate("regenerate")}>{t("Tạo lại câu hỏi")}</button> : null}
      </div>
      {loading ? <p role="status" className="text-muted">{t("Đang tải bài kiểm tra…")}</p> : null}
      {!loading && error ? <div className="notice-error quiz-notice" role="alert"><span>{error}</span>
        <button className="button-secondary" onClick={() => void load()}>{t("Tải lại bài kiểm tra")}</button>
      </div> : null}
      {!loading && !generation && !quiz && !error ? <button className="button-secondary" onClick={() => void load()}>{t("Tải lại bài kiểm tra")}</button> : null}
      {!loading && quiz && !generation ? (
        <div className="quiz-start">
          <p>{t("Chưa có câu hỏi cho chương này. AI sẽ đề xuất một câu ghi nhớ, một câu giải thích và một câu áp dụng; câu thiếu nguồn hỗ trợ sẽ bị loại.")}</p>
          {!confirmation ? <button className="button-primary" disabled={Boolean(busy)} onClick={() => void showEstimate("initial")}>{t("Xem ước tính tạo câu hỏi")}</button> : null}
        </div>
      ) : null}
      {confirmation ? (
        <div className="quiz-estimate" role="group" aria-label={t("Xác nhận chi phí bài kiểm tra")}>
          <h4>{confirmation === "regenerate" ? t("Tạo lại bộ câu hỏi") : t("Tạo bộ câu hỏi đầu tiên")}</h4>
          {estimating ? <p role="status">{t("Đang tính chi phí ước tính…")}</p> : null}
          {estimate ? <>
            <p>{estimate.model_id} · {formatNumber(estimate.prompt_tokens)} {t("token đầu vào ước tính")} · {t("ước tính ")}{formatMoney(estimate.estimated_cost_usd, 6)}</p>
            <p className="text-muted">{t("Đây là ước tính cho ba lượt tạo câu hỏi; chi phí thực tế theo usage và giới hạn ngân sách API.")}</p>
          </> : null}
          <div className="quiz-actions">
            <button className="button-secondary" disabled={busy === "generate"} onClick={() => { setConfirmation(null); setEstimate(null); }}>{t("Hủy")}</button>
            {estimate ? <button className="button-primary" disabled={Boolean(busy)} onClick={() => void generate()}>{busy === "generate" ? t("Đang tạo câu hỏi…") : t("Xác nhận tạo câu hỏi")}</button> : null}
            {!estimating && !estimate ? <button className="button-secondary" onClick={() => void showEstimate(confirmation)}>{t("Thử lại ước tính")}</button> : null}
          </div>
        </div>
      ) : null}
      {busy === "generate" ? <p role="status" className="text-muted">{t("Đang tạo câu hỏi có nguồn…")}</p> : null}
      {generation ? <>
        <p className="quiz-provenance">{t("Bộ câu hỏi bằng ")}{languageName(generation.language)} · {t("Đã giữ ")}{formatNumber(generation.survived_count ?? questions.length)}/3 · {t("Đã loại ")}{formatNumber(generation.dropped_count)} {t(appLanguage === "en" && generation.dropped_count === 1 ? "câu thiếu hỗ trợ từ nguồn (số ít)." : "câu thiếu hỗ trợ từ nguồn.")}</p>
        {generation.language !== appLanguage ? <div className="notice-warning quiz-notice" role="status">{t("Bộ câu hỏi này dùng ngôn ngữ cũ. Tạo lại nếu muốn dùng ngôn ngữ ứng dụng hiện tại.")}</div> : null}
        {generation.stale_reason === "pages" ? <div className="notice-warning quiz-notice" role="status">{t("Tập trang AI đọc đã đổi. Nguồn của bộ câu hỏi này đã cũ; hãy tạo lại trước khi trả lời.")}</div> : null}
        {!questions.length && !generation.stale ? <p className="text-muted">{t("Không có câu hỏi nào đủ nguồn hỗ trợ trong ba câu dự kiến.")}</p> : null}
        <ol className="quiz-question-list">
          {questions.map((question, index) => {
            const initial = question.attempts.find((attempt) => attempt.stage === "initial");
            const followUp = question.attempts.find((attempt) => attempt.stage === "follow_up");
            const cited = showSource(question);
            return <li key={question.id} className="quiz-question">
              <div className="quiz-question-meta"><span>{formatNumber(index + 1)}. {t(levelLabels[question.level] ?? question.level)}</span></div>
              <h4>{question.question}</h4>
              {!initial && !generation.stale ? <div className="quiz-answer-form">
                <label className="field-label" htmlFor={"quiz-answer-" + question.id}>{t("Câu trả lời của bạn")}</label>
                <textarea id={"quiz-answer-" + question.id} rows={3} value={drafts[question.id + ":initial"] ?? ""}
                  disabled={Boolean(busy)} onChange={(event) => setDrafts((current) => ({ ...current, [question.id + ":initial"]: event.target.value }))} />
                <button className="button-primary" disabled={Boolean(busy) || !drafts[question.id + ":initial"]?.trim()}
                  onClick={() => void grade(question, "initial")}>{busy === question.id + ":initial" ? t("Đang chấm…") : t("Chấm câu trả lời")}</button>
              </div> : null}
              {initial ? <>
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
                  <textarea id={"quiz-follow-up-" + question.id} rows={3} value={drafts[question.id + ":follow_up"] ?? ""}
                    disabled={Boolean(busy)} onChange={(event) => setDrafts((current) => ({ ...current, [question.id + ":follow_up"]: event.target.value }))} />
                  <button className="button-primary" disabled={Boolean(busy) || !drafts[question.id + ":follow_up"]?.trim()}
                    onClick={() => void grade(question, "follow_up")}>{busy === question.id + ":follow_up" ? t("Đang chấm…") : t("Trả lời thêm một lần")}</button>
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
              </> : null}
            </li>;
          })}
        </ol>
      </> : null}
    </section>
  );
}
