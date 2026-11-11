import { formatNumber, localizeServerText, t } from "../locale";
import type { Book } from "../types";
import { statusText } from "../book-status";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import bookStudyBadge from "../assets/brand/book-study-badge.svg?no-inline";
import { Suspense, lazy, useEffect, useRef } from "react";

const BookCover = lazy(() => import("./BookCover"));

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
          <h1 className="library-brand" ref={titleRef} tabIndex={-1}><img src={bookStudyBadge} alt="" aria-hidden="true" /><span>Book Study</span></h1>
          <p className="mt-1 text-muted">{t('Đọc PDF và đối chiếu từng nhận xét với trang gốc.')}</p>
        </div>
        <button className="button-primary" onClick={(event) => onAdd(event.currentTarget)}>
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false"><path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
          {t('Thêm sách')}
        </button>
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
          <img className="library-empty-mark" src={bookStudyBadge} alt="" aria-hidden="true" />
          <h2 className="text-lg font-medium text-ink">{t('Chưa có sách')}</h2>
          <p className="mt-2 text-muted">{t('Thêm một PDF có lớp chữ hoặc thả tệp vào cửa sổ này để bắt đầu.')}</p>
          <button className="button-primary mt-5" onClick={(event) => onAdd(event.currentTarget)}>{t('Chọn PDF')}</button>
        </div>
      ) : null}
      {books.length ? (
        <section className="library-list" aria-label={t("Sách đã thêm")}>
          {books.map((book) => (
            <article className="book-card" key={book.id}>
              <Suspense fallback={
                <div className="book-cover" aria-hidden="true"><div className="book-cover-placeholder">{book.title.slice(0, 1)}</div></div>
              }>
                <BookCover bookId={book.id} title={book.title} />
              </Suspense>
              <div className="book-card-body">
                <h2 className="book-title text-ink" title={book.title}>
                  <button className="book-open" aria-label={t("Mở ") + book.title}
                    onClick={() => onOpen(book.id)}>{book.title}</button>
                </h2>
                <p className="book-meta text-sm text-muted">{formatNumber(book.page_count)}{t(" trang")}
                  {book.status !== "ready" && book.status !== "completed"
                    ? <span className="book-status-line"> · {statusText(book)}</span>
                    : null}
                  {book.practice_count ? <span className="book-due"> · {formatNumber(book.practice_count)}{t(" mục cần ôn")}</span> : null}
                </p>
                {book.last_page && book.last_page > 1 && book.page_count > 0 ? (
                  <>
                    <div className="book-progress" role="progressbar" aria-label={t("Tiến độ đọc ") + book.title}
                      aria-valuemin={0} aria-valuemax={100}
                      aria-valuenow={Math.min(100, Math.round((book.last_page / book.page_count) * 100))}>
                      <span style={{ width: Math.min(100, Math.round((book.last_page / book.page_count) * 100)) + "%" }} />
                    </div>
                    <span className="sr-only">{t("Đang ở trang ")}{formatNumber(book.last_page)}/{formatNumber(book.page_count)}
                      {" (" + Math.round((book.last_page / book.page_count) * 100) + "%)"}</span>
                  </>
                ) : null}
                {book.warning ? <p className="mt-2 text-sm text-danger" role="alert">{localizeServerText(book.warning, t("Có lỗi khi xử lý sách."))}</p> : null}
                {book.status !== "ready" && book.status !== "completed" && typeof book.progress === "number"
                  ? <div className="book-progress" role="progressbar" aria-label={t("Tiến độ ") + book.title}
                      aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(book.progress)}><span style={{ width: Math.max(0, Math.min(100, book.progress)) + "%" }} /></div>
                  : null}
              </div>
              <DropdownMenu.Root>
                <DropdownMenu.Trigger asChild>
                  <button className="button-subtle book-menu-trigger" aria-label={t("Tùy chọn cho ") + book.title}>⋯</button>
                </DropdownMenu.Trigger>
                <DropdownMenu.Portal>
                  <DropdownMenu.Content className="book-menu" align="end" sideOffset={4}>
                    <DropdownMenu.Item className="book-menu-item" onSelect={() => onRemove(book)}>
                      {t("Xoá ")}{book.title}{t(" khỏi thư viện")}
                    </DropdownMenu.Item>
                  </DropdownMenu.Content>
                </DropdownMenu.Portal>
              </DropdownMenu.Root>
            </article>
          ))}
        </section>
      ) : null}
      <p className="library-drop-hint">{t('Bạn cũng có thể thả một tệp PDF vào cửa sổ này.')}</p>
    </main>
  );
}
