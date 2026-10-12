"""Replay the lane's citation repair on the saved answers, using COMPLETE page text from the
isolated evaluation database (read-only) instead of the cited passages only."""
import json, sqlite3, sys
from pathlib import Path
LANE = Path(sys.argv[1]); MAIN = Path(sys.argv[2])
sys.path.insert(0, str(LANE / "backend")); sys.path.insert(0, str(LANE / "scripts"))
from app.citation_repair import repair_chat_citations
from app.citations import book_document
from replay_citation_repair import _attachments, RUN_NAMES

con = sqlite3.connect(f"file:{MAIN}/data/real-verification/app.db?mode=ro", uri=True)
con.row_factory = sqlite3.Row
books = {("atbs" if "Automate" in b["title"] else "tp"): b["id"] for b in con.execute("select id, title from books")}
pages_by_book = {key: {r["page"]: r["markdown"] or "" for r in con.execute(
    "select page, markdown from pages where book_id=? and included=1 order by page", (bid,))} for key, bid in books.items()}
totals = {"cases": 0, "original": 0, "added": 0, "extended": 0}
out = []
for name in RUN_NAMES:
    saved = json.loads((MAIN / "data/real-verification/eval-runs" / f"v9-{name}.json").read_text(encoding="utf-8"))
    full = pages_by_book["atbs" if name.startswith("atbs") else "tp"]
    for row in saved["details"]:
        details = row.get("citation_details", [])
        totals["cases"] += 1; totals["original"] += len(details)
        if not details: continue
        cited = {p for d in details for p in (d.get("pages") or []) if isinstance(p, int)}
        if row.get("branch") == "book":
            allowed = frozenset(full)
        else:
            allowed = frozenset(p for p in cited | {p + 1 for p in cited} if p in full)
        pages = {p: full[p] for p in sorted(allowed)}
        source = book_document([{"page": p, "markdown": t, "included": True} for p, t in pages.items()], cache=False)
        citations = [{"page": d["pages"][0] if d.get("pages") else None, "page_start": d["pages"][0] if d.get("pages") else None,
                      "page_end": d["pages"][-1] if d.get("pages") else None, "pages": d.get("pages", []),
                      "cited_text": d.get("passage"), "verified": d.get("verified") is True} for d in details]
        _, changes = repair_chat_citations(row["answer_text"], citations, _attachments(row["answer_text"], details), source, pages, allowed)
        for c in changes:
            totals[c["action"]] += 1
            out.append({"set": name, "case": row["case"], "branch": row.get("branch"), **c})
print(json.dumps(totals))
for c in out:
    print("-----", c["set"], "case", c["case"], c["branch"], c["action"], c["old_pages"], "->", c["new_pages"])
    print("  sentence:", c["sentence"][:260].replace("\n", " ⏎ "))
    print("  quote   :", c["quoted_text"][-300:].replace("\n", " ⏎ ") if c["action"] == "extended" else c["quoted_text"][:300].replace("\n", " ⏎ "))
