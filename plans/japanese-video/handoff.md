# Japanese video handoff

Status: COMPLETE (local delivery).

## Use

- [Watch MP4](../../video-japanese/out/book-keeper-ja.mp4): Japanese narration and subtitles, 3:31, 1080p, about 34MB.
- [Read Japanese script](../../docs/video-script-ja.md).
- [Subtitle file](../../video-japanese/public/book-keeper-ja.srt).
- [Editing and rerendering instructions](../../video-japanese/README.md).

The video explains the app in short sentences, with a qualitative explanation of evaluation results. App screenshots remain English. Sample answers are labelled separately from previously verified API output.

## Verification

Typecheck, narration/caption matching, frame timing, full MP4 decode and visual inspection of all seven scenes passed. An independent content review was completed and its four important points were addressed. Details and limits are in [evidence.md](evidence.md).

Synthetic Kyoko narration has not had a native-speaker listening review. This is an editable local presentation, using still screenshots and diagrams rather than newly captured mouse interaction. Nothing was committed or published.

## Processes

Remotion Studio was started for this task on port 3210 (node PID 51661, `npm start`, in `video-japanese/`) and terminated after the export. The task's temporary Studio browser tab was closed. Render and check commands completed. The pre-existing app on port 8765 was not stopped.

## Continuing later

Edit `narration-ja.json` and `src/scenes/`, then follow the README to regenerate speech/timing, check visuals and export. Generated audio and MP4 are ignored by Git and can be regenerated on macOS with Kyoko and FFmpeg installed. Do not overwrite the independent app/WebKit changes already present in this checkout.
