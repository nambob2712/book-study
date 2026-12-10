import { COLOR_LABELS } from "../locale";
import { useMemo, useRef, useState } from "react";
import type { Annotation, AnnotationColor, Book, Chapter } from "../types";

interface NotesViewProps {
  book: Book;
  chapters: Chapter[];
  annotations: Annotation[];
  onOpen: (annotation: Annotation) => void;
  onUpdate: (id: string | number, update: { color?: AnnotationColor; note_body?: string | null }) => Promise<void>;
  onDelete: (id: string | number) => Promise<void>;
}

function pageLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

export default function NotesView({ book, chapters, annotations, onOpen, onUpdate, onDelete }: NotesViewProps) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | "highlight" | "note" | "chat_answer" | "quiz_answer" | "book_question_answer">("all");
  const [editId, setEditId] = useState<string | number | null>(null);
  const [draftBody, setDraftBody] = useState("");
  const [draftColor, setDraftColor] = useState<AnnotationColor>("yellow");
  const [busyId, setBusyId] = useState<string | number | null>(null);
  const [error, setError] = useState<{ id: string | number; message: string } | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  const groups = useMemo(() => {
    const matched = annotations.filter((item) => {
      if (filter === "chat_answer" && item.source !== "chat_answer") return false;
      if (filter === "quiz_answer" && item.source !== "quiz_answer") return false;
      if (filter === "book_question_answer" && item.source !== "book_question_answer") return false;
      if (filter === "highlight" && item.kind !== "highlight") return false;
      if (filter === "note" && (item.kind !== "note" || item.source !== "reader")) return false;
      const needle = query.trim().toLocaleLowerCase();
      return !needle || (item.quote + " " + (item.note_body ?? "")).toLocaleLowerCase().includes(needle);
    });
    const ordered = [...chapters].sort((a, b) => a.page_start - b.page_start);
    const result = ordered.map((chapter) => ({
      key: String(chapter.idx),
      title: chapter.title,
      items: matched.filter((item) => item.page >= chapter.page_start && item.page <= chapter.page_end),
    }));
    result.push({
      key: "other", title: "Outside chapters",
      items: matched.filter((item) => !ordered.some((chapter) => item.page >= chapter.page_start && item.page <= chapter.page_end)),
    });
    return result.filter((group) => group.items.length).map((group) => ({
      ...group,
      items: group.items.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)),
    }));
  }, [annotations, chapters, filter, query]);

  const beginEdit = (annotation: Annotation): void => {
    setEditId(annotation.id);
    setDraftBody(annotation.note_body ?? "");
    setDraftColor(annotation.color);
    setError(null);
  };

  const save = async (annotation: Annotation): Promise<void> => {
    if (busyId !== null || (annotation.kind === "note" && !draftBody.trim())) return;
    setBusyId(annotation.id);
    setError(null);
    try {
      await onUpdate(annotation.id, annotation.kind === "note"
        ? { color: draftColor, note_body: draftBody.trim() }
        : { color: draftColor });
      setEditId(null);
      requestAnimationFrame(() => document.getElementById("notes-edit-" + annotation.id)?.focus());
    } catch (reason) {
      setError({ id: annotation.id, message: reason instanceof Error ? reason.message : "Could not save changes." });
    } finally {
      setBusyId(null);
    }
  };

  const remove = async (annotation: Annotation): Promise<void> => {
    if (busyId !== null) return;
    setBusyId(annotation.id);
    setError(null);
    try {
      await onDelete(annotation.id);
      setEditId(null);
      requestAnimationFrame(() => searchRef.current?.focus());
    } catch (reason) {
      setError({ id: annotation.id, message: reason instanceof Error ? reason.message : "Could not delete note." });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="study-scroll notes-view">
      <div className="study-section-heading">
        <h2>Notes</h2>
        <p>Highlights, notes, and saved answers for this book only.</p>
      </div>
      <div className="notes-controls">
        <label className="field-label">Search notes<input ref={searchRef} type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search quotes or note text" />
        </label>
        <label className="field-label">Filter<select value={filter} onChange={(event) => setFilter(event.target.value as typeof filter)}>
            <option value="all">All</option>
            <option value="highlight">Highlight</option>
            <option value="note">Notes</option>
            <option value="chat_answer">Saved answers</option>
            <option value="quiz_answer">Saved quiz answers</option>
            <option value="book_question_answer">Saved book-question answers</option>
          </select>
        </label>
      </div>
      {!groups.length ? <p className="notes-empty">{annotations.length
        ? "No notes match the filter."
        : "No notes yet. Select text in the PDF to highlight it or add a note."}</p> : null}
      {groups.map((group) => (
        <section key={group.key} className="notes-group" aria-label={group.title}>
          <h3>{group.title} <span>{group.items.length}</span></h3>
          {group.items.map((annotation) => (
            <article key={annotation.id} className="notes-row">
              <div className="notes-row-meta">
                <span className={"notes-color-key annotation-" + annotation.color} aria-hidden="true" />
                <span>{annotation.source === "chat_answer" ? "Saved answers" : annotation.source === "quiz_answer" ? "Saved quiz answers" : annotation.source === "book_question_answer" ? "Saved book-question answers" : annotation.kind === "note" ? "Notes" : "Highlight"}</span>
                <span>{pageLabel(annotation.page, book.page_labels)}</span>
              </div>
              <button className="notes-quote" onClick={() => onOpen(annotation)} aria-label={"Open " + pageLabel(annotation.page, book.page_labels) + ": " + annotation.quote.slice(0, 80)}>
                “{annotation.quote}”
              </button>
              {annotation.kind === "note" && annotation.note_body !== annotation.quote
                ? <p className="notes-body">{annotation.note_body}</p> : null}
              <div className="notes-row-actions">
                <button className="button-subtle" onClick={() => onOpen(annotation)}>Open page</button>
                <button id={"notes-edit-" + annotation.id} className="button-subtle" aria-expanded={editId === annotation.id} onClick={() => editId === annotation.id ? setEditId(null) : beginEdit(annotation)}>Edit</button>
                <button className="button-subtle notes-delete" disabled={busyId !== null} onClick={() => void remove(annotation)}>Remove</button>
              </div>
              {editId === annotation.id ? (
                <div className="notes-editor">
                  {annotation.kind === "note" ? <label className="field-label">Note content<textarea value={draftBody} onChange={(event) => setDraftBody(event.target.value)} rows={3} />
                  </label> : null}
                  <div className="notes-color-options" role="group" aria-label="Highlight color">
                    {(Object.keys(COLOR_LABELS) as AnnotationColor[]).map((color) => (
                      <button key={color} className={"annotation-color-button annotation-" + color + (draftColor === color ? " active" : "")}
                        aria-pressed={draftColor === color} onClick={() => setDraftColor(color)}>{COLOR_LABELS[color]}</button>
                    ))}
                  </div>
                  <button className="button-primary" disabled={busyId !== null || (annotation.kind === "note" && !draftBody.trim())}
                    onClick={() => void save(annotation)}>Save changes</button>
                </div>
              ) : null}
              {error?.id === annotation.id ? <p className="annotation-action-error" role="alert">{error.message}</p> : null}
            </article>
          ))}
        </section>
      ))}
    </div>
  );
}
