import { formatNumber, languageName } from "../locale";
import { lazy, Suspense, useCallback, useEffect, useEffectEvent, useMemo, useRef, useState } from "react";
import * as Tabs from "@radix-ui/react-tabs";
import type { RefObject } from "react";
import type { Annotation, AnnotationColor, Book, BookQuestion, Chapter, ChatMessage, CitationDetail, Claim, PracticeItem, QuizAttempt, QuizQuestion, StudyMap, StudyTab } from "../types";
import NotesView from "./NotesView";
const ChatView = lazy(() => import("./ChatView"));
const QuizView = lazy(() => import("./QuizView"));
const RecallView = lazy(() => import("./RecallView"));
const PracticeView = lazy(() => import("./PracticeView"));
const BookQuestionsView = lazy(() => import("./BookQuestionsView"));
const DeconstructView = lazy(() => import("./DeconstructView"));

export interface StudyPanelProps {
  book: Book;
  study: StudyMap;
  messages: ChatMessage[];
  annotations: Annotation[];
  streamingText: string;
  streamingCitations: CitationDetail[];
  sending: boolean;
  chatPhase: "finding_pages" | "thinking" | "answering";
  chatScope: string;
  chatEstimate: number | null;
  chatCacheStatus: string;
  chatError: string;
  page: number;
  tab: StudyTab;
  askSelection: string;
  chatInputRef: RefObject<HTMLTextAreaElement | null>;
  focusChatInputIfRequested: () => void;
  onTabChange: (tab: StudyTab) => void;
  onPageChange: (page: number) => void;
  onCitation: (citation: CitationDetail) => void;
  onReprocessRequested: (opener: HTMLButtonElement) => void;
  onSend: (text: string, options?: { selection?: string; action?: string; page?: number; think_deeper?: boolean }) => Promise<void>;
  onRetryMessage: (assistantId: string | number, thinkDeeper: boolean) => Promise<void>;
  onStop: () => void;
  onRetryChapter: (index: number) => void;
  onRefreshMessages: () => void;
  onClearSelection: () => void;
  onSaveMessage: (message: ChatMessage) => Promise<void>;
  onSaveQuizAttempt: (question: QuizQuestion, attempt: QuizAttempt) => Promise<void>;
  onSaveBookQuestionAttempt: (question: BookQuestion, attempt: QuizAttempt) => Promise<void>;
  initialDeconstruct: { chapterIdx: number; page: number; text: string; nonce: number } | null;
  onDeconstructConsumed: (nonce: number) => void;
  onOpenAnnotation: (annotation: Annotation) => void;
  onUpdateAnnotation: (id: string | number, update: { color?: AnnotationColor; note_body?: string | null }) => Promise<void>;
  onDeleteAnnotation: (id: string | number) => Promise<void>;
}

function citationLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

function CitationButtons({ pages, labels, onPageChange }: {
  pages: number[];
  labels?: Record<string, string>;
  onPageChange: (page: number) => void;
}) {
  return (
    <span className="citation-list">
      {[...new Set(pages)].map((page) => (
        <button key={page} className="citation-chip" onClick={() => onPageChange(page)}
          title={"Open PDF page " + page}>{citationLabel(page, labels)}</button>
      ))}
    </span>
  );
}

function CitedText({ text, citations, unverifiedCitations = [], labels, onPageChange }: {
  text: string;
  citations: number[];
  unverifiedCitations?: number[];
  labels?: Record<string, string>;
  onPageChange: (page: number) => void;
}) {
  const parts = text.split(/(\[p\.\d+\])/g);
  const inline = new Set<number>();
  const verified = new Set(citations);
  const unverified = new Set(unverifiedCitations);
  return (
    <>
      {parts.map((part, index) => {
        const match = /^\[p\.(\d+)\]$/.exec(part);
        if (!match) return <span key={index}>{part}</span>;
        const page = Number(match[1]);
        inline.add(page);
        return verified.has(page)
          ? <button key={index} className="citation-chip" onClick={() => onPageChange(page)}>{citationLabel(page, labels)}</button>
          : <span key={index} className="unverified-citation" title="Unverified citation">[PDF {page} · {"Unverified"}]</span>;
      })}
      {citations.some((page) => !inline.has(page))
        ? <CitationButtons pages={citations.filter((page) => !inline.has(page))} labels={labels} onPageChange={onPageChange} />
        : null}
      {[...unverified].filter((page) => !inline.has(page) && !verified.has(page)).map((page) => (
        <span key={page} className="unverified-citation">[PDF {page} · {"Unverified"}]</span>
      ))}
    </>
  );
}

