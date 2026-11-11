import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { formatDate, formatNumber, t } from "../locale";
import type { Book, PracticeItem, PracticeResponse } from "../types";

interface PracticeViewProps {
  book: Book;
  refreshToken: number;
  onOpen: (item: PracticeItem) => void;
}

const itemKey = (item: PracticeItem): string => `${item.kind}:${item.chapter_idx}:${item.question_id ?? ""}`;

export default function PracticeView({ book, refreshToken, onOpen }: PracticeViewProps) {
  const [practice, setPractice] = useState<PracticeResponse | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let active = true;
    setPractice(null);
    setError("");
    api.practice(book.id).then((result) => { if (active) setPractice(result); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : t("Không tải được danh sách luyện lại.")); });
    return () => { active = false; };
  }, [book.id, refreshToken]);

  const changeReminder = async (item: PracticeItem, suppressed: boolean): Promise<void> => {
    const key = itemKey(item);
    setBusy(key);
    setError("");
    try {
      setPractice(await api.setPracticeReminder(book.id, item, suppressed));
      requestAnimationFrame(() => headingRef.current?.focus());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("Không đổi được lời nhắc ôn tập."));
    } finally {
      setBusy(null);
    }
  };

  const rows = (items: PracticeItem[], showReminder = false) => (
    <ul className="practice-list">
      {items.map((item) => <li className="practice-row" key={itemKey(item)}>
        <div className="practice-row-main">
          <button className="practice-open" onClick={() => onOpen(item)}>
            <span className="practice-kind">{item.kind === "question" ? t("Câu hỏi") : item.kind === "book_question" ? t("Câu hỏi của sách") : t("Nhớ lại chương")}</span>
            <strong>{item.title}</strong>
            <span className="practice-go" aria-hidden="true">{t("Luyện ngay ›")}</span>
          </button>
          <span className="text-muted text-sm">{formatDate(item.latest_at)}{item.grade ? ` · ${t(item.grade === "correct" ? "Đúng" : item.grade === "partly" ? "Một phần" : "Chưa đạt")}` : ""}</span>
          {item.stale ? <span className="text-muted text-sm">{t("Nguồn đã cũ; tạo lại câu hỏi trước khi trả lời.")}</span> : null}
        </div>
        {showReminder ? <button className="button-subtle" disabled={busy !== null}
          onClick={() => void changeReminder(item, !item.suppressed)}>
          {item.suppressed ? t("Bật nhắc lại") : t("Đã vững, thôi nhắc")}
        </button> : null}
      </li>)}
    </ul>
  );

  return <div className="practice-view">
    <div className="study-section-heading">
      <h2 ref={headingRef} tabIndex={-1}>{t("Cần luyện lại")}</h2>
      <p>{t("Mục chưa vững có thể luyện ngay; mục đã vững đến hạn sau 3 ngày kể từ lần làm gần nhất.")}</p>
    </div>
    {error ? <div className="notice-error practice-error" role="alert">{error} <button className="button-secondary" onClick={() => { setError(""); setPractice(null); api.practice(book.id).then(setPractice).catch((reason: unknown) => setError(reason instanceof Error ? reason.message : t("Không tải được danh sách luyện lại."))); }}>{t("Thử lại")}</button></div> : null}
    {!practice && !error ? <p className="practice-empty loading-line" role="status">{t("Đang tải danh sách luyện lại…")}</p> : null}
    {practice && !practice.not_solid.length && !practice.due.length && !practice.suppressed.length
      ? <p className="practice-empty" role="status">{t("Chưa có mục nào. Làm Kiểm tra mức hiểu ở tab Chương; câu chưa vững sẽ hiện ở đây.")}</p> : null}
    {practice && (practice.not_solid.length || practice.due.length || practice.suppressed.length) ? <>
      <p className="sr-only" role="status">{formatNumber(practice.total_count)} {t("mục cần luyện lại")}</p>
      <section className="practice-group" aria-labelledby="practice-not-solid">
        <h3 id="practice-not-solid">{t("Chưa vững")} <span>({formatNumber(practice.not_solid.length)})</span></h3>
        {practice.not_solid.length ? rows(practice.not_solid) : <p className="practice-empty">{t("Chưa có mục nào trong nhóm này.")}</p>}
      </section>
      <section className="practice-group" aria-labelledby="practice-due">
        <h3 id="practice-due">{t("Đến hạn ôn")} <span>({formatNumber(practice.due.length)})</span></h3>
        {practice.due.length ? rows(practice.due, true) : <p className="practice-empty">{t("Chưa có mục nào đến hạn.")}</p>}
        {practice.suppressed.length ? <div className="practice-suppressed">
          <h4>{t("Đã tắt nhắc")}</h4>
          {rows(practice.suppressed, true)}
        </div> : null}
      </section>
    </> : null}
  </div>;
}
