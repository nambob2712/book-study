import { useState } from "react";
import { t } from "../locale";

interface PageWindowPagerProps {
  pageCount: number;
  windowStart: number;
  onWindowStart: (start: number) => void;
}

// Moves the 12-page thumbnail window. The page field applies on Enter or when it loses focus,
// so a reader can type a page number of any length.
export default function PageWindowPager({ pageCount, windowStart, onWindowStart }: PageWindowPagerProps) {
  const [draft, setDraft] = useState<string | null>(null);

  const commit = (): void => {
    if (draft === null) return;
    const page = Math.max(1, Math.min(pageCount, Number(draft) || 1));
    onWindowStart(Math.floor((page - 1) / 12) * 12 + 1);
    setDraft(null);
  };

  return (
    <>
      <button className="button-subtle" disabled={windowStart <= 1} onClick={() => onWindowStart(Math.max(1, windowStart - 12))}>{t("Trước")}</button>
      <span className="flex items-center gap-1 text-sm text-muted">
        <input className="page-jump" type="number" min={1} max={pageCount} aria-label={t("Xem quanh trang")}
          value={draft ?? String(windowStart)} onChange={(event) => setDraft(event.target.value)}
          onBlur={commit} onKeyDown={(event) => { if (event.key === "Enter") commit(); }} />
        –{Math.min(pageCount, windowStart + 11)}
      </span>
      <button className="button-subtle" disabled={windowStart + 12 > pageCount} onClick={() => onWindowStart(windowStart + 12)}>{t("Sau")}</button>
    </>
  );
}