function ClaimBlock({ value, labels, onPageChange }: {
  value?: Claim | string | null;
  labels?: Record<string, string>;
  onPageChange: (page: number) => void;
}) {
  if (!value) return <p className="text-muted">No result yet.</p>;
  if (typeof value === "string") return <p>{value} <span className="unverified-citation">No citation yet</span></p>;
  return <p><CitedText text={value.text} citations={value.citations ?? []}
    unverifiedCitations={value.unverified_citations ?? []} labels={labels} onPageChange={onPageChange} /></p>;
}

function chapterStatus(status: string): string {
  const names: Record<string, string> = {
    ready: "Complete",
    completed: "Complete",
    pending: "Waiting",
    processing: "Analyzing",
    running: "Analyzing",
    paused: "Paused",
    error: "Error",
    failed: "Error",
  };
  return names[status] ?? status;
}


export default function StudyPanel({
  book,
  study,
  messages,
  annotations,
  streamingText,
  streamingCitations,
  sending,
  chatPhase,
  chatScope,
  chatEstimate,
  chatCacheStatus,
  chatError,
  page,
  tab,
  askSelection,
  chatInputRef,
  focusChatInputIfRequested,
  onTabChange,
  onPageChange,
  onCitation,
  onReprocessRequested,
  onSend,
  onRetryMessage,
  onStop,
  onRetryChapter,
  onRefreshMessages,
  onClearSelection,
  onSaveMessage,
  onSaveQuizAttempt,
  onSaveBookQuestionAttempt,
  initialDeconstruct,
  onDeconstructConsumed,
  onOpenAnnotation,
  onUpdateAnnotation,
  onDeleteAnnotation,
}: StudyPanelProps) {
  const [selectedChapter, setSelectedChapter] = useState<{ outline: string; idx: number | null } | null>(null);
  // Radix moves focus into the tab list on mouse-down, which Chromium reports as :focus-visible; the ring is for keyboard use only.
  // The flag is set on the DOM, not in state: a re-render during mouse-down would rebuild the chat's citation buttons and lose the click.
  const tabListRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const pointer = (): void => tabListRef.current?.setAttribute("data-pointer", "");
    const keyboard = (): void => tabListRef.current?.removeAttribute("data-pointer");
    document.addEventListener("pointerdown", pointer, true);
    document.addEventListener("keydown", keyboard, true);
    return () => {
      document.removeEventListener("pointerdown", pointer, true);
      document.removeEventListener("keydown", keyboard, true);
    };
  }, []);
  const [quizChapter, setQuizChapter] = useState<number | null>(null);
  const [bookQuestionsChapter, setBookQuestionsChapter] = useState<number | null>(null);
  const [deconstructChapter, setDeconstructChapter] = useState<number | null>(null);
  const [recallChapter, setRecallChapter] = useState<number | null>(null);
  const [, setRecallDraftOpen] = useState(false);
  const practisingIn = (idx: number): boolean => quizChapter === idx || recallChapter === idx
    || deconstructChapter === idx || bookQuestionsChapter === idx;
  const [practiceVersion, setPracticeVersion] = useState(0);
  const [focusQuestionId, setFocusQuestionId] = useState<number | null>(null);
  const [focusBookQuestionId, setFocusBookQuestionId] = useState<number | null>(null);
  const chapterStructure = JSON.stringify(study.chapters.map((chapter) =>
    [chapter.idx, chapter.title, chapter.page_start, chapter.page_end]));
  const chapterOutline = JSON.stringify([book.id, book.page_revision, chapterStructure]);
  const onPractised = useCallback(() => setPracticeVersion((value) => value + 1), []);
  const onRecallDraftChange = useCallback((open: boolean) => setRecallDraftOpen(open), []);
  const pinChapter = (idx: number): void => setSelectedChapter({ outline: chapterOutline, idx });
  const openChapterPage = (idx: number, next: number): void => { pinChapter(idx); onPageChange(next); };
  const openChapterCitation = (idx: number, citation: CitationDetail): void => { pinChapter(idx); onCitation(citation); };
  const openPracticeItem = (item: PracticeItem): void => {
    pinChapter(item.chapter_idx);
    onTabChange("chapters");
    setDeconstructChapter(null);
    if (item.kind === "question") {
      setRecallChapter(null);
      setRecallDraftOpen(false);
      setBookQuestionsChapter(null);
      setQuizChapter(item.chapter_idx);
      setFocusQuestionId(item.question_id);
      setFocusBookQuestionId(null);
    } else if (item.kind === "book_question") {
      setRecallChapter(null);
      setRecallDraftOpen(false);
      setQuizChapter(null);
      setFocusQuestionId(null);
      setBookQuestionsChapter(item.chapter_idx);
      setFocusBookQuestionId(item.question_id);
    } else {
      setQuizChapter(null);
      setFocusQuestionId(null);
      setBookQuestionsChapter(null);
      setFocusBookQuestionId(null);
      setRecallChapter(item.chapter_idx);
      setRecallDraftOpen(true);
    }
  };
  const [termQuery, setTermQuery] = useState("");
  const [openTerm, setOpenTerm] = useState<string | null>(null);
  const currentChapter = study.chapters.find((chapter) => page >= chapter.page_start && page <= chapter.page_end);
  const expanded = selectedChapter?.outline === chapterOutline ? selectedChapter.idx : currentChapter?.idx ?? null;
  useEffect(() => { setQuizChapter(null); setBookQuestionsChapter(null); setRecallChapter(null); setRecallDraftOpen(false); setDeconstructChapter(null); }, [book.id, chapterStructure]);
  // Fired once per new "Deconstruct" request from the reader (identified by its nonce).
  const openDeconstruct = useEffectEvent(() => {
    if (!initialDeconstruct) return;
    pinChapter(initialDeconstruct.chapterIdx);
    setQuizChapter(null);
    setBookQuestionsChapter(null);
    setRecallChapter(null);
    setRecallDraftOpen(false);
    setDeconstructChapter(initialDeconstruct.chapterIdx);
  });
  const deconstructNonce = initialDeconstruct?.nonce;
  useEffect(() => {
    if (deconstructNonce !== undefined) openDeconstruct();
  }, [deconstructNonce]);
  const [showIndexOnly, setShowIndexOnly] = useState(false);
  // Back-of-book index entries far outnumber defined terms; listing them first
  // would bury the definitions. A search still covers every entry.
  const { terms, hiddenIndexOnly } = useMemo(() => {
    const query = termQuery.toLocaleLowerCase();
    const matching = study.glossary.filter((term) => term.term.toLocaleLowerCase().includes(query));
    const defined = matching.filter((term) => term.definition);
    const indexOnly = matching.filter((term) => !term.definition);
    const showAll = showIndexOnly || query.length > 0;
    return { terms: showAll ? [...defined, ...indexOnly] : defined, hiddenIndexOnly: showAll ? 0 : indexOnly.length };
  }, [study.glossary, termQuery, showIndexOnly]);
  const indexOnlyCount = useMemo(() => study.glossary.filter((term) => !term.definition).length, [study.glossary]);

  return (
    <section className="study-pane" aria-label="Study with this book">
      <Tabs.Root value={tab} onValueChange={(value) => onTabChange(value as StudyTab)} className="study-tabs">
        <Tabs.List ref={tabListRef} className="tab-list" aria-label="Study content">
          <Tabs.Trigger value="chat">Chat</Tabs.Trigger>
          <Tabs.Trigger value="chapters">Chapter</Tabs.Trigger>
          <Tabs.Trigger value="notes">Notes</Tabs.Trigger>
          <Tabs.Trigger value="practice">Practice</Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="chat" className="tab-content chat-tab">
          <Suspense fallback={<p className="workspace-loading" role="status">Opening book and chat history…</p>}><ChatView book={book} study={study} messages={messages} annotations={annotations} streamingText={streamingText} sending={sending}
            streamingCitations={streamingCitations} chatScope={chatScope} chatEstimate={chatEstimate} chatCacheStatus={chatCacheStatus} onCitation={onCitation}
            chatPhase={chatPhase} onRetryMessage={onRetryMessage} onStop={onStop}
            chatError={chatError} page={page} askSelection={askSelection} chatInputRef={chatInputRef} focusChatInputIfRequested={focusChatInputIfRequested}
            onReprocessRequested={onReprocessRequested}
            onPageChange={onPageChange} onSend={onSend} onRefreshMessages={onRefreshMessages}
            onClearSelection={onClearSelection} onSaveMessage={onSaveMessage} /></Suspense>
        </Tabs.Content>
        <Tabs.Content value="chapters" className="tab-content study-scroll">
          <div className="study-language" hidden={!study.language || study.language === "en"}>{"Study map language: "}{languageName(study.language)}
            {study.language !== "en" ? <button className="button-secondary" onClick={(event) => onReprocessRequested(event.currentTarget)}>View reprocessing estimate</button> : null}
          </div>
          <details className="overview-block" open>
            <summary className="study-section-heading"><h2>Book overview</h2></summary>
            <p className="block-note">The analysis appears as it is generated. Open the source page to check it.</p>
            {study.overview?.status === "error" || study.overview?.status === "failed"
              ? <div className="notice-error" role="alert">Could not process the overview. Use Continue at the top to retry.</div>
              : null}
            <div className="overview-section">
              <h3>Topic</h3>
              <ClaimBlock value={study.overview?.topic} labels={book.page_labels} onPageChange={onPageChange} />
            </div>
            <div className="overview-section">
              <h3>Central problem</h3>
              <ClaimBlock value={study.overview?.central_problem} labels={book.page_labels} onPageChange={onPageChange} />
            </div>
            <div className="overview-section">
              <h3>Main argument</h3>
              <ClaimBlock value={study.overview?.thesis} labels={book.page_labels} onPageChange={onPageChange} />
            </div>
            <div className="overview-section">
              <h3>Key ideas</h3>
              {study.overview?.key_ideas?.length
                ? <ol className="claim-list">{study.overview.key_ideas.map((idea, index) => (
                    <li key={index}><CitedText text={idea.text} citations={idea.citations ?? []}
                      unverifiedCitations={idea.unverified_citations ?? []} labels={book.page_labels} onPageChange={onPageChange} /></li>
                  ))}</ol>
                : <p className="text-muted">Key ideas will appear after analysis.</p>}
            </div>
          </details>
          <div className="study-section-heading">
            <h2>Chapter</h2>
            <p>{currentChapter ? <span className="chapter-location-hint">{"You are in " + currentChapter.title + "."}</span> : "The book structure will appear as it is found."}</p>
          </div>
          {study.chapters.length ? study.chapters.map((chapter: Chapter) => (
            <section key={chapter.idx} className={"chapter-section " + (currentChapter?.idx === chapter.idx ? "chapter-current" : "")}>
              <h3><button className="chapter-heading" aria-expanded={expanded === chapter.idx} onClick={() => setSelectedChapter({ outline: chapterOutline, idx: expanded === chapter.idx ? null : chapter.idx })}>
                <span>
                  <strong>{chapter.title}{currentChapter?.idx === chapter.idx ? <span className="chapter-now">Reading now</span> : null}</strong>
                  <small>{"Page "}{chapter.page_start === chapter.page_end ? chapter.page_start : chapter.page_start + "–" + chapter.page_end}</small>
                </span>
                {["ready", "completed"].includes(chapter.status) ? null : <span className="chapter-status">{chapterStatus(chapter.status)}</span>}
              </button></h3>
              {expanded === chapter.idx ? (
                <div className="chapter-body">
                  {["failed", "error"].includes(chapter.status) ? (
                    <p className="mt-3">This chapter encountered an error.<button className="button-secondary" onClick={() => onRetryChapter(chapter.idx)}>Retry chapter</button></p>
                  ) : null}
                  {chapter.summary && !practisingIn(chapter.idx) ? <div className="mt-4"><h4 className="chapter-subheading">Summary</h4><ClaimBlock value={chapter.summary} labels={book.page_labels} onPageChange={(next) => openChapterPage(chapter.idx, next)} /></div> : null}
                  {chapter.key_points?.length && !practisingIn(chapter.idx) ? <div className="mt-4"><h4 className="chapter-subheading">Key points</h4><ul className="claim-list">{chapter.key_points.map((point, index) => (
                    <li key={index}><CitedText text={point.text} citations={point.citations ?? []}
                      unverifiedCitations={point.unverified_citations ?? []} labels={book.page_labels} onPageChange={(next) => openChapterPage(chapter.idx, next)} /></li>
                  ))}</ul></div> : null}
                  {!chapter.summary && !["failed", "error"].includes(chapter.status)
                    ? <p className="mt-3 text-muted">The summary will appear after this chapter is analyzed.</p> : null}
                  <div className="chapter-actions">
                    <button className="button-primary chapter-quiz-toggle" aria-expanded={quizChapter === chapter.idx}
                      onClick={() => { pinChapter(chapter.idx); setQuizChapter(quizChapter === chapter.idx ? null : chapter.idx); setBookQuestionsChapter(null); setRecallChapter(null); setRecallDraftOpen(false); setDeconstructChapter(null); setFocusQuestionId(null); setFocusBookQuestionId(null); }}>Check understanding</button>
                    {chapter.status === "ready" && chapter.summary && chapter.key_points?.some((point) => point.citation_status === "verified" && point.citations?.length) && study.language === "en"
                      ? <button className="button-subtle chapter-quiz-toggle" aria-expanded={recallChapter === chapter.idx}
                        onClick={() => { pinChapter(chapter.idx); const opening = recallChapter !== chapter.idx; setRecallChapter(opening ? chapter.idx : null); setRecallDraftOpen(opening); setQuizChapter(null); setBookQuestionsChapter(null); setDeconstructChapter(null); }}>
                        {"Free recall"}
                      </button>
                      : null}
                    <button className="button-subtle chapter-quiz-toggle" aria-expanded={deconstructChapter === chapter.idx}
                      onClick={() => { pinChapter(chapter.idx); setQuizChapter(null); setBookQuestionsChapter(null); setRecallChapter(null); setRecallDraftOpen(false); setDeconstructChapter(deconstructChapter === chapter.idx ? null : chapter.idx); }}>Deconstruct an example</button>
                  </div>
                  {chapter.status === "ready" && chapter.summary && (!chapter.key_points?.some((point) => point.citation_status === "verified" && point.citations?.length) || study.language !== "en")
                    ? <p className="mt-3 text-muted">{"Free recall is not available for this chapter yet."} <button className="button-subtle" onClick={(event) => onReprocessRequested(event.currentTarget)}>View reprocessing estimate</button></p> : null}
                  <Suspense fallback={<p className="loading-line" role="status">Loading the book's questions…</p>}><BookQuestionsView key={book.id + ":book:" + chapter.idx} book={book} chapter={chapter}
                    annotations={annotations} open={bookQuestionsChapter === chapter.idx} focusQuestionId={focusBookQuestionId}
                    onToggle={() => { pinChapter(chapter.idx); setBookQuestionsChapter(bookQuestionsChapter === chapter.idx ? null : chapter.idx);
                      setQuizChapter(null); setRecallChapter(null); setRecallDraftOpen(false); setDeconstructChapter(null); setFocusBookQuestionId(null); }}
                    onPageChange={(next) => openChapterPage(chapter.idx, next)} onCitation={(citation) => openChapterCitation(chapter.idx, citation)}
                    onSaveAttempt={onSaveBookQuestionAttempt} onPractised={onPractised} /></Suspense>
                  {chapter.terms?.length && !practisingIn(chapter.idx) ? <div className="mt-4"><h4 className="chapter-subheading">Terms</h4><ul className="claim-list">{chapter.terms.map((term) => (
                    <li key={term.term}><strong>{term.term}</strong> — {term.definition} <button className="citation-chip" onClick={() => openChapterPage(chapter.idx, term.page)}>{citationLabel(term.page, book.page_labels)}</button></li>
                  ))}</ul></div> : null}
                  {quizChapter === chapter.idx ? <Suspense fallback={<p className="loading-line" role="status">Loading comprehension check…</p>}><QuizView key={book.id + ":" + chapter.idx} book={book} chapter={chapter}
                    annotations={annotations} onCitation={(citation) => openChapterCitation(chapter.idx, citation)} onSaveAttempt={onSaveQuizAttempt}
                    onPractised={onPractised} focusQuestionId={focusQuestionId} /></Suspense> : null}
                  {recallChapter === chapter.idx ? <Suspense fallback={<p className="loading-line" role="status">Loading free recall…</p>}><RecallView key={book.id + ":" + chapter.idx} book={book} chapter={chapter}
                    onPageChange={(next) => openChapterPage(chapter.idx, next)} onDraftChange={onRecallDraftChange} onPractised={onPractised} /></Suspense> : null}
                  {deconstructChapter === chapter.idx ? <Suspense fallback={<p className="loading-line" role="status">Loading deconstruction sessions…</p>}><DeconstructView key={book.id + ":" + chapter.idx} book={book} chapter={chapter}
                    initialExample={initialDeconstruct?.chapterIdx === chapter.idx ? initialDeconstruct : null}
                    onSelectionConsumed={onDeconstructConsumed}
                    onCitation={(citation) => openChapterCitation(chapter.idx, citation)} /></Suspense> : null}
                </div>
              ) : null}
            </section>
          )) : <p className="p-5 text-muted">Chapter boundaries are not available yet. You can read the PDF while waiting.</p>}
          <details className="terms-block">
            <summary className="study-section-heading"><h2>Terms</h2>
              <span className="block-count">{formatNumber(study.glossary.filter((term) => term.definition).length)}</span></summary>
            <p className="block-note">Find concepts and open the original page for each definition.</p>
            <label className="field-label block px-5 pb-3">Search terms<input type="search" value={termQuery} onChange={(event) => setTermQuery(event.target.value)} placeholder="Enter a term" />
            </label>
            {terms.length ? <div className="term-list">{terms.map((term) => (
              <section key={term.term} className="term-row">
                <button aria-expanded={openTerm === term.term} onClick={() => setOpenTerm(openTerm === term.term ? null : term.term)}>
                  <strong>{term.term}</strong>
                  <span className="text-sm text-muted">{citationLabel(term.page, book.page_labels)}</span>
                </button>
                {openTerm === term.term ? (
                  <div className="term-definition">
                    <p>{term.definition || "No definition found in the selected pages."}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <CitationButtons pages={[term.page, ...(term.also_pages ?? [])]} labels={book.page_labels} onPageChange={onPageChange} />
                    </div>
                  </div>
                ) : null}
              </section>
            ))}</div> : <p className="p-5 text-muted">{termQuery ? "No matching terms." : hiddenIndexOnly ? "No terms with definitions yet." : "Terms will appear as chapters are analyzed."}</p>}
            {indexOnlyCount && !termQuery ? (
              <div className="px-5 py-4">
                <button className="button-subtle" aria-pressed={showIndexOnly} onClick={() => setShowIndexOnly((value) => !value)}>
                  {showIndexOnly
                    ? "Hide " + formatNumber(indexOnlyCount) + " index-only entries"
                    : "Show " + formatNumber(hiddenIndexOnly) + " index-only entries (no definitions yet)"}
                </button>
              </div>
            ) : null}
          </details>
        </Tabs.Content>
        <Tabs.Content value="notes" className="tab-content">
          <NotesView book={book} chapters={study.chapters} annotations={annotations}
            onOpen={onOpenAnnotation} onUpdate={onUpdateAnnotation} onDelete={onDeleteAnnotation} />
        </Tabs.Content>
        <Tabs.Content value="practice" className="tab-content study-scroll">
          {tab === "practice" ? <Suspense fallback={<p className="practice-empty loading-line" role="status">Loading practice list…</p>}><PracticeView book={book} refreshToken={practiceVersion} onOpen={openPracticeItem} /></Suspense> : null}
        </Tabs.Content>
      </Tabs.Root>
    </section>
  );
}
