import { localizeServerText, t } from "./locale";
import type {
  Book,
  BookQuestionsResponse,
  Annotation,
  AnnotationColor,
  BookPages,
  ChatMessage,
  CitationDetail,
  Estimate,
  ModelsResponse,
  NewAnnotation,
  PreparedBook,
  PracticeItem,
  PracticeResponse,
  QuizEstimate,
  QuizResponse,
  RecallResponse,
  DeconstructCandidate,
  DeconstructExample,
  DeconstructEstimate,
  DeconstructSession,
  DeconstructSummary,
  Settings,
  StudyMap,
} from "./types";

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

async function failure(response: Response): Promise<never> {
  let message = t("Yêu cầu chưa hoàn tất (") + response.status + ").";
  try {
    const data: unknown = await response.json();
    if (data && typeof data === "object") {
      const record = data as Record<string, unknown>;
      const detail = record.detail ?? record.message ?? record.error;
      if (typeof detail === "string") message = detail.startsWith("Could not read this PDF") ? t("Không đọc được PDF này.") : localizeServerText(detail, message);
      if (Array.isArray(detail)) {
        const details = detail.map((part) => (typeof part === "string" ? part : JSON.stringify(part))).join("; ");
        message = localizeServerText(details, message);
      }
    }
  } catch {
    // Keep the short HTTP message when a response has no JSON body.
  }
  throw new ApiError(message, response.status);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: {
        ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError(t("Không kết nối được ứng dụng local. Hãy kiểm tra server rồi thử lại."), 0);
  }
  if (!response.ok) return failure(response);
  return (await response.json()) as T;
}

const bookPath = (id: string): string => "/api/books/" + encodeURIComponent(id);
const quizPath = (id: string, chapterIdx: number): string => bookPath(id) + "/chapters/" + chapterIdx + "/quiz";
const bookQuestionsPath = (id: string, chapterIdx: number): string => bookPath(id) + "/chapters/" + chapterIdx + "/book-questions";
const deconstructPath = (id: string, chapterIdx: number): string => bookPath(id) + "/chapters/" + chapterIdx + "/deconstruct";

