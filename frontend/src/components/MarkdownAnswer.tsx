import { t } from "../locale";
import { createContext, useContext, useMemo } from "react";
import type { ReactNode } from "react";
import ReactMarkdown, { defaultUrlTransform } from "react-markdown";
import type { Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkParse from "remark-parse";
import type { Link, Root, RootContent, Text } from "mdast";
import { unified } from "unified";
import { visit } from "unist-util-visit";
import type { CitationDetail } from "../types";

interface MarkdownAnswerProps {
  text: string;
  citations: number[];
  citationDetails?: CitationDetail[];
  structuredCitations?: boolean;
  unverifiedCitations?: number[];
  labels?: Record<string, string>;
  onPageChange: (page: number) => void;
  onCitation: (citation: CitationDetail) => void;
  pending?: boolean;
}

const CITATION_URL = "book-citation:";

function citationLabel(page: number, labels?: Record<string, string>): string {
  const printed = labels?.[String(page)];
  return printed && printed !== String(page) ? "p. " + printed + " (PDF " + page + ")" : "PDF " + page;
}

function UnverifiedCitation({ page, label }: { page: number; label: string }) {
  return (
    <span className="unverified-citation" title={label}>
      <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true" focusable="false">
        <path d="M8 2 14.5 13.5h-13L8 2Z M8 6.5v3.2 M8 11.6v.1" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      PDF {page}<span className="sr-only"> · {label}</span>
    </span>
  );
}

function citationLink(page: number): Link {
  return { type: "link", url: CITATION_URL + page, children: [{ type: "text", value: `[p.${page}]` }] };
}

function remarkCitationLinks() {
  return (tree: Root): void => {
    // Markdown can parse [p.N](url) or [p.N] with a reference definition as a link.
    // Treat either form as a citation instead of trusting the model-supplied URL.
    visit(tree, "link", (node) => {
      if (node.children.length !== 1 || node.children[0].type !== "text") return;
      const match = /^p\.(\d+)$/.exec(node.children[0].value);
      if (match) node.url = CITATION_URL + Number(match[1]);
    });
    visit(tree, "linkReference", (node, index, parent) => {
      if (index === undefined || !parent || node.children.length !== 1 || node.children[0].type !== "text") return;
      const match = /^p\.(\d+)$/.exec(node.children[0].value);
      if (match) (parent.children as RootContent[]).splice(index, 1, citationLink(Number(match[1])));
    });
    visit(tree, "text", (node, index, parent) => {
      if (index === undefined || !parent || parent.type === "link" || parent.type === "linkReference") return;
      const citation = /\[p\.(\d+)\]/g;
      const replacements: (Text | Link)[] = [];
      let offset = 0;
      for (const match of node.value.matchAll(citation)) {
        const start = match.index;
        if (start > offset) replacements.push({ type: "text", value: node.value.slice(offset, start) });
        replacements.push(citationLink(Number(match[1])));
        offset = start + match[0].length;
      }
      if (!replacements.length) return;
      if (offset < node.value.length) replacements.push({ type: "text", value: node.value.slice(offset) });
      (parent.children as RootContent[]).splice(index, 1, ...replacements);
      return index + replacements.length;
    });
  };
}

function safeUrl(url: string): string {
  return url.startsWith(CITATION_URL) ? url : defaultUrlTransform(url);
}

function inlineCitationPages(text: string): Set<number> {
  // Only citations actually rendered as links suppress the fallback chips.
  // A page tag inside code, an image alt, or ignored HTML is not a link.
  const processor = unified().use(remarkParse).use(remarkGfm).use(remarkCitationLinks);
  const tree = processor.runSync(processor.parse(text)) as Root;
  const pages = new Set<number>();
  visit(tree, "link", (node) => {
    if (node.url.startsWith(CITATION_URL)) pages.add(Number(node.url.slice(CITATION_URL.length)));
  });
  return pages;
}

interface CitationRenderContext {
  verified: Set<number>;
  labels?: Record<string, string>;
  pending: boolean;
  onPageChange: (page: number) => void;
}

// The renderers below are module-level so ReactMarkdown sees the same component types on every render.
// Inline renderers would be new types each time, and React would remount every citation chip whenever
// a parent re-rendered, dropping a click whose press and release straddle that re-render.
const CitationContext = createContext<CitationRenderContext>({ verified: new Set(), pending: false, onPageChange: () => {} });

function MarkdownLink({ href, children }: { href?: string; children?: ReactNode }) {
  const { verified, labels, pending, onPageChange } = useContext(CitationContext);
  if (href?.startsWith(CITATION_URL)) {
    const page = Number(href.slice(CITATION_URL.length));
    if (!Number.isSafeInteger(page) || page < 1) return <span>{children}</span>;
    if (pending) return <span className="citation-pending">[p.{page}]</span>;
    return verified.has(page)
      ? <button type="button" className="citation-chip" onClick={() => onPageChange(page)}
          title={t("Mở trang PDF ") + page}>{citationLabel(page, labels)}</button>
      : <UnverifiedCitation page={page} label={t("Chưa xác minh")} />;
  }
  if (!href || !/^https?:\/\//i.test(href)) return <span>{children}</span>;
  return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
}

function MarkdownImage({ alt }: { alt?: string }) {
  return <span>{alt ?? ""}</span>;
}

const MARKDOWN_COMPONENTS: Components = { a: MarkdownLink, img: MarkdownImage };
const DETAIL_PLUGINS = [remarkGfm];
const INLINE_PLUGINS = [remarkGfm, remarkCitationLinks];

export default function MarkdownAnswer({ text, citations, citationDetails, structuredCitations = false, unverifiedCitations = [], labels, onPageChange, onCitation, pending = false }: MarkdownAnswerProps) {
  const verified = useMemo(() => new Set(citations), [citations]);
  const citationContext = useMemo(() => ({ verified, labels, pending, onPageChange }), [verified, labels, pending, onPageChange]);
  const hasDetails = structuredCitations || Boolean(citationDetails?.length);
  const inline = useMemo(() => pending || hasDetails ? new Set<number>() : inlineCitationPages(text), [text, pending, hasDetails]);
  const missing = pending || hasDetails ? [] : [...verified].filter((page) => !inline.has(page));
  const unverifiedMissing = pending || hasDetails ? [] : [...new Set(unverifiedCitations)].filter((page) => !inline.has(page) && !verified.has(page));

  return (
    <div className="message-markdown">
      <CitationContext.Provider value={citationContext}>
        <ReactMarkdown remarkPlugins={hasDetails ? DETAIL_PLUGINS : INLINE_PLUGINS} skipHtml urlTransform={safeUrl}
          components={MARKDOWN_COMPONENTS}>
          {text}
        </ReactMarkdown>
      </CitationContext.Provider>
      {citationDetails?.length ? <span className="citation-list">{citationDetails.map((detail, index) => detail.verified
        ? <button key={index} type="button" className="citation-chip" onClick={() => onCitation(detail)}
            title={detail.cited_text || (t("Open PDF page ") + (detail.page_start || detail.page))}>
            {citationLabel(detail.page_start || detail.page, labels)}{detail.page_end > detail.page_start ? "–" + citationLabel(detail.page_end, labels) : ""}
          </button>
        : <UnverifiedCitation key={index} page={detail.page_start || detail.page} label={t("Unverified")} />
      )}</span> : null}
      {missing.length ? <span className="citation-list">{missing.map((page) => (
        <button key={page} type="button" className="citation-chip" onClick={() => onPageChange(page)}
          title={t("Mở trang PDF ") + page}>{citationLabel(page, labels)}</button>
      ))}</span> : null}
      {unverifiedMissing.map((page) => (
        <UnverifiedCitation key={page} page={page} label={t("Chưa xác minh")} />
      ))}
    </div>
  );
}
