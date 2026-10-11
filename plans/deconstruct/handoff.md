# Handoff: deconstruct

Status: COMPLETE_WITH_CONCERNS · From: Claude · To: Codex · 2026-10-11

Objective: implement [plan.md](plan.md) and prove its acceptance table.

## Working conditions

- This directory is a git worktree on its own branch. A second Codex session is building the same plan
  in a sibling worktree, and other sessions work in the main checkout. Stay inside this worktree; never
  read the sibling attempt.
- There is no `backend/.env` here, so no real model call is possible. Use the fake provider. Do not
  create keys.
- Create a private Python environment here (`~/.local/bin/uv venv .venv`, then install the project with
  its `test` extra) and run `npm ci` in `frontend/`. Do not use the main checkout's environments.
- For browser tests set `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`
  (read-only model cache). Ports 8766 and 8767 are shared by every session on this machine: check they
  are free first; if not, wait and retry for up to ten minutes. Never stop a process you did not start.
- Do not commit or push. Do not put plan labels in code, comments, test names or file names. Follow
  `CLAUDE.md`; record choices in `plans/book-study-mvp/decisions.md`.
- Finish with `plans/deconstruct/evidence.md` and a "Result" section here (files changed, commands and measured
  results, open risks, what you would do differently). Final status: `COMPLETE`,
  `COMPLETE_WITH_CONCERNS` or `BLOCKED`.

## Result

Đã triển khai luồng Mổ xẻ trong worktree này; xem [evidence.md](evidence.md) để đối chiếu X1–X6 và giới hạn kiểm chứng. Không commit hoặc push.

- **Files changed:** backend `api_deconstruct.py`, `deconstruct.py`, `deconstruct_candidates.py`, `deconstruct_store.py`, `db.py`, `api.py`, `provider_anthropic.py`, `provider_core.py`, migration `012`; frontend `DeconstructView.tsx`, `PdfReader.tsx`, `StudyPanel.tsx`, `App.tsx`, API/types/locale/styles; fake browser fixture và test; README, quyết định và hai tệp plan này. Danh sách chính xác có trong `git status --short` của worktree.
- **Measured results:** 15 test Deconstruct/migration đạt; toàn bộ backend **157 passed, 56 warnings**; typecheck đạt; Vite build đạt; `git diff --check` đạt. Playwright focused **1 failed/1 trước khi UI tải** trên Chrome/Chromium/WebKit do engine abort. Toàn bộ browser suite và bốn screenshot chưa chạy/được tạo.
- **Open risks:** chưa kiểm thử tương tác/ảnh thực và model thật; phép ghép citation của một lượt nhiều bước chưa có bằng chứng gắn từng output block; sửa tập trang bất đồng bộ có khe đua đã tồn tại, dù bước lưu phiên chặn nguồn cũ. Không gọi API trả phí.
- **Nếu làm lại:** kiểm tra trước khả năng khởi động browser trên host để có thể chụp bằng chứng UI ngay khi giao diện đầu tiên chạy được; đưa mức giữ ngân sách và kiểm tra nguồn cho Basis vào thiết kế/test đầu tiên.
- **Merge note:** migration `011` vắng trong worktree này vì được dành cho nhánh khác. Bộ chạy migration hiện theo dõi số đã áp dụng riêng để `012` chạy ngay và `011` vẫn chạy được khi xuất hiện sau; test migration muộn đã đạt. Cần giữ cả hai migration khi hợp nhất.
