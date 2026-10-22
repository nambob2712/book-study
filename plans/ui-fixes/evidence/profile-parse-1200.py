import cProfile, pstats, sys, io, time
sys.path.insert(0, "backend")
from pathlib import Path
import pymupdf
from app.pdf_ingest import parse_pdf

doc = pymupdf.open()
for n in range(1, 1201):
    page = doc.new_page()
    body = f"Chapter {(n - 2) // 30 + 1}\nPDF page {n}\n" + ("This synthetic page explains a study method and its source. " * 12)
    page.insert_textbox(pymupdf.Rect(50, 70, 560, 720), body, fontsize=10)
doc.set_toc([[1, f"Chapter {i + 1}", 2 + i * 30] for i in range(40)])
path = Path(sys.argv[1]); path.write_bytes(doc.tobytes()); doc.close()
t0 = time.time(); parse_pdf(path); print("plain parse_s", round(time.time() - t0, 2))
pr = cProfile.Profile(); pr.enable(); parse_pdf(path); pr.disable()
s = io.StringIO(); pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(14); print(s.getvalue()[:3000])
