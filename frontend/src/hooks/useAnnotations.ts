import { api } from "../api";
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
    if (!firstPage) throw new Error("This answer has no verified source page to save.");
    await addAnnotation({
      page: firstPage, kind: "note", color: "yellow", quote: message.content,
      rects: [], note_body: message.content, source: "chat_answer", message_id: message.id,
    });
    notify("Answer saved to Notes.");
  };
  const saveQuizAttemptToNotes = async (question: QuizQuestion, attempt: QuizAttempt): Promise<void> => {
    if (!book || !question.citation.verified) throw new Error("Could not save the response to Notes.");
    await addAnnotation({
      page: question.citation.page_start, kind: "note", color: "yellow", quote: attempt.answer,
      rects: [],
      note_body: "Question: " + question.question + "\n" + "Answer: " + attempt.answer + "\n" + "Feedback: " + attempt.feedback,
      source: "quiz_answer", message_id: null, quiz_attempt_id: attempt.id,
    });
    notify("Response saved to Notes.");
  };
  const saveBookQuestionAttemptToNotes = async (question: BookQuestion, attempt: QuizAttempt): Promise<void> => {
    if (!book || !question.citation.verified) throw new Error("Could not save the response to Notes.");
    await addAnnotation({
      page: question.citation.page, kind: "note", color: "yellow", quote: attempt.answer,
      rects: [],
      note_body: "Question: " + question.question + "\n" + "Answer: " + attempt.answer + "\n" + "Feedback: " + attempt.feedback,
      source: "book_question_answer", message_id: null, book_question_attempt_id: attempt.id,
    });
    notify("Response saved to Notes.");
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
