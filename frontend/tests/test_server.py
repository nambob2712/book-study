"""Isolated HTTP server for the browser test: real API, temporary SQLite, local fake model."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import pymupdf
from fastapi import Request
from fastapi.responses import JSONResponse, Response
import uvicorn


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def fixture_pdf(variant: str = "alpha") -> bytes:
    document = pymupdf.open()
    if variant == "alpha":
        bodies = [
            "Cover\nSmall study book",
            "Chapter One\n" + "Alpha is a practical method for studying books. " * 15,
            "Chapter Two\n" + "Beta extends the earlier Alpha method. " * 15,
            "Index\nAlpha, 2\nBeta, 3",
        ]
    elif variant == "deconstruct":
        bodies = [
            "Cover\nSmall study book",
            "Chapter One\n>>> print(1 + 2)\n" + "Alpha is a practical method for studying books. " * 15,
            "Chapter Two\n" + "Beta extends the earlier Alpha method. " * 15,
            "Index\nAlpha, 2\nBeta, 3",
        ]
    else:
        bodies = [
            "Cover\nSeparate study book",
            "Chapter One\n" + "Gamma is a distinct topic for the second book. " * 15,
            "Chapter Two\n" + "Delta extends Gamma. " * 15,
            "Index\nGamma, 2\nDelta, 3",
        ]
    for body in bodies:
        page = document.new_page()
        page.insert_textbox(pymupdf.Rect(50, 70, 560, 720), body, fontsize=10)
    document.set_toc([
        [1, "Cover", 1], [1, "Chapter One", 2],
        [1, "Chapter Two", 3], [1, "Index", 4],
    ])
    content = document.tobytes()
    document.close()
    return content


def book_questions_fixture_pdf() -> bytes:
    document = pymupdf.open()
    bodies = [
        "Cover\nSmall study book with printed exercises",
        "Chapter One\nAlpha is a practical method for studying books.\n"
        "Practice Questions\n1. What does Alpha help with?",
        "Chapter Two\nBeta extends the earlier Alpha method.",
        "Answers to the Practice Questions\nChapter 1\n"
        "1. Alpha helps readers study books carefully.",
    ]
    for body in bodies:
        page = document.new_page()
        page.insert_textbox(pymupdf.Rect(50, 70, 560, 720), body, fontsize=10)
    document.set_toc([
        [1, "Cover", 1], [1, "Chapter One", 2], [1, "Chapter Two", 3],
        [1, "Answers to the Practice Questions", 4],
    ])
    content = document.tobytes()
    document.close()
    return content


def large_fixture_pdf(pages: int = 300) -> bytes:
    document = pymupdf.open()
    for page_number in range(1, pages + 1):
        page = document.new_page()
        if page_number == 1:
            body = "Synthetic 300-page study book\nCover"
        elif page_number == pages:
            body = "Index\nChapter 1, 2\nChapter 10, 272"
        else:
            body = f"Chapter {(page_number - 2) // 30 + 1}\nPDF page {page_number}\n"
            body += ("This synthetic page explains a study method and its source. " * 12)
        page.insert_textbox(pymupdf.Rect(50, 70, 560, 720), body, fontsize=10)
    document.set_toc([[1, f"Chapter {index + 1}", 2 + index * 30] for index in range(pages // 30)])
    content = document.tobytes()
    document.close()
    return content


def embed(texts: list[str]) -> list[list[float]]:
    return [
        [1.0, 0.0, 0.1] if "alpha" in text.casefold() else [0.0, 1.0, 0.1]
        for text in texts
    ]


def main() -> None:
    port = int(os.environ.get("BOOK_STUDY_TEST_PORT", "8766"))
    with TemporaryDirectory(prefix="book-study-browser-test-") as temp:
        # Keep even an accidental default app startup inside the temporary test data.
        os.environ["DATA_DIR"] = str(Path(temp) / "import-data")
        from app import api as api_module
        from app import api_settings_quiz
        from app.api import create_app
        from app.config import ModelConfig, Settings
        from app.db import Database
        from app.practice import practice_again
        from app.model_catalog import MODELS
        from app.providers import FakeProvider, FakeReply, LLMProvider, ProviderError
        from app.quiz import _chapter_source

        test_clock: dict[str, datetime | None] = {"now": None}

        def practice_at_test_time(db, book_id, language):
            return practice_again(db, book_id, language, now=test_clock["now"])

        api_module.practice_again = practice_at_test_time
        api_settings_quiz.practice_again = practice_at_test_time

        settings = Settings(
            project_root=ROOT,
            data_dir=Path(temp) / "data",
            app_port=port,
            default_ingest_model="fake-a",
            default_chat_model="fake-a",
            max_spend_usd=Decimal("2.00"),
            env_values={},
        )
        database = Database(settings.data_dir)
        database.initialize()
        models = {model_id: ModelConfig(id=model_id, provider="fake", json_mode=True)
                  for model_id in ("fake-a", "fake-b")}
        models.update({model_id: replace(MODELS[model_id], provider="fake")
                       for model_id in ("claude-haiku-5-5", "claude-sonnet-5-5")})
        interrupted_once = False

        async def answer(**kwargs: object) -> str:
            nonlocal interrupted_once
            prompt = str(kwargs.get("messages", ""))
            if "slow stop question" in prompt.casefold():
                await asyncio.sleep(3)
                return "A delayed answer on [p.3]."
            # Keyed to the question text, not to a global call count, so the failure lands on the one
            # question that expects it whatever order the suite runs in; the retry then succeeds.
            if "synthetic interruption question" in prompt.casefold() and not interrupted_once:
                interrupted_once = True
                raise ProviderError("Synthetic stream interruption")
            return (
                "### Alpha\n\n**Alpha** is explained on [p.2]. Unsupported source [p.4].\n\n"
                "- Read the chapter\n- Check the source page\n\n"
                "```python\nprint('Alpha')\n# [p.3]\n```\n\n"
                "<script>window.bookStudyInjected = true</script>"
            )

        def quiz_grade(**kwargs: object) -> str:
            messages = kwargs["messages"]
            payload = json.loads(messages[-1]["content"])
            solid = "SOLID" in str(payload.get("learner_answer", ""))
            vietnamese = "Vietnamese" in messages[0]["content"]
            return json.dumps({
                "grade": "correct" if solid else "partly",
                "feedback": ("Đúng ý chính." if solid else "Câu trả lời mới nêu một phần ý chính.") if vietnamese
                            else ("This covers the point." if solid else "The answer addresses part of the idea."),
                "follow_up_question": None if solid else
                                      ("Vì sao điều đó xảy ra?" if vietnamese else "Why does this happen?"),
            }, ensure_ascii=False)

        def chapter_recall(**kwargs: object) -> str:
            messages = kwargs["messages"]
            payload = json.loads(messages[-1]["content"])
            status = "recalled" if "SOLID" in payload["learner_text"] else "missed"
            vietnamese = "Vietnamese" in messages[0]["content"]
            return json.dumps({
                "points": [{"index": index, "status": status}
                           for index, _ in enumerate(payload["key_points"])],
                "contradictions": [] if status == "recalled" else
                                  (["Cần xem lại ý chính."] if vietnamese else ["Review the key point."]),
            }, ensure_ascii=False)

        def deconstruct_answer(**kwargs: object) -> FakeReply:
            messages = kwargs["messages"]
            payload = json.loads(messages[-1]["content"])
            target = next(book for book in database.list_books() if book["title"].startswith("deconstruct-flow"))
            chapter = next(row for row in database.list_chapters(target["id"])
                           if "Chapter One" in row["title"])
            _, source, _ = _chapter_source(database, target["id"], chapter["idx"])
            quote = "Alpha is a practical method for studying books."
            offset = source.document["source"]["data"].find(quote)
            if offset < 0:
                raise ProviderError("Synthetic citation could not be found")
            vi = payload["language"] == "Vietnamese"
            labels = ([("result", "Ví dụ tạo ra gì?"), ("parts", "Lệnh print đóng góp gì?"),
                       ("basis", "Khái niệm nào làm ví dụ hoạt động?"), ("change", "Nếu bỏ print thì sao?")]
                      if vi else [("result", "What does the example produce?"), ("parts", "What does print contribute?"),
                                  ("basis", "Which earlier concept supports it?"), ("change", "What if print is removed?")])
            steps = [{"kind": kind, "question": question,
                      "model_answer": "Ví dụ thể hiện phương pháp Alpha trong sách." if vi else "The example illustrates the Alpha method in the book.",
                      "rubric": "Nêu đúng phương pháp Alpha từ nguồn." if vi else "Credit the source-backed Alpha method.",
                      "source_quote": quote} for kind, question in labels]
            return FakeReply(json.dumps({"steps": steps}, ensure_ascii=False), citations=({
                "type": "char_location", "document_index": 0,
                "start_char_index": offset, "end_char_index": offset + len(quote),
                "cited_text": quote,
            },))

        fake = FakeProvider({"chat_answer": answer, "chat_deep": answer,
                             "quiz_grade": quiz_grade, "chapter_free_recall": chapter_recall,
                             "deconstruct_generate": deconstruct_answer})
        provider = LLMProvider(database, models, settings.max_spend_usd, settings=settings, fake=fake)
        application = create_app(
            settings=settings, db=database, provider=provider, models=models, embedder=embed,
        )
        pdf = fixture_pdf()
        book_questions_pdf = book_questions_fixture_pdf()
        second_pdf = fixture_pdf("gamma")
        deconstruct_pdf = fixture_pdf("deconstruct")
        large_pdf = large_fixture_pdf()
        huge_pdf = large_fixture_pdf(1200)

        @application.get("/test-fixture.pdf")
        async def fixture() -> Response:
            return Response(pdf, media_type="application/pdf")

        @application.get("/test-book-questions.pdf")
        async def book_questions_fixture() -> Response:
            return Response(book_questions_pdf, media_type="application/pdf")

        @application.get("/test-fixture-b.pdf")
        async def second_fixture() -> Response:
            return Response(second_pdf, media_type="application/pdf")

        @application.get("/test-deconstruct-fixture.pdf")
        async def deconstruct_fixture() -> Response:
            return Response(deconstruct_pdf, media_type="application/pdf")

        @application.get("/test-fixture-300.pdf")
        async def large_fixture() -> Response:
            return Response(large_pdf, media_type="application/pdf")

        @application.get("/test-fixture-1200.pdf")
        async def huge_fixture() -> Response:
            return Response(huge_pdf, media_type="application/pdf")

        @application.get("/test-eval-book.pdf")
        async def eval_fixture() -> Response:
            return Response((ROOT / "data" / "eval-book.pdf").read_bytes(), media_type="application/pdf")

        @application.get("/test-fake-calls")
        async def fake_calls() -> JSONResponse:
            return JSONResponse({"chat_count": sum(
                1 for call in fake.calls if str(call["task"]).startswith("chat")
            ), "tasks": [str(call["task"]) for call in fake.calls]})

        @application.post("/test-clock")
        async def set_test_clock(request: Request) -> JSONResponse:
            payload = await request.json()
            days = payload.get("days_from_now")
            test_clock["now"] = (datetime.now(timezone.utc) + timedelta(days=days)
                                 if isinstance(days, int) and not isinstance(days, bool) else None)
            return JSONResponse({"now": test_clock["now"].isoformat() if test_clock["now"] else None})

        uvicorn.run(application, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
