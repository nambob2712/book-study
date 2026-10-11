import { api } from "../api";
import { t } from "../locale";
import type { Dispatch, SetStateAction } from "react";
import type { Annotation, AnnotationColor, Book, BookQuestion, ChatMessage, CitationDetail, NewAnnotation, QuizAttempt, QuizQuestion } from "../types";

interface AnnotationInput {
  book: Book | null;
  activeIdRef: { current: string | null };
  setAnnotations: Dispatch<SetStateAction<Annotation[]>>;
  setAnnotationFocus: Dispatch<SetStateAction<{ id: string | number; page: number; nonce: number } | null>>;
  setCitationFocus: Dispatch<SetStateAction<{ citation: CitationDetail; nonce: number } | null>>;
  setMobilePane: Dispatch<SetStateAction<"reader" | "study">>;
  pageChange: (next: number) => void;
  notify: (message: string) => void;
}

export function useAnnotations({ book, activeIdRef, setAnnotations, setAnnotationFocus, setCitationFocus, setMobilePane, pageChange, notify }: AnnotationInput) {
  const addAnnotation = async (input: NewAnnotation): Promise<void> => {
    if (!book) return;
    const id = book.id;
    const saved = await api.createAnnotation(id, input);
    if (activeIdRef.current === id) setAnnotations((current) => [saved, ...current]);
  };
  const updateAnnotation = async (annotationId: string | number, update: { color?: AnnotationColor; note_body?: string | null }): Promise<void> => {
    if (!book) return;
    const id = book.id;
    const saved = await api.updateAnnotation(id, annotationId, update);
    if (activeIdRef.current === id) setAnnotations((current) => current.map((item) => item.id === saved.id ? saved : item));
  };
  const deleteAnnotation = async (annotationId: string | number): Promise<void> => {
    if (!book) return;
    const id = book.id;
    await api.deleteAnnotation(id, annotationId);
    if (activeIdRef.current === id) setAnnotations((current) => current.filter((item) => item.id !== annotationId));
  };
  const saveMessageToNotes = async (message: ChatMessage): Promise<void> => {
    if (!book || message.role !== "assistant" || message.status !== "complete") return;
    const firstPage = message.citations?.[0];
    if (!firstPage) throw new Error(t("Câu trả lời chưa có trang nguồn đã xác minh để lưu."));
    await addAnnotation({
      page: firstPage, kind: "note", color: "yellow", quote: message.content,
      rects: [], note_body: message.content, source: "chat_answer", message_id: message.id,
    });
    notify(t("Đã lưu câu trả lời vào Ghi chú."));
  };
  const saveQuizAttemptToNotes = async (question: QuizQuestion, attempt: QuizAttempt): Promise<void> => {
    if (!book || !question.citation.verified) throw new Error(t("Không lưu được bài làm vào Ghi chú."));
    await addAnnotation({
      page: question.citation.page_start, kind: "note", color: "yellow", quote: attempt.answer,
      rects: [],
      note_body: t("Câu hỏi: ") + question.question + "\n" + t("Bài làm: ") + attempt.answer + "\n" + t("Nhận xét: ") + attempt.feedback,
      source: "quiz_answer", message_id: null, quiz_attempt_id: attempt.id,
    });
    notify(t("Đã lưu bài làm vào Ghi chú."));
  };
  const saveBookQuestionAttemptToNotes = async (question: BookQuestion, attempt: QuizAttempt): Promise<void> => {
    if (!book || !question.citation.verified) throw new Error(t("Không lưu được bài làm vào Ghi chú."));
    await addAnnotation({
      page: question.citation.page, kind: "note", color: "yellow", quote: attempt.answer,
      rects: [],
      note_body: t("Câu hỏi: ") + question.question + "\n" + t("Bài làm: ") + attempt.answer + "\n" + t("Nhận xét: ") + attempt.feedback,
      source: "book_question_answer", message_id: null, book_question_attempt_id: attempt.id,
    });
    notify(t("Đã lưu bài làm vào Ghi chú."));
  };
  const jumpToAnnotation = (annotation: Annotation): void => {
    pageChange(annotation.page);
    setAnnotationFocus({ id: annotation.id, page: annotation.page, nonce: Date.now() });
    setMobilePane("reader");
  };
  const jumpToCitation = (citation: CitationDetail): void => {
    pageChange(citation.page_start || citation.page);
    setCitationFocus({ citation, nonce: Date.now() + Math.random() });
    setMobilePane("reader");
  };

  return { addAnnotation, updateAnnotation, deleteAnnotation, saveMessageToNotes, saveQuizAttemptToNotes,
    saveBookQuestionAttemptToNotes, jumpToAnnotation, jumpToCitation };
}
