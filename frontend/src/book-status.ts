import { t } from "./locale";
import type { Book } from "./types";

export function statusText(book: Book): string {
  const names: Record<string, string> = {
    ready: t("Sẵn sàng"),
    completed: t("Sẵn sàng"),
    processing: t("Đang phân tích"),
    indexing: t("Đang lập chỉ mục"),
    parsing: t("Đang đọc PDF"),
    summarizing: t("Đang tạo bản đồ học"),
    paused: t("Tạm dừng · Tiếp tục"),
    error: t("Có lỗi · Thử lại"),
    failed: t("Có lỗi · Thử lại"),
    partial: t("Một phần hoàn tất · Tiếp tục"),
    needs_page_check: t("Cần rà trang"),
  };
  return names[book.status] ?? book.status;
}
