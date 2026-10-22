export interface Book {
  id: string;
  title: string;
  page_count: number;
  status: string;
  progress?: number;
  last_page?: number;
  chat_model?: string | null;
  ingest_model?: string | null;
  ingest_model_unavailable?: boolean;
  created_at?: string;
  opened_at?: string;
  warning?: string | null;
  chat_ready?: boolean;
  page_labels?: Record<string, string>;
  label_uncertain_pages?: number[];
  included_pages?: number[];
  page_revision?: number;
  cost_usd?: number;
  practice_count?: number;
}

export interface PreparedPage {
  page: number;
  label?: string | null;
  label_uncertain?: boolean;
  reason?: string | null;
  suggested_exclude?: boolean;
}

export interface Estimate {
  tokens?: number;
  cost_usd?: number;
  model_id?: string;
  label?: string;
}

export interface PreparedBook {
  token: string;
  existing_book_id?: string | null;
  existing_title?: string | null;
  title: string;
  page_count: number;
  pages: PreparedPage[];
  estimate?: Estimate;
  warning?: string | null;
}

export interface BookPages {
  pages: PreparedPage[];
  included_pages: number[];
  page_count: number;
  estimate?: Estimate;
}

export interface Model {
  id: string;
  label: string;
  provider: string;
  enabled: boolean;
  reason?: string | null;
  can_ingest: boolean;
  can_chat: boolean;
}

export interface ModelsResponse {
  models: Model[];
  default_ingest_model: string;
  default_chat_model: string;
}

export interface Claim {
  text: string;
  citations: number[];
  unverified_citations?: number[];
  citation_status?: string;
}

export interface Overview {
  topic?: string | Claim | null;
  central_problem?: string | Claim | null;
  thesis?: string | Claim | null;
  key_ideas?: Claim[];
  status?: string;
}

export interface Chapter {
  idx: number;
  title: string;
  page_start: number;
  page_end: number;
  status: string;
  method?: string;
  summary?: Claim | null;
  key_points?: Claim[];
  terms?: Array<{ term: string; definition: string; page: number }>;
}

export interface GlossaryTerm {
  term: string;
  definition?: string | null;
  page: number;
  also_pages?: number[];
  status?: string;
}

export interface StudyMap {
  overview?: Overview | null;
  chapters: Chapter[];
  glossary: GlossaryTerm[];
  language?: string | null;
}

export interface CitationDetail {
  page: number;
  page_start: number;
  page_end: number;
  pages?: number[];
  cited_text: string;
  branch: string;
  document_kind: string;
  verified: boolean;
}

export type QuizLevel = "recall" | "explain" | "apply";
export type QuizGrade = "correct" | "partly" | "not_yet";

export interface QuizAttempt {
  id: number;
  stage: "initial" | "follow_up";
  parent_attempt_id: number | null;
  created_at: string;
  answer: string;
  grade: QuizGrade;
  feedback: string;
  follow_up_question: string | null;
}

export interface QuizQuestion {
  id: number;
  level: QuizLevel;
  question: string;
  model_answer: string;
  rubric: string;
  citation: CitationDetail;
  attempts: QuizAttempt[];
  remind_suppressed?: boolean;
}

export type DeconstructKind = "result" | "parts" | "basis" | "change";

export interface DeconstructCandidate {
  page: number;
  kind: "code" | "shell" | "worked";
  text: string;
}

export interface DeconstructExample {
  page: number;
  example: string;
  source_kind: "selection" | "candidate";
  language: "vi" | "en";
}

export interface DeconstructAttempt {
  id: number;
  answer: string;
  grade: QuizGrade;
  feedback: string;
  created_at: string;
}

export interface DeconstructStep {
  id: number;
  position: number;
  kind: DeconstructKind;
  question: string;
  model_answer: string;
  rubric: string;
  citation: CitationDetail | null;
  attempts: DeconstructAttempt[];
}

export interface DeconstructSession {
  id: number;
  chapter_idx: number;
  example_text: string;
  example_page: number;
  source_kind: "selection" | "candidate";
  language: "vi" | "en";
  page_revision: number;
  dropped_count: number;
  steps: DeconstructStep[];
  trail: Array<{ concept: string; citation: CitationDetail }>;
  complete: boolean;
  stale: boolean;
  stale_reason: "pages" | "language" | null;
}