export const api = {
  async books(): Promise<Book[]> {
    const response = await request<Book[] | { books: Book[] }>("/api/books");
    return Array.isArray(response) ? response : response.books ?? [];
  },
  book(id: string): Promise<Book> {
    return request<Book>(bookPath(id));
  },
  prepare(file: File): Promise<PreparedBook> {
    const body = new FormData();
    body.append("file", file);
    return request<PreparedBook>("/api/books/prepare", { method: "POST", body });
  },
  async discardPrepared(token: string): Promise<void> {
    const response = await fetch("/api/books/prepare/" + encodeURIComponent(token), {
      method: "DELETE", keepalive: true,
    });
    if (!response.ok && response.status !== 410) await failure(response);
  },
  create(token: string, includedPages: number[], ingestModel: string): Promise<{ id: string }> {
    return request<{ id: string }>("/api/books", {
      method: "POST",
      body: JSON.stringify({ token, included_pages: includedPages, ingest_model: ingestModel }),
    });
  },
  prepareEstimate(token: string, model: string, includedPages: number[]): Promise<Estimate> {
    const params = new URLSearchParams({ model_id: model, included_pages: includedPages.join(",") });
    return request<Estimate>("/api/books/prepare/" + encodeURIComponent(token) + "/estimate?" + params.toString());
  },
  reader(id: string, update: { last_page?: number; chat_model?: string }): Promise<Book> {
    return request<Book>(bookPath(id) + "/reader", { method: "PATCH", body: JSON.stringify(update), keepalive: true });
  },
  study(id: string): Promise<StudyMap> {
    return request<StudyMap>(bookPath(id) + "/study");
  },
  async messages(id: string): Promise<ChatMessage[]> {
    const response = await request<ChatMessage[] | { messages: ChatMessage[] }>(bookPath(id) + "/messages");
    return Array.isArray(response) ? response : response.messages ?? [];
  },
  async annotations(id: string): Promise<Annotation[]> {
    const response = await request<{ annotations: Annotation[] }>(bookPath(id) + "/annotations");
    return response.annotations ?? [];
  },
  createAnnotation(id: string, annotation: NewAnnotation): Promise<Annotation> {
    return request<Annotation>(bookPath(id) + "/annotations", {
      method: "POST", body: JSON.stringify(annotation),
    });
  },
  updateAnnotation(id: string, annotationId: string | number, update: { color?: AnnotationColor; note_body?: string | null }): Promise<Annotation> {
    return request<Annotation>(bookPath(id) + "/annotations/" + encodeURIComponent(String(annotationId)), {
      method: "PATCH", body: JSON.stringify(update),
    });
  },
  async deleteBook(id: string): Promise<void> {
    const response = await fetch(bookPath(id), { method: "DELETE" });
    if (!response.ok) await failure(response);
  },
  async deleteAnnotation(id: string, annotationId: string | number): Promise<void> {
    const response = await fetch(bookPath(id) + "/annotations/" + encodeURIComponent(String(annotationId)), { method: "DELETE" });
    if (!response.ok) await failure(response);
  },
  models(): Promise<ModelsResponse> {
    return request<ModelsResponse>("/api/models");
  },
  settings(): Promise<Settings> {
    return request<Settings>("/api/settings");
  },
  updateSettings(update: Partial<Pick<Settings, "default_ingest_model" | "default_chat_model" | "app_language">>): Promise<Settings> {
    return request<Settings>("/api/settings", { method: "PATCH", body: JSON.stringify(update) });
  },
  resume(id: string): Promise<Book> {
    return request<Book>(bookPath(id) + "/resume", { method: "POST" });
  },
  retryChapter(id: string, index: number): Promise<{ status?: string }> {
    return request<{ status?: string }>(bookPath(id) + "/chapters/" + index + "/retry", { method: "POST" });
  },
  quiz(id: string, chapterIdx: number): Promise<QuizResponse> {
    return request<QuizResponse>(quizPath(id, chapterIdx));
  },
  quizEstimate(id: string, chapterIdx: number): Promise<QuizEstimate> {
    return request<QuizEstimate>(quizPath(id, chapterIdx) + "/estimate");
  },
  generateQuiz(id: string, chapterIdx: number, regenerate: boolean): Promise<QuizResponse> {
    return request<QuizResponse>(quizPath(id, chapterIdx) + "/generate", {
      method: "POST", body: JSON.stringify({ regenerate }),
    });
  },
  gradeQuiz(id: string, chapterIdx: number, questionId: number, answer: string, stage: "initial" | "follow_up", parentAttemptId?: number): Promise<QuizResponse> {
    return request<QuizResponse>(quizPath(id, chapterIdx) + "/questions/" + questionId + "/grade", {
      method: "POST", body: JSON.stringify({ answer, stage, parent_attempt_id: parentAttemptId ?? null }),
    });
  },
  bookQuestions(id: string, chapterIdx: number): Promise<BookQuestionsResponse> {
    return request<BookQuestionsResponse>(bookQuestionsPath(id, chapterIdx));
  },
  gradeBookQuestion(id: string, chapterIdx: number, questionId: number, answer: string, stage: "initial" | "follow_up", parentAttemptId?: number): Promise<BookQuestionsResponse> {
    return request<BookQuestionsResponse>(bookQuestionsPath(id, chapterIdx) + "/" + questionId + "/grade", {
      method: "POST", body: JSON.stringify({ answer, stage, parent_attempt_id: parentAttemptId ?? null }),
    });
  },
  recall(id: string, chapterIdx: number): Promise<RecallResponse> {
    return request<RecallResponse>(bookPath(id) + "/chapters/" + chapterIdx + "/recall");
  },
  submitRecall(id: string, chapterIdx: number, answer: string): Promise<RecallResponse> {
    return request<RecallResponse>(bookPath(id) + "/chapters/" + chapterIdx + "/recall", {
      method: "POST", body: JSON.stringify({ answer }),
    });
  },
  practice(id: string): Promise<PracticeResponse> {
    return request<PracticeResponse>(bookPath(id) + "/practice");
  },
  setPracticeReminder(id: string, item: Pick<PracticeItem, "kind" | "chapter_idx" | "question_id">, suppressed: boolean): Promise<PracticeResponse> {
    return request<PracticeResponse>(bookPath(id) + "/practice/reminders", {
      method: "POST", body: JSON.stringify({ ...item, suppressed }),
    });
  },
  deconstruct(id: string, chapterIdx: number): Promise<{ candidates: DeconstructCandidate[]; sessions: DeconstructSummary[] }> {
    return request(deconstructPath(id, chapterIdx));
  },
  deconstructEstimate(id: string, chapterIdx: number, example: DeconstructExample): Promise<DeconstructEstimate> {
    return request(deconstructPath(id, chapterIdx) + "/estimate", {
      method: "POST", body: JSON.stringify(example),
    });
  },
  generateDeconstruct(id: string, chapterIdx: number, example: DeconstructExample, revision: number): Promise<{ session: DeconstructSession | null; dropped_count: number }> {
    return request(deconstructPath(id, chapterIdx) + "/generate", {
      method: "POST", body: JSON.stringify({ ...example, confirmed_revision: revision }),
    });
  },
  deconstructSession(id: string, chapterIdx: number, sessionId: number): Promise<DeconstructSession> {
    return request(deconstructPath(id, chapterIdx) + "/sessions/" + sessionId);
  },
  gradeDeconstruct(id: string, chapterIdx: number, sessionId: number, stepId: number, answer: string): Promise<DeconstructSession> {
    return request(deconstructPath(id, chapterIdx) + "/sessions/" + sessionId + "/steps/" + stepId + "/grade", {
      method: "POST", body: JSON.stringify({ answer }),
    });
  },
  reprocess(id: string, model: string): Promise<Book> {
    return request<Book>(bookPath(id) + "/reprocess", {
      method: "POST",
      body: JSON.stringify({ model }),
    });
  },
  bookPages(id: string): Promise<BookPages> {
    return request<BookPages>(bookPath(id) + "/pages");
  },
  updateBookPages(id: string, includedPages: number[]): Promise<Book> {
    return request<Book>(bookPath(id) + "/pages", {
      method: "PATCH",
      body: JSON.stringify({ included_pages: includedPages }),
    });
  },
  estimate(id: string, model: string, includedPages?: number[]): Promise<Estimate> {
    const params = new URLSearchParams({ model_id: model });
    if (includedPages) params.set("included_pages", includedPages.join(","));
    return request<Estimate>(bookPath(id) + "/estimate?" + params.toString());
  },
};

