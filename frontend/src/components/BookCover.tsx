import { useEffect, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import pdfWorkerUrl from "../pdf-worker.ts?worker&url";
import "react-pdf/dist/Page/AnnotationLayer.css";

pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

// Renders page 1 of the book as a decorative 72 × 96 px cover, only once the card is in view.
export default function BookCover({ bookId, title }: { bookId: string; title: string }) {
  const [inView, setInView] = useState(false);
  const [failed, setFailed] = useState(false);
  const hostRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || inView || failed) return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        setInView(true);
        observer.disconnect();
      }
    }, { rootMargin: "200px" });
    observer.observe(host);
    return () => observer.disconnect();
  }, [inView, failed]);

  const placeholder = (
    <div className="book-cover-placeholder" aria-hidden="true">{title.slice(0, 1)}</div>
  );

  return (
    <div className="book-cover" ref={hostRef} aria-hidden="true">
      {inView && !failed ? (
        <Document
          file={"/api/books/" + encodeURIComponent(bookId) + "/pdf"}
          suspense={false}
          onLoadError={() => setFailed(true)}
          loading={placeholder}
        >
          <Page pageNumber={1} width={120} renderTextLayer={false} renderAnnotationLayer={false}
            onRenderError={() => setFailed(true)} loading={placeholder} />
        </Document>
      ) : placeholder}
    </div>
  );
}
