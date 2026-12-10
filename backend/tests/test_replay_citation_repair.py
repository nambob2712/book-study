from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3

from scripts import replay_citation_repair
from scripts.replay_citation_repair import _observed_source


def test_replay_keeps_distinct_passages_from_one_page():
    first = "amber otter river stone morning forest meadow willow"
    second = "silver heron coastal reed evening harbor orchard pine"
    source, pages = _observed_source(
        {
            "branch": "retrieved",
            "citation_details": [
                {"pages": [2], "passage": first},
                {"pages": [2], "passage": second},
                {"pages": [2], "passage": first},
            ],
        }
    )
    assert source is not None
    assert [block["text"] for block in source.document["source"]["content"]] == [first, second]
    assert pages[2] == first + "\n\x00\n" + second


def test_replay_reads_complete_included_pages_from_database(tmp_path: Path, monkeypatch):
    database = tmp_path / "app.db"
    quote = "amber otter river stone morning forest meadow willow"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE books (id TEXT PRIMARY KEY, title TEXT)")
        connection.execute("CREATE TABLE pages (book_id TEXT, page INTEGER, markdown TEXT, included INTEGER)")
        connection.executemany(
            "INSERT INTO books VALUES (?, ?)", [("tp", "Think Python"), ("atbs", "Automate the Boring Stuff")]
        )
        for book_id in ("tp", "atbs"):
            connection.executemany(
                "INSERT INTO pages VALUES (?, ?, ?, ?)",
                [
                    (book_id, 1, "An unrelated opening passage.", 1),
                    (book_id, 2, quote, 1),
                    (book_id, 3, quote, 0),
                ],
            )
    input_dir = tmp_path / "eval-runs"
    input_dir.mkdir()
    saved = {
        "details": [
            {
                "case": 1,
                "branch": "retrieved",
                "answer_text": quote,
                "citation_details": [
                    {
                        "pages": [1],
                        "passage": "An unrelated opening passage.",
                        "verified": True,
                        "statement": quote,
                    }
                ],
            }
        ]
    }
    for name in replay_citation_repair.RUN_NAMES:
        (input_dir / f"v9-{name}.json").write_text(json.dumps(saved), encoding="utf-8")
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    monkeypatch.setattr(replay_citation_repair, "ROOT", tmp_path)
    output = tmp_path / "data" / "citation-repair" / "replay.json"
    report = replay_citation_repair.replay(input_dir, output, database)
    assert report["source_mode"] == "complete_pages"
    assert report["totals"] == {"original_citations": 3, "added": 3, "extended": 0, "unchanged_original": 3}
    assert all(change["new_pages"] == [2] for change in report["changes"])
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before
