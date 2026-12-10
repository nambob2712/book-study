import { localizeServerText, t } from "../locale";
import { Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Document, Page, pdfjs } from "react-pdf";
import pdfWorkerUrl from "../pdf-worker.ts?worker&url";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import type { Annotation, AnnotationColor, AnnotationRect, Chapter, CitationDetail, NewAnnotation } from "../types";
import LazyErrorBoundary from "./LazyErrorBoundary";

pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

const colors: Array<{ id: AnnotationColor; label: string }> = [
  { id: "yellow", label: "Vàng" }, { id: "green", label: "Xanh lá" }, { id: "blue", label: "Xanh dương" },
];

interface PdfReaderProps {
  bookId: string;
  page: number;
  pageCount: number;
  pageLabels?: Record<string, string>;
  labelUncertainPages?: number[];
  chapters: Chapter[];
  annotations: Annotation[];
  annotationFocus: { id: string | number; page: number; nonce: number } | null;
  citationFocus: { citation: CitationDetail; nonce: number } | null;
  pageIncluded: boolean;
  onPageChange: (page: number) => void;
  onExplain: (selection: string) => void;
  onAsk: (selection: string) => void;
  onDeconstruct: (selection: string, page: number) => boolean;
  onCreateAnnotation: (annotation: NewAnnotation) => Promise<void>;
  onUpdateAnnotation: (id: string | number, update: { color?: AnnotationColor; note_body?: string | null }) => Promise<void>;
  onDeleteAnnotation: (id: string | number) => Promise<void>;
  readingMode: boolean;
  onReadingModeChange: (value: boolean) => void;
  barSlot: HTMLElement | null;
  onReviewChapter: () => void;
}

