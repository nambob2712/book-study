# Source assets

All screenshots are reused without altering the underlying application text. Cropping and slow zooming are presentation framing, not recorded mouse interactions.

| Asset | Source | Evidence type |
|---|---|---|
| `images/citation.png` | `../plans/book-study-mvp/screenshots/v7-en-workspace-citation-fake-provider.png` | UI demonstration with an injected synthetic citation, explicitly labelled in Japanese and in the original image |
| `images/quiz.png` | `../plans/book-study-mvp/screenshots/v8-en-quiz-real-sonnet-haiku.png` | Previously captured real Sonnet/Haiku verification output; not a new benchmark or observed learner result |
| `images/deconstruct.png` | `../plans/deconstruct/screenshots/step-dark-en.png` | Synthetic four-page test book and FakeProvider response; explicitly labelled |
| `images/library.png` | `../plans/brand-theme/screenshots/library-light-en.png` | Synthetic test library; retained as optional asset, not currently on the timeline |
| `images/badge.svg` | `../frontend/src/assets/brand/book-keeper-badge.svg` | Existing approved Book Keeper badge |
| `fonts/noto-sans-jp.ttf` | https://github.com/google/fonts/tree/main/ofl/notosansjp | SIL Open Font License, copied in `public/fonts/OFL.txt` |
| Japanese narration | macOS `say`, Kyoko, rate 175 | Local synthetic narration, generated sentence by sentence from `narration-ja.json` |
| `src/basic-captions.tsx` | https://www.remotion.dev/elements/captions/basic-captions.md | Official Remotion Basic Captions element, retained unchanged; Japanese font and size applied by the enclosing scene |

The book visible in the citation and quiz screenshots is **Allen B. Downey, Think Python, 2nd Edition, Green Tea Press, CC BY-NC 3.0**. See [`../eval/source.md`](../eval/source.md) for its source and license. This local educational presentation is not published by this task.

App behavior comes from [`../README.md`](../README.md). The qualitative cost statement comes from the 2026-10-10 comparison in [`../plans/book-study-mvp/evidence.md`](../plans/book-study-mvp/evidence.md). It does not imply improvement on every metric or on every book.
