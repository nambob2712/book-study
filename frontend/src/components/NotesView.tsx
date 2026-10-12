import { t, useLanguage } from "../locale";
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

const colorLabels: Record<AnnotationColor, string> = {
  yellow: "Vàng", green: "Xanh lá", blue: "Xanh dương",
};

function pageLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

export default function NotesView({ book, chapters, annotations, onOpen, onUpdate, onDelete }: NotesViewProps) {
  const language = useLanguage();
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
      key: "other", title: t("Ngoài chương"),
      items: matched.filter((item) => !ordered.some((chapter) => item.page >= chapter.page_start && item.page <= chapter.page_end)),
    });
    return result.filter((group) => group.items.length).map((group) => ({
      ...group,
      items: group.items.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)),
    }));
  }, [annotations, chapters, filter, query, language]);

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
      setError({ id: annotation.id, message: reason instanceof Error ? reason.message : t("Không lưu được thay đổi.") });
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
      setError({ id: annotation.id, message: reason instanceof Error ? reason.message : t("Không xóa được ghi chú.") });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="study-scroll notes-view">
      <div className="study-section-heading">
        <h2>{t('Ghi chú')}</h2>
        <p>{t('Đánh dấu, ghi chú và câu trả lời đã lưu của riêng cuốn sách này.')}</p>
      </div>
      <div className="notes-controls">
        <label className="field-label">{t('Tìm trong ghi chú')}<input ref={searchRef} type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t("Tìm đoạn hoặc nội dung ghi chú")} />
        </label>
        <label className="field-label">{t('Lọc')}<select value={filter} onChange={(event) => setFilter(event.target.value as typeof filter)}>
            <option value="all">{t('Tất cả')}</option>
            <option value="highlight">{t('Đánh dấu')}</option>
            <option value="note">{t('Ghi chú')}</option>
            <option value="chat_answer">{t('Câu trả lời đã lưu')}</option>
            <option value="quiz_answer">{t('Bài làm đã lưu')}</option>
            <option value="book_question_answer">{t('Bài câu hỏi sách đã lưu')}</option>
          </select>
        </label>
      </div>
      {!groups.length ? <p className="notes-empty">{annotations.length
        ? t("Không có ghi chú khớp bộ lọc.")
        : t("Chưa có ghi chú. Chọn một đoạn trong PDF để đánh dấu hoặc thêm ghi chú.")}</p> : null}
      {groups.map((group) => (
        <section key={group.key} className="notes-group" aria-label={group.title}>
          <h3>{group.title} <span>{group.items.length}</span></h3>
          {group.items.map((annotation) => (
            <article key={annotation.id} className="notes-row">
              <div className="notes-row-meta">
                <span className={"notes-color-key annotation-" + annotation.color} aria-hidden="true" />
                <span>{annotation.source === "chat_answer" ? t("Câu trả lời đã lưu") : annotation.source === "quiz_answer" ? t("Bài làm đã lưu") : annotation.source === "book_question_answer" ? t("Bài câu hỏi sách đã lưu") : annotation.kind === "note" ? t("Ghi chú") : t("Đánh dấu")}</span>
                <span>{pageLabel(annotation.page, book.page_labels)}</span>
              </div>
              <button className="notes-quote" onClick={() => onOpen(annotation)} aria-label={t("Mở ") + pageLabel(annotation.page, book.page_labels) + ": " + annotation.quote.slice(0, 80)}>
                “{annotation.quote}”
              </button>
              {annotation.kind === "note" && annotation.note_body !== annotation.quote
                ? <p className="notes-body">{annotation.note_body}</p> : null}
              <div className="notes-row-actions">
                <button className="button-subtle" onClick={() => onOpen(annotation)}>{t('Mở trang')}</button>
                <button id={"notes-edit-" + annotation.id} className="button-subtle" aria-expanded={editId === annotation.id} onClick={() => editId === annotation.id ? setEditId(null) : beginEdit(annotation)}>{t('Sửa')}</button>
                <button className="button-subtle notes-delete" disabled={busyId !== null} onClick={() => void remove(annotation)}>{t('Xóa')}</button>
              </div>
              {editId === annotation.id ? (
                <div className="notes-editor">
                  {annotation.kind === "note" ? <label className="field-label">{t('Nội dung ghi chú')}<textarea value={draftBody} onChange={(event) => setDraftBody(event.target.value)} rows={3} />
                  </label> : null}
                  <div className="notes-color-options" role="group" aria-label={t("Màu đánh dấu")}>
                    {(Object.keys(colorLabels) as AnnotationColor[]).map((color) => (
                      <button key={color} className={"annotation-color-button annotation-" + color + (draftColor === color ? " active" : "")}
                        aria-pressed={draftColor === color} onClick={() => setDraftColor(color)}>{t(colorLabels[color])}</button>
                    ))}
                  </div>
                  <button className="button-primary" disabled={busyId !== null || (annotation.kind === "note" && !draftBody.trim())}
                    onClick={() => void save(annotation)}>{t('Lưu thay đổi')}</button>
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