interface SelectedText {
  text: string;
  rects: AnnotationRect[];
  top: number;
  left: number;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function popoverPosition(box: DOMRect): { top: number; left: number } {
  return {
    top: clamp(box.bottom + 8, 8, Math.max(8, window.innerHeight - 310)),
    left: clamp(box.left, 8, Math.max(8, window.innerWidth - 290)),
  };
}

function normalizedRects(range: Range, pageBox: DOMRect): AnnotationRect[] {
  return Array.from(range.getClientRects()).flatMap((box) => {
    const x1 = clamp(box.left - pageBox.left, 0, pageBox.width);
    const y1 = clamp(box.top - pageBox.top, 0, pageBox.height);
    const x2 = clamp(box.right - pageBox.left, 0, pageBox.width);
    const y2 = clamp(box.bottom - pageBox.top, 0, pageBox.height);
    if (x2 - x1 < 1 || y2 - y1 < 1) return [];
    return [{
      x: +(x1 / pageBox.width).toFixed(6), y: +(y1 / pageBox.height).toFixed(6),
      width: +((x2 - x1) / pageBox.width).toFixed(6), height: +((y2 - y1) / pageBox.height).toFixed(6),
    }];
  }).slice(0, 120);
}

function citationNeedles(citedText: string): string[] {
  const normalize = (text: string): string => text.trim().replace(/\s+/gu, " ").toLocaleLowerCase();
  const raw = normalize(citedText);
  // Docling can mark source words as Markdown even though the PDF text layer
  // contains only the words. Keep exponentiation such as `x ** 2` intact.
  const withoutMarkers = citedText.replace(/\r\n?/gu, "\n")
    .replace(/^\s*```[^\n]*$/gmu, "")
    .replace(/^\s{0,3}#{1,6}\s+/gmu, "")
    .replace(/`([^`\n]+)`/gu, "$1")
    .replace(/(?<![\p{L}\p{N}_])\*\*(\S(?:[^*\n]*?\S)?)\*\*(?![\p{L}\p{N}_])/gu, "$1")
    .replace(/(?<![\p{L}\p{N}_*])\*(\S(?:[^*\n]*?\S)?)\*(?![\p{L}\p{N}_*])/gu, "$1")
    .replace(/^\s*\*\*\s+(?=\p{L})/gmu, "");
  const cleaned = normalize(withoutMarkers);
  return cleaned && cleaned !== raw ? [raw, cleaned] : raw ? [raw] : [];
}

function citationRects(textLayer: HTMLElement, pageElement: HTMLElement, citedText: string): AnnotationRect[] {
  const walker = document.createTreeWalker(textLayer, NodeFilter.SHOW_TEXT);
  const positions: Array<{ node: Text; offset: number }> = [];
  let searchable = "";
  let node: Node | null;
  while ((node = walker.nextNode())) {
    const textNode = node as Text;
    for (let offset = 0; offset < textNode.data.length; offset++) {
      const character = textNode.data[offset];
      if (/\s/u.test(character)) {
        if (searchable.endsWith(" ") || !searchable) continue;
        searchable += " ";
      } else searchable += character.toLocaleLowerCase();
      positions.push({ node: textNode, offset });
    }
  }
  const needles = citationNeedles(citedText);
  const needle = needles.find((candidate) => searchable.includes(candidate));
  let first: (typeof positions)[number] | undefined;
  let last: (typeof positions)[number] | undefined;
  if (needle) {
    const start = searchable.indexOf(needle);
    first = positions[start];
    last = positions[start + needle.length - 1];
  } else {
    // PDF text spans can join words at a line boundary while the citation
    // contains a space. Match a sufficiently long quote without whitespace,
    // then map its ends back to the original text nodes for highlighting.
    let compact = "";
    const compactPositions: typeof positions = [];
    for (let index = 0; index < searchable.length; index++) {
      if (searchable[index] === " ") continue;
      compact += searchable[index];
      compactPositions.push(positions[index]);
    }
    const compactNeedle = needles.map((candidate) => candidate.replace(/\s+/gu, ""))
      .find((candidate) => candidate.length >= 24 && compact.includes(candidate));
    if (!compactNeedle) return [];
    const start = compact.indexOf(compactNeedle);
    first = compactPositions[start];
    last = compactPositions[start + compactNeedle.length - 1];
  }
  if (!first || !last) return [];
  const range = document.createRange();
  range.setStart(first.node, first.offset);
  range.setEnd(last.node, last.offset + 1);
  return normalizedRects(range, pageElement.getBoundingClientRect());
}

// 100 percent fits the whole page in the reading area; the range stops at 300 percent to keep the canvas affordable.
const MIN_ZOOM = 0.5;
const MAX_ZOOM = 3;
type ZoomAnchor = { fx: number; fy: number; clientX: number; clientY: number };
const clampZoom = (value: number): number => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(value * 100) / 100));

function readStoredZoom(bookId: string): number {
  try {
    const value = Number(localStorage.getItem("book-study:zoom:" + bookId));
    return Number.isFinite(value) && value >= MIN_ZOOM && value <= MAX_ZOOM ? value : 1;
  } catch {
    return 1;
  }
}

export default function PdfReader({
  bookId, page, pageCount, pageLabels, labelUncertainPages, chapters, annotations, annotationFocus, citationFocus,
  pageIncluded, onPageChange, onExplain, onAsk, onDeconstruct, onCreateAnnotation, onUpdateAnnotation, onDeleteAnnotation,
  readingMode, onReadingModeChange, barSlot, onReviewChapter,
}: PdfReaderProps) {
  const readerRef = useRef<HTMLElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const outlineTriggerRef = useRef<HTMLButtonElement>(null);
  const readingToggleRef = useRef<HTMLButtonElement>(null);
  const pendingEdgeRef = useRef<{ edge: "top" | "bottom"; epoch: number } | null>(null);
  useEffect(() => {
    setZoom(readStoredZoom(bookId));
  }, [bookId]);
  const changeZoom = (next: number): void => {
    zoomRef.current = next;
    setZoom(next);
    try {
      localStorage.setItem("book-study:zoom:" + bookId, String(next));
    } catch {
      // Without storage the zoom still changes; it is only not remembered.
    }
  };
  const annotationTriggerRef = useRef<HTMLElement | null>(null);
  const handledFocusRef = useRef<string | null>(null);
  const handledCitationRef = useRef<string | null>(null);
  const [stageSize, setStageSize] = useState({ width: 800, height: 900 });
  const [pageRatio, setPageRatio] = useState<number | null>(null);
  const [zoom, setZoom] = useState(() => readStoredZoom(bookId));
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;
  const shellRef = useRef<HTMLDivElement>(null);
  // A zoom change keeps one point of the page under one point of the screen (the pointer, or the centre for buttons).
  const zoomAnchorRef = useRef<ZoomAnchor | null>(null);
  // The pinch listeners are registered once; they reach the current render's helpers through this ref.
  const zoomHelpersRef = useRef<{ anchorAt: (x: number, y: number) => ZoomAnchor | null; applyZoom: (next: number, anchor: ZoomAnchor | null) => void }>(
    { anchorAt: () => null, applyZoom: () => {} });
  const pinchRef = useRef<{ fx: number; fy: number; clientX: number; clientY: number; scale: number; timer: number } | null>(null);
  const [actualCount, setActualCount] = useState(pageCount);
  const [draftPage, setDraftPage] = useState(String(page));
  const [outlineOpen, setOutlineOpen] = useState(false);
  const [renderKey, setRenderKey] = useState(0);
  const [renderEpoch, setRenderEpoch] = useState(0);
  const [loadError, setLoadError] = useState<{ key: string; message: string } | null>(null);
  const [selection, setSelection] = useState<SelectedText | null>(null);
  const [noteEditorOpen, setNoteEditorOpen] = useState(false);
  const [activeAnnotationId, setActiveAnnotationId] = useState<string | number | null>(null);
  const [editPosition, setEditPosition] = useState({ top: 0, left: 0 });
  const [noteDraft, setNoteDraft] = useState("");
  const [colorDraft, setColorDraft] = useState<AnnotationColor>("yellow");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState("");
  const [flashingId, setFlashingId] = useState<string | number | null>(null);
  const [citationHighlights, setCitationHighlights] = useState<AnnotationRect[]>([]);
  const onTextRendered = useCallback(() => setRenderEpoch((value) => value + 1), []);
  const onDocumentLoadSuccess = useCallback(({ numPages }: { numPages: number }) => setActualCount(numPages), []);

  const activeAnnotation = annotations.find((item) => item.id === activeAnnotationId) ?? null;
  const pageAnnotations = annotations.filter((item) => item.page === page && item.rects.length > 0);
  const pageFlash = flashingId !== null && annotations.some((item) => item.id === flashingId && item.page === page && !item.rects.length);

  useEffect(() => setDraftPage(String(page)), [page]);
  useEffect(() => {
    const pending = pendingEdgeRef.current;
    const stage = containerRef.current;
    if (!pending || !stage) return;
    if (pending.edge === "top") {
      stage.scrollTop = 0;
      pendingEdgeRef.current = null;
    } else if (renderEpoch > pending.epoch) {
      // Wait for the new page's text layer, so the scroll height is final before going to the bottom.
      stage.scrollTop = stage.scrollHeight;
      pendingEdgeRef.current = null;
    }
  }, [page, renderEpoch]);
  useEffect(() => setActualCount(pageCount), [pageCount]);
  useEffect(() => {
    setSelection(null);
    setActiveAnnotationId(null);
    setNoteEditorOpen(false);
    setActionError("");
    setCitationHighlights([]);
  }, [page, bookId]);

  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new ResizeObserver(([entry]) => setStageSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    const anchor = zoomAnchorRef.current;
    const stage = containerRef.current;
    const rect = shellRef.current?.getBoundingClientRect();
    if (!anchor || !stage || !rect) return;
    zoomAnchorRef.current = null;
    stage.scrollLeft += rect.left + anchor.fx * rect.width - anchor.clientX;
    stage.scrollTop += rect.top + anchor.fy * rect.height - anchor.clientY;
  }, [zoom, stageSize, pageRatio]);