export interface ChatInput {
  text: string;
  page: number;
  selection?: string;
  action?: string;
  think_deeper?: boolean;
}

export interface StreamHandlers {
  delta: (text: string) => void;
  done: (message: ChatMessage) => void;
  citation?: (citation: CitationDetail) => void;
  status?: (status: { phase: "finding_pages" | "thinking" | "answering"; scope_label?: string; estimated_cost_usd?: number; cache_status?: string }) => void;
}

async function streamResponse(
  path: string,
  input: object,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(input),
      signal,
    });
  } catch {
    if (signal?.aborted) throw new DOMException(t("Đã dừng câu trả lời."), "AbortError");
    throw new ApiError(t("Không kết nối được chat. Tin nhắn đã gửi có thể được lưu; hãy tải lại để kiểm tra."), 0);
  }
  if (!response.ok) return failure(response);
  if (!response.body) throw new ApiError(t("Server không mở luồng trả lời."), response.status);

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let eventName = "message";
  let dataLines: string[] = [];
  let completed = false;

  const dispatch = (): void => {
    if (!dataLines.length) {
      eventName = "message";
      return;
    }
    const raw = dataLines.join("\n");
    dataLines = [];
    const name = eventName;
    eventName = "message";
    if (raw === "[DONE]") {
      completed = true;
      return;
    }
    let payload: Record<string, unknown>;
    try {
      payload = JSON.parse(raw) as Record<string, unknown>;
    } catch {
      throw new ApiError(t("Luồng trả lời không đúng định dạng."), 502);
    }
    if (name === "delta" && typeof payload.text === "string") handlers.delta(payload.text);
    if (name === "status" && (payload.phase === "finding_pages" || payload.phase === "thinking" || payload.phase === "answering")) {
      handlers.status?.({
        phase: payload.phase,
        scope_label: typeof payload.scope_label === "string" ? payload.scope_label : undefined,
        estimated_cost_usd: typeof payload.estimated_cost_usd === "number" ? payload.estimated_cost_usd : undefined,
        cache_status: typeof payload.cache_status === "string" ? payload.cache_status : undefined,
      });
    }
    if (name === "citation" && payload.citation && typeof payload.citation === "object") {
      handlers.citation?.(payload.citation as CitationDetail);
    }
    if (name === "done") {
      completed = true;
      if (payload.message && typeof payload.message === "object") {
        handlers.done(payload.message as ChatMessage);
      }
    }
    if (name === "error") {
      throw new ApiError(typeof payload.message === "string" ? localizeServerText(payload.message, t("Chat gặp lỗi.")) : t("Chat gặp lỗi."), 502);
    }
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        if (line === "") dispatch();
        else if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
      }
    }
    buffer += decoder.decode();
    if (buffer.trim()) {
      if (buffer.startsWith("data:")) dataLines.push(buffer.slice(5).trimStart());
      dispatch();
    }
  } finally {
    reader.releaseLock();
  }
  if (!completed) throw new ApiError(t("Luồng trả lời bị ngắt. Hãy tải lại để xem tin nhắn đã lưu."), 0);
}

export function streamChat(id: string, input: ChatInput, handlers: StreamHandlers, signal?: AbortSignal): Promise<void> {
  return streamResponse(bookPath(id) + "/chat", input, handlers, signal);
}

export function streamRetry(id: string, assistantId: string | number, thinkDeeper: boolean, handlers: StreamHandlers, signal?: AbortSignal): Promise<void> {
  return streamResponse(bookPath(id) + "/messages/" + encodeURIComponent(String(assistantId)) + "/retry",
    { think_deeper: thinkDeeper }, handlers, signal);
}
