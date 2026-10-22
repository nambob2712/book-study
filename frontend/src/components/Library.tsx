import { formatNumber, localizeServerText, t } from "../locale";
import type { Book } from "../types";
import { statusText } from "../book-status";
import bookKeeperBadge from "../assets/brand/book-keeper-badge.svg?no-inline";
import { useEffect, useRef } from "react";

export default function Library({
  books,
  loading,
  error,
  onAdd,
  onOpen,
  onRemove,
  onRetry,
}: {
  books: Book[];
  loading: boolean;
  error: string;
  onAdd: (opener: HTMLButtonElement) => void;
  onOpen: (id: string) => void;
  onRemove: (book: Book) => void;
  onRetry: () => void;
}) {
  const titleRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => titleRef.current?.focus(), []);
  return (
    <main className="library-page">
      <header className="library-header">
        <div>
          <h1 className="library-brand" ref={titleRef} tabIndex={-1}><img src={bookKeeperBadge} alt="" aria-hidden="true" /><span>Book Keeper</span></h1>
          <p className="mt-1 text-muted">{t('Đọc PDF và đối chiếu từng nhận xét với trang gốc.')}</p>
        </div>
        <button className="button-primary" onClick={(event) => onAdd(event.currentTarget)}>{t('+ Thêm sách')}</button>
      </header>
      {error ? (
        <div className="notice-error mt-6" role="alert">
          <span>{error}</span>
          <button className="button-secondary" onClick={onRetry}>{t('Thử lại')}</button>
        </div>
      ) : null}
      {loading ? <p className="library-loading" role="status">{t('Đang tải thư viện…')}</p> : null}
      {!loading && !books.length && !error ? (
        <div className="library-empty">
          <h2 className="text-lg font-medium text-ink">{t('Chưa có sách')}</h2>
          <p className="mt-2 text-muted">{t('Thêm một PDF có lớp chữ hoặc thả tệp vào cửa sổ này để bắt đầu.')}</p>
          <button className="button-primary mt-5" onClick={(event) => onAdd(event.currentTarget)}>{t('Chọn PDF')}</button>
        </div>
      ) : null}
      {books.length ? (
        <section className="library-list" aria-label={t("Sách đã thêm")}>
          {books.map((book) => (
            <article className="book-row" key={book.id}>
              <div className="min-w-0">
                <h2 className="book-title font-medium text-ink" title={book.title}>{book.title}</h2>
                <p className="mt-1 text-sm text-muted">{formatNumber(book.page_count)}{t(" trang")}
                  {book.last_page && book.last_page > 1
                    ? t(" · Đang ở trang ") + formatNumber(book.last_page) + "/" + formatNumber(book.page_count)
                      + " (" + Math.round((book.last_page / book.page_count) * 100) + "%)"
                    : ""}
                  {book.status !== "ready" && book.status !== "completed" ? " · " + statusText(book) : ""}
                  {book.practice_count ? <span className="book-due"> · {formatNumber(book.practice_count)}{t(" mục cần ôn")}</span> : null}
                </p>
                {book.warning ? <p className="mt-2 text-sm text-danger" role="alert">{localizeServerText(book.warning, t("Có lỗi khi xử lý sách."))}</p> : null}
                {book.status !== "ready" && book.status !== "completed" && typeof book.progress === "number"
                  ? <div className="book-progress" role="progressbar" aria-label={t("Tiến độ ") + book.title}
                      aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(book.progress)}><span style={{ width: Math.max(0, Math.min(100, book.progress)) + "%" }} /></div>
                  : null}
              </div>
              <div className="flex shrink-0 items-center gap-2">
                
                <button className="button-secondary" onClick={() => onOpen(book.id)}>
                  {["processing", "parsing", "indexing", "summarizing"].includes(book.status) ? t("Đọc ngay") : t("Tiếp tục")}
                </button>
                <button className="button-subtle book-remove" onClick={() => onRemove(book)} aria-label={t("Xoá ") + book.title + t(" khỏi thư viện")}>
                  {t('Xoá')}
                </button>
              </div>
            </article>
          ))}
        </section>
      ) : null}
      <p className="library-drop-hint">{t('Bạn cũng có thể thả một tệp PDF vào cửa sổ này.')}</p>
    </main>
  );
}