  // Pinch: Chromium sends ctrl+wheel, WebKit (the Mac app) sends gesture events. While the fingers move, the page is
  // scaled with a transform; when they stop, the page re-renders at the new zoom and the anchor point stays put.
  useEffect(() => {
    const stage = containerRef.current;
    if (!stage) return;
    const { anchorAt, applyZoom } = { anchorAt: (x: number, y: number) => zoomHelpersRef.current.anchorAt(x, y),
      applyZoom: (next: number, anchor: ZoomAnchor | null) => zoomHelpersRef.current.applyZoom(next, anchor) };
    const preview = (scale: number): void => {
      const pinch = pinchRef.current;
      const shell = shellRef.current;
      if (!pinch || !shell) return;
      pinch.scale = clampZoom(zoomRef.current * scale) / zoomRef.current;
      shell.style.transformOrigin = `${pinch.fx * 100}% ${pinch.fy * 100}%`;
      shell.style.transform = `scale(${pinch.scale})`;
    };
    const begin = (clientX: number, clientY: number): boolean => {
      if (pinchRef.current) return true;
      const anchor = anchorAt(clientX, clientY);
      if (!anchor) return false;
      pinchRef.current = { ...anchor, scale: 1, timer: 0 };
      return true;
    };
    const finish = (): void => {
      const pinch = pinchRef.current;
      pinchRef.current = null;
      if (!pinch) return;
      window.clearTimeout(pinch.timer);
      if (shellRef.current) shellRef.current.style.transform = "";
      applyZoom(zoomRef.current * pinch.scale, pinch);
    };
    const onWheel = (event: WheelEvent): void => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      if (!begin(event.clientX, event.clientY)) return;
      const pinch = pinchRef.current!;
      preview(pinch.scale * Math.exp(-event.deltaY * 0.01));
      window.clearTimeout(pinch.timer);
      pinch.timer = window.setTimeout(finish, 160);
    };
    type GestureLike = Event & { scale?: number; clientX?: number; clientY?: number };
    const onGestureStart = (event: GestureLike): void => {
      event.preventDefault();
      const rect = stage.getBoundingClientRect();
      begin(event.clientX ?? rect.left + rect.width / 2, event.clientY ?? rect.top + rect.height / 2);
    };
    const onGestureChange = (event: GestureLike): void => {
      event.preventDefault();
      if (typeof event.scale === "number") preview(event.scale);
    };
    const onGestureEnd = (event: GestureLike): void => {
      event.preventDefault();
      if (typeof event.scale === "number") preview(event.scale);
      finish();
    };
    stage.addEventListener("wheel", onWheel, { passive: false });
    stage.addEventListener("gesturestart", onGestureStart);
    stage.addEventListener("gesturechange", onGestureChange);
    stage.addEventListener("gestureend", onGestureEnd);
    return () => {
      stage.removeEventListener("wheel", onWheel);
      stage.removeEventListener("gesturestart", onGestureStart);
      stage.removeEventListener("gesturechange", onGestureChange);
      stage.removeEventListener("gestureend", onGestureEnd);
      if (pinchRef.current) window.clearTimeout(pinchRef.current.timer);
      pinchRef.current = null;
      if (shellRef.current) shellRef.current.style.transform = "";
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent): void => {
      const target = event.target as HTMLElement | null;
      if (event.defaultPrevented || !target || !(readerRef.current?.contains(target) || barSlot?.contains(target))) return;
      const typing = target?.closest("input, textarea, select, [contenteditable='true']");
      if (event.key === "Escape") {
        if (activeAnnotationId !== null) requestAnimationFrame(() => {
          if (annotationTriggerRef.current?.isConnected) annotationTriggerRef.current.focus();
          else containerRef.current?.focus();
        });
        else if (outlineOpen) outlineTriggerRef.current?.focus();
        else if (selection) containerRef.current?.focus();
        setSelection(null);
        const anythingOpen = activeAnnotationId !== null || outlineOpen || selection !== null;
        setActiveAnnotationId(null);
        setOutlineOpen(false);
        if (readingMode && !anythingOpen) {
          onReadingModeChange(false);
          requestAnimationFrame(() => readingToggleRef.current?.focus());
        }
      }
      if (typing || target?.closest("button, a, [role='button'], [role='tab'], [role='separator']")
          || event.altKey || event.ctrlKey || event.metaKey
          || !target || !containerRef.current?.contains(target)) return;
      if (event.key === "ArrowLeft" && page > 1) { event.preventDefault(); onPageChange(page - 1); }
      if (event.key === "ArrowRight" && page < actualCount) { event.preventDefault(); onPageChange(page + 1); }
      const stage = containerRef.current;
      const atBottom = !stage || stage.scrollTop + stage.clientHeight >= stage.scrollHeight - 1;
      const atTop = !stage || stage.scrollTop <= 0;
      if (event.key === "PageDown" && atBottom && page < actualCount) { event.preventDefault(); pendingEdgeRef.current = { edge: "top", epoch: renderEpoch }; onPageChange(page + 1); }
      if (event.key === "PageUp" && atTop && page > 1) { event.preventDefault(); pendingEdgeRef.current = { edge: "bottom", epoch: renderEpoch }; onPageChange(page - 1); }
      if (event.key === "Home" && page > 1) { event.preventDefault(); onPageChange(1); }
      if (event.key === "End" && page < actualCount) { event.preventDefault(); onPageChange(actualCount); }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [page, actualCount, onPageChange, activeAnnotationId, outlineOpen, selection, readingMode, onReadingModeChange, renderEpoch]);

  useEffect(() => {
    if (!annotationFocus || annotationFocus.page !== page) return;
    const focusKey = bookId + ":" + annotationFocus.nonce;
    if (handledFocusRef.current === focusKey) return;
    const focusedAnnotation = annotations.find((item) => item.id === annotationFocus.id);
    const marker = Array.from(containerRef.current?.querySelectorAll<HTMLElement>("[data-annotation-id]") ?? [])
      .find((element) => element.dataset.annotationId === String(annotationFocus.id));
    const target = marker ?? (focusedAnnotation?.rects.length === 0
      ? containerRef.current?.querySelector<HTMLElement>(".react-pdf__Page") : null);
    if (!target) return;
    handledFocusRef.current = focusKey;
    target.scrollIntoView({ block: "center", inline: "nearest" });
    setFlashingId(annotationFocus.id);
    const timer = window.setTimeout(() => setFlashingId(null), 2400);
    return () => window.clearTimeout(timer);
  }, [annotationFocus, page, renderEpoch, annotations]);

  useEffect(() => {
    if (!citationFocus || (citationFocus.citation.page_start || citationFocus.citation.page) !== page) return;
    const focusKey = bookId + ":" + citationFocus.nonce;
    if (handledCitationRef.current === focusKey) return;
    const textLayer = containerRef.current?.querySelector<HTMLElement>(".react-pdf__Page__textContent");
    const pageElement = containerRef.current?.querySelector<HTMLElement>(".react-pdf__Page");
    if (!textLayer || !pageElement || !textLayer.querySelector("span")) return;
    handledCitationRef.current = focusKey;
    const rects = citationRects(textLayer, pageElement, citationFocus.citation.cited_text);
    setCitationHighlights(rects);
    if (rects.length) textLayer.scrollIntoView({ block: "center", inline: "nearest" });
    else {
      const key = "book-study:citation-highlight-fallback-count";
      const count = Number(localStorage.getItem(key) || 0);
      localStorage.setItem(key, String((Number.isFinite(count) ? count : 0) + 1));
    }
  }, [bookId, citationFocus, page, renderEpoch]);

  const commitPage = (): void => {
    const next = Number(draftPage);
    if (Number.isInteger(next) && next >= 1 && next <= actualCount) onPageChange(next);
    else setDraftPage(String(page));
  };

  const captureSelection = (): void => {
    const selected = window.getSelection();
    if (!selected || selected.isCollapsed || !selected.rangeCount) return;
    const textLayer = containerRef.current?.querySelector<HTMLElement>(".react-pdf__Page__textContent");
    const pageElement = containerRef.current?.querySelector<HTMLElement>(".react-pdf__Page");
    if (!textLayer || !pageElement || !selected.anchorNode || !selected.focusNode
      || !textLayer.contains(selected.anchorNode) || !textLayer.contains(selected.focusNode)) return;
    const text = selected.toString().trim();
    if (!text) return;
    const range = selected.getRangeAt(0);
    const rects = normalizedRects(range, pageElement.getBoundingClientRect());
    if (!rects.length) return;
    setSelection({ text: text.slice(0, 3000), rects, ...popoverPosition(range.getBoundingClientRect()) });
    setActiveAnnotationId(null);
    setNoteEditorOpen(false);
    setActionError("");
  };

  const clearSelection = (restoreFocus = false): void => {
    setSelection(null);
    setNoteEditorOpen(false);
    window.getSelection()?.removeAllRanges();
    if (restoreFocus) requestAnimationFrame(() => containerRef.current?.focus());
  };

  const saveHighlight = async (color: AnnotationColor): Promise<void> => {
    if (!selection || saving) return;
    setSaving(true);
    setActionError("");
    try {
      await onCreateAnnotation({
        page, kind: "highlight", color, quote: selection.text, rects: selection.rects,
        note_body: "", source: "reader", message_id: null,
      });
      clearSelection(true);
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : t("Không lưu được đánh dấu."));
    } finally {
      setSaving(false);
    }
  };