export interface DeconstructSummary {
  id: number;
  example_text: string;
  example_page: number;
  source_kind: "selection" | "candidate";
  language: "vi" | "en";
  page_revision: number;
  dropped_count: number;
  step_count: number;
  answered_count: number;
  created_at: string;
}

export interface DeconstructEstimate {
  model_id: string;
  prompt_tokens: number;
  estimated_cost_usd: number;
  reservation_bound_usd: number;
  available_spend_usd: number;
  can_admit: boolean;
  page_revision: number;
  language: "vi" | "en";
}

export interface QuizGeneration {
  id: number;
  language: "vi" | "en";
  page_revision: number;
  dropped_count: number;
  survived_count?: number;
  stale: boolean;
  stale_reason?: "pages" | "language" | null;
  questions: QuizQuestion[];
}

export interface QuizResponse {
  chapter_idx: number;
  generation: QuizGeneration | null;
}

export interface BookQuestion extends Omit<QuizQuestion, "level"> {
  number: number;
  question_page: number;
}

export interface BookQuestionsResponse {
  chapter_idx: number;
  questions: BookQuestion[];
}

export interface QuizEstimate {
  model_id: string;
  prompt_tokens: number;
  estimated_cost_usd: number;
  reservation_bound_usd: number;
}

export interface RecallPoint {
  text: string;
  citations: number[];
  status: "recalled" | "partly" | "missed";
}

export interface RecallAttempt {
  id: number;
  answer: string;
  created_at: string;
  points: RecallPoint[];
  contradictions: string[];
}

export interface RecallResponse {
  chapter_idx: number;
  available: boolean;
  reason?: "language" | "no_points" | "not_ready" | "pages" | null;
  suppressed: boolean;
  attempts: RecallAttempt[];
}

export interface PracticeItem {
  kind: "question" | "book_question" | "chapter";
  chapter_idx: number;
  question_id: number | null;
  title: string;
  latest_at: string;
  grade?: QuizGrade;
  suppressed: boolean;
  stale?: boolean;
}

export interface PracticeResponse {
  not_solid: PracticeItem[];
  due: PracticeItem[];
  suppressed: PracticeItem[];
  total_count: number;
}

export interface ChatMessage {
  id: string | number;
  role: "user" | "assistant";
  content: string;
  citations?: number[];
  citation_details?: CitationDetail[];
  unverified_citations?: number[];
  source_page?: number | null;
  selection_text?: string | null;
  action?: string | null;
  scope?: string | null;
  model_id?: string | null;
  status?: string;
  created_at?: string;
}

export type AnnotationColor = "yellow" | "green" | "blue";
export type AnnotationKind = "highlight" | "note";

export interface AnnotationRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface Annotation {
  id: string | number;
  page: number;
  kind: AnnotationKind;
  color: AnnotationColor;
  quote: string;
  rects: AnnotationRect[];
  note_body: string | null;
  source: "reader" | "chat_answer" | "quiz_answer" | "book_question_answer";
  message_id: string | number | null;
  quiz_attempt_id?: number | null;
  book_question_attempt_id?: number | null;
  created_at: string;
  updated_at: string;
}

export type NewAnnotation = Omit<Annotation, "id" | "created_at" | "updated_at" | "note_body"> & { note_body: string };

export interface ProviderStatus {
  id: string;
  key_set: boolean;
}

export interface Price {
  model_id: string;
  input: number;
  cached_input?: number | null;
  output: number;
}

export interface Settings {
  app_language: "vi" | "en";
  providers: ProviderStatus[];
  default_ingest_model: string;
  default_chat_model: string;
  prices: Price[];
  total_cost_usd?: number;
  max_spend_usd?: number;
  reasoning_effort?: { ingest: string; chat: string; deep: string; router: string };
  anthropic_effort?: { ingest: string; chat: string; deep: string; router: string };
  service_tier_chat?: string;
}

export type StudyTab = "chat" | "overview" | "chapters" | "terms" | "notes" | "practice";