  const saveNote = async (): Promise<void> => {
    if (saving || !noteDraft.trim()) return;
    setSaving(true);
    setActionError("");
    try {
      if (activeAnnotation) {
        await onUpdateAnnotation(activeAnnotation.id, { color: colorDraft, note_body: noteDraft.trim() });
        closeAnnotation();
      } else if (selection) {
        await onCreateAnnotation({
          page, kind: "note", color: colorDraft, quote: selection.text, rects: selection.rects,
          note_body: noteDraft.trim(), source: "reader", message_id: null,
        });
        clearSelection(true);
      }
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : t("Không lưu được ghi chú."));
    } finally {
      setSaving(false);
    }
  };

  const changeColor = async (color: AnnotationColor): Promise<void> => {
    if (!activeAnnotation || saving) return;
    setSaving(true);
    setActionError("");
    try {
      await onUpdateAnnotation(activeAnnotation.id, { color });
      setColorDraft(color);
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : t("Không đổi được màu."));
    } finally {
      setSaving(false);
    }
  };

  const removeAnnotation = async (): Promise<void> => {
    if (!activeAnnotation || saving) return;
    setSaving(true);
    setActionError("");
    try {
      await onDeleteAnnotation(activeAnnotation.id);
      closeAnnotation();
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : t("Không xóa được ghi chú."));
    } finally {
      setSaving(false);
    }
  };

  const openAnnotation = (annotation: Annotation, target: HTMLElement): void => {
    annotationTriggerRef.current = target;
    setSelection(null);
    window.getSelection()?.removeAllRanges();
    setActiveAnnotationId(annotation.id);
    setNoteEditorOpen(annotation.kind === "note");
    setColorDraft(annotation.color);
    setNoteDraft(annotation.note_body ?? "");
    setEditPosition(popoverPosition(target.getBoundingClientRect()));
    setActionError("");
  };
  const closeAnnotation = (): void => {
    setActiveAnnotationId(null);
    requestAnimationFrame(() => {
      if (annotationTriggerRef.current?.isConnected) annotationTriggerRef.current.focus();
      else containerRef.current?.focus();
    });
  };
  useEffect(() => {
    if (activeAnnotationId !== null) {
      document.querySelector<HTMLElement>(".annotation-popover[aria-label] button")?.focus();
    }
  }, [activeAnnotationId]);

  // Fraction of the page under a screen point, clamped to the page, used as the anchor for a zoom change.
  const anchorAt = (clientX: number, clientY: number): ZoomAnchor | null => {
    const rect = shellRef.current?.getBoundingClientRect();
    if (!rect || !rect.width || !rect.height) return null;
    const clamp = (value: number) => Math.min(1, Math.max(0, value));
    return { fx: clamp((clientX - rect.left) / rect.width), fy: clamp((clientY - rect.top) / rect.height), clientX, clientY };
  };
  const applyZoom = (next: number, anchor: ZoomAnchor | null): void => {
    const target = clampZoom(next);
    if (target === zoomRef.current) return;
    zoomAnchorRef.current = anchor;
    changeZoom(target);
  };
  const zoomAroundCentre = (next: number): void => {
    const stage = containerRef.current?.getBoundingClientRect();
    applyZoom(next, stage ? anchorAt(stage.left + stage.width / 2, stage.top + stage.height / 2) : null);
  };
  zoomHelpersRef.current = { anchorAt, applyZoom };

  const goTo = (next: number): void => {
    onPageChange(next);
    setOutlineOpen(false);
  };

  // The page has a 1 px border on each side; at 100 percent the bordered page fits inside the stage's content box.
  const fitWidth = Math.max(120, pageRatio ? Math.min(stageSize.width - 2, (stageSize.height - 2) * pageRatio) : stageSize.width - 2);
  const width = Math.max(60, Math.round(fitWidth * zoom));
  const shellSize = pageRatio ? { width: width + 2, height: width / pageRatio + 2 } : undefined;
  const label = pageLabels?.[String(page)];
  const labelUncertain = labelUncertainPages?.includes(page) ?? false;
  const readerChapter = chapters.find((chapter) => page >= chapter.page_start && page <= chapter.page_end);
  const endingChapter = chapters.find((chapter) => chapter.page_end === page) ?? null;
  const readerKey = bookId + ":" + page + ":" + renderKey;
  const visibleLoadError = loadError?.key === readerKey ? loadError.message : "";
  const showLoadError = useCallback((reason: unknown): void => setLoadError({
    key: readerKey, message: reason instanceof Error ? reason.message : String(reason),
  }), [readerKey]);
  const iconProps = { width: 16, height: 16, viewBox: "0 0 16 16", fill: "none", stroke: "currentColor", strokeWidth: 1.8,
    strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const;
  const printedLabel = label && (label !== String(page) || labelUncertain)
    ? t("Trang in ") + label + (labelUncertain ? t(" (chưa chắc)") : "") + " · PDF " + page
    : undefined;
  const bar = (
    <>
      <div className="reader-group reader-group-chapter">
        <button ref={outlineTriggerRef} className="button-subtle" aria-label={t("Mở danh sách chương")} aria-expanded={outlineOpen} onClick={() => setOutlineOpen((open) => !open)}><svg {...iconProps} className="reader-outline-icon"><path d="M3 4h10M3 8h10M3 12h10" /></svg><span className="reader-outline-text">{t('Mục lục')}</span></button>
        <span className="reader-divider" aria-hidden="true" />
        <span className="reader-chapter font-medium text-ink" title={readerChapter?.title}>{readerChapter?.title ?? t('PDF gốc')}</span>
      </div>
      <div className="reader-group reader-group-pages">
        <button className="button-subtle" aria-label={t("Trang trước")} disabled={page <= 1} onClick={() => goTo(page - 1)}><svg {...iconProps}><path d="M10 3 5 8l5 5" /></svg></button>
        <label className="sr-only" htmlFor="reader-page-input">{t("Trang PDF")}</label>
        <input id="reader-page-input" className="reader-page-input" type="number" min={1} max={actualCount} title={printedLabel}
          value={draftPage} onChange={(event) => setDraftPage(event.target.value)}
          onBlur={commitPage} onKeyDown={(event) => { if (event.key === "Enter") commitPage(); }} />
        <span className="text-sm text-muted">/ {actualCount}</span>
        {printedLabel ? <span className="sr-only">{printedLabel}</span> : null}
        <button className="button-subtle" aria-label={t("Trang sau")} disabled={page >= actualCount} onClick={() => goTo(page + 1)}><svg {...iconProps}><path d="m6 3 5 5-5 5" /></svg></button>
      </div>
      <div className="reader-group reader-group-zoom">
        <span className="reader-zoom-controls">
          <button className="button-subtle" aria-label={t("Thu nhỏ")} disabled={zoom <= MIN_ZOOM} onClick={() => zoomAroundCentre(zoom - 0.1)}><svg {...iconProps}><path d="M3 8h10" /></svg></button>
          <span className="reader-zoom-value w-12 text-center text-sm text-muted">{Math.round(zoom * 100)}%</span>
          <button className="button-subtle" aria-label={t("Phóng to")} disabled={zoom >= MAX_ZOOM} onClick={() => zoomAroundCentre(zoom + 0.1)}><svg {...iconProps}><path d="M3 8h10M8 3v10" /></svg></button>
        </span>
        <button ref={readingToggleRef} className="button-subtle" aria-label={t("Chế độ đọc")} aria-pressed={readingMode} onClick={() => onReadingModeChange(!readingMode)}><span className="reader-toggle-text">{t("Chế độ đọc")}</span><span className="reader-toggle-short" aria-hidden="true">{t("Đọc")}</span></button>
      </div>
        <div className="reader-ribbon">
          <div className="reader-ribbon-track" aria-hidden="true">
            <span className="reader-ribbon-fill" style={{ width: `${(page / Math.max(1, actualCount)) * 100}%` }} />
          </div>
          {chapters.map((chapter) => (
            <button key={chapter.idx} type="button" className="reader-ribbon-tick" title={chapter.title}
              aria-label={t("Đến ") + chapter.title}
              style={{ left: `${((chapter.page_start - 1) / Math.max(1, actualCount)) * 100}%` }}
              onClick={() => onPageChange(chapter.page_start)} />
          ))}
        </div>
    </>
  );
  return (
    <section className="reader-pane" ref={readerRef} aria-label={t("PDF gốc")}>
      {barSlot ? createPortal(bar, barSlot) : null}
      <div className="reader-stage" ref={containerRef} role="region" tabIndex={0}
        aria-label={t("PDF gốc") + " " + page + "/" + actualCount} onMouseUp={captureSelection} onKeyUp={captureSelection}>
        <p className="sr-only" role="status">{t("Trang PDF") + " " + page + "/" + actualCount}</p>
        {outlineOpen ? (
          <aside className="outline-drawer" aria-label={t("Danh sách chương")}>
            <div className="flex items-center justify-between"><strong>{t('Chương')}</strong><button className="button-subtle" onClick={() => { setOutlineOpen(false); outlineTriggerRef.current?.focus(); }}>{t('Đóng')}</button></div>
            {chapters.length ? chapters.map((chapter) => (
              <button key={chapter.idx} className="outline-row" onClick={() => { goTo(chapter.page_start); requestAnimationFrame(() => outlineTriggerRef.current?.focus()); }}>
                <span>{chapter.title}</span><span className="text-muted">PDF {chapter.page_start}</span>
              </button>
            )) : <p className="py-4 text-sm text-muted">{t('Danh sách chương sẽ xuất hiện sau khi đọc cấu trúc sách.')}</p>}
          </aside>
        ) : null}
        {visibleLoadError ? (
          <div className="reader-error" role="alert">
            <p>{t("Không mở được trang PDF: ")}{localizeServerText(visibleLoadError, t("Không tải được PDF."))}</p>
            <button className="button-secondary mt-3" onClick={() => setRenderKey((key) => key + 1)}>{t('Thử lại')}</button>
          </div>
        ) : (
          <Document key={bookId + ":" + renderKey} file={"/api/books/" + encodeURIComponent(bookId) + "/pdf"}
            className="reader-document" loading={<p className="reader-loading" role="status">{t('Đang mở PDF…')}</p>}
            suspense={false} onSourceError={showLoadError}
            onLoadSuccess={onDocumentLoadSuccess} onLoadError={showLoadError}
            error={<p className="reader-loading">{t('Không tải được PDF.')}</p>}>
            <LazyErrorBoundary key={readerKey} message={t("Không mở được trang PDF.")}>
              <div ref={shellRef} className={"reader-page-shell" + (pageFlash ? " reader-page-flash" : "")} style={shellSize}>
                <Page key={page} pageNumber={page} width={width}
                  onLoadSuccess={({ originalWidth, originalHeight }) => {
                    if (originalWidth > 0 && originalHeight > 0) setPageRatio(originalWidth / originalHeight);
                  }}
                  loading={<p className="reader-loading">{t("Đang hiện trang ")}{page}…</p>}
                  renderTextLayer renderAnnotationLayer onRenderTextLayerSuccess={onTextRendered}
                  onLoadError={showLoadError} onRenderError={showLoadError}
                  onGetTextError={showLoadError} onRenderTextLayerError={showLoadError} />
                <div className="citation-highlight-layer" aria-hidden="true">
                  {citationHighlights.map((rect, index) => <span key={index} className="citation-highlight" data-citation-highlight="true"
                    style={{ left: rect.x * 100 + "%", top: rect.y * 100 + "%", width: rect.width * 100 + "%", height: rect.height * 100 + "%" }} />)}
                </div>
                <div className="annotation-layer" role="group" aria-label={t("Đánh dấu và ghi chú trên trang")}>
                  {pageAnnotations.flatMap((annotation) => annotation.rects.map((rect, index) => (
                    <Fragment key={String(annotation.id) + ":" + index}>
                      <span aria-hidden="true" className={"annotation-mark annotation-" + annotation.color + (flashingId === annotation.id ? " annotation-flash" : "")}
                        style={{ left: rect.x * 100 + "%", top: rect.y * 100 + "%", width: rect.width * 100 + "%", height: rect.height * 100 + "%" }} />
                      <button type="button" className="annotation-region" data-annotation-id={String(annotation.id)}
                        aria-label={(annotation.kind === "note" ? t("Mở ghi chú: ") : t("Mở đánh dấu: ")) + annotation.quote.slice(0, 90)}
                        title={annotation.kind === "note" ? annotation.note_body ?? annotation.quote : annotation.quote}
                        style={{ left: rect.x * 100 + "%", top: rect.y * 100 + "%", width: `max(24px, ${rect.width * 100}%)`, height: `max(24px, ${rect.height * 100}%)` }}
                        onClick={(event) => openAnnotation(annotation, event.currentTarget)} />
                    </Fragment>
                  )))}
                  {pageAnnotations.filter((annotation) => annotation.kind === "note").map((annotation) => {
                    const anchor = annotation.rects[0];
                    return <button key={"marker:" + annotation.id} className={"annotation-note-marker annotation-" + annotation.color}
                      style={{ left: Math.min(98, (anchor.x + anchor.width) * 100) + "%", top: anchor.y * 100 + "%" }}
                      aria-label={t("Mở ghi chú: ") + annotation.quote.slice(0, 90)}
                      onClick={(event) => openAnnotation(annotation, event.currentTarget)}>{t('Ghi chú')}</button>;
                  })}
                </div>
              </div>
            </LazyErrorBoundary>
          </Document>
        )}
        {endingChapter ? (
          <div className="chapter-end" role="status">
            <span>{t("Hết ") + endingChapter.title + "."}</span>
            <button className="button-secondary" onClick={onReviewChapter}>{t("Ôn chương này")}</button>
          </div>
        ) : null}
      </div>
      {selection ? (
        <div className="selection-popover annotation-popover" style={{ top: selection.top, left: selection.left }} role="toolbar" aria-label={t("Hành động với đoạn đã chọn")}>
          <div className="annotation-popover-actions">
            <button onClick={() => { onExplain(selection.text); clearSelection(); }}>{t('Giải thích')}</button>
            <button onClick={() => { onAsk(selection.text); clearSelection(); }}>{t('Hỏi về đoạn này')}</button>
            <button disabled={!pageIncluded} title={!pageIncluded ? t("Trang này không nằm trong tập AI được đọc.") : undefined}
              onClick={() => { const opened = onDeconstruct(selection.text, page); clearSelection(!opened); }}>{t("Mổ xẻ")}</button>
            <button aria-label={t("Đóng")} onClick={() => clearSelection(true)}>{t('×')}</button>
          </div>
          <div className="annotation-popover-actions">
            <span className="annotation-action-label">{t('Đánh dấu')}</span>
            {colors.map((color) => <button key={color.id} className={"annotation-color-button annotation-" + color.id}
              aria-label={t("Đánh dấu ") + t(color.label)} disabled={saving} onClick={() => void saveHighlight(color.id)}>{t(color.label)}</button>)}
            <button onClick={() => { setNoteEditorOpen(true); setNoteDraft(""); setColorDraft("yellow"); }}>{t('Ghi chú')}</button>
          </div>
          {noteEditorOpen ? (
            <div className="annotation-editor">
              <label>{t('Ghi chú cho đoạn đã chọn')}<textarea value={noteDraft} onChange={(event) => setNoteDraft(event.target.value)} autoFocus rows={3} /></label>
              <div className="annotation-popover-actions">
                {colors.map((color) => <button key={color.id} className={"annotation-color-button annotation-" + color.id + (colorDraft === color.id ? " active" : "")}
                  aria-label={t("Màu ghi chú ") + t(color.label)} onClick={() => setColorDraft(color.id)}>{t(color.label)}</button>)}
              </div>
              <button className="button-primary" disabled={saving || !noteDraft.trim()} onClick={() => void saveNote()}>{t('Lưu ghi chú')}</button>
            </div>
          ) : null}
          {actionError ? <p className="annotation-action-error" role="alert">{actionError}</p> : null}
        </div>
      ) : null}
      {activeAnnotation ? (
        <div className="selection-popover annotation-popover" style={editPosition} role="group" aria-label={t("Sửa đánh dấu hoặc ghi chú")}>
          <div className="annotation-popover-actions"><strong>{activeAnnotation.kind === "note" ? t("Ghi chú") : t("Đánh dấu")}</strong><button aria-label={t("Đóng")} onClick={closeAnnotation}>{t('×')}</button></div>
          <p className="annotation-quote">“{activeAnnotation.quote.slice(0, 220)}{activeAnnotation.quote.length > 220 ? "…" : ""}”</p>
          <div className="annotation-popover-actions">
            {colors.map((color) => <button key={color.id} className={"annotation-color-button annotation-" + color.id + (activeAnnotation.color === color.id ? " active" : "")}
              aria-label={t("Đổi sang màu ") + t(color.label)} aria-pressed={activeAnnotation.color === color.id} disabled={saving} onClick={() => void changeColor(color.id)}>{t(color.label)}</button>)}
          </div>
          {activeAnnotation.kind === "note" ? (
            <div className="annotation-editor">
              <label>{t('Nội dung ghi chú')}<textarea value={noteDraft} onChange={(event) => setNoteDraft(event.target.value)} rows={3} /></label>
              <button className="button-primary" disabled={saving || !noteDraft.trim()} onClick={() => void saveNote()}>{t('Lưu thay đổi')}</button>
            </div>
          ) : null}
          <button className="annotation-delete" disabled={saving} onClick={() => void removeAnnotation()}>{t("Xóa")}{" "}{activeAnnotation.kind === "note" ? t("ghi chú") : t("đánh dấu")}</button>
          {actionError ? <p className="annotation-action-error" role="alert">{actionError}</p> : null}
        </div>
      ) : null}
    </section>
  );
}
