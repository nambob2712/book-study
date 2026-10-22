# Japanese video delivery evidence

Date: 2026-10-12 (Asia/Tokyo).

## Deliverable

- Seven scenes, 32 Japanese narration cues, 6,343 frames at 30fps: 3:31.433.
- Japanese narration, explanatory headings and subtitles. Existing application screenshots remain English.
- Local macOS Kyoko narration at rate 175. No paid TTS or new model call was needed for this video.
- Editable source: [video-japanese](../../video-japanese/README.md). [Japanese script](../../docs/video-script-ja.md) and [SRT](../../video-japanese/public/book-keeper-ja.srt).
- Final [MP4](../../video-japanese/out/book-keeper-ja.mp4): 33,775,121 bytes (about 34MB), H.264 video and AAC audio. Container duration: 211.435 seconds.

## Content review and resolutions

[Independent review](review.md) examined Japanese wording, app behavior and screenshot provenance. Its original snapshot is preserved, including its old duration; the current timeline was regenerated after these changes.

| Finding | Applied resolution |
|---|---|
| Routing was too general | The narration and diagram name the standard Claude configuration, allowed pages and possible fallback. |
| Cost result lacked scope | The result scene states that the comparison used one English book and that some source-quality results were worse; it contains no dense numeric table. |
| PDF text-layer requirement was missing | The opening workflow specifies an English PDF whose text can be selected. |
| Sample screens could be confused with real responses | Citation and deconstruction carry their own Japanese sample labels; the quiz is identified as previously verified API output. |
| Wording and the three-day review list | Shorter natural wording is used, including weak items and items to revisit after three days. |

The reviewer did not inspect the final video or listen to the narration. The main agent performed the render, timing and visual checks below. No new learner study or Japanese model-answer evaluation is claimed.

## Checks completed

- `npm run typecheck`: passed after the final layout/caption edits.
- Remotion Studio opened at port 3210 and loaded the main composition and individual scenes.
- `scripts/check-frames.mjs`: rendered all seven scenes, plus the second routing state and the deconstruction state (nine images in `video-japanese/out/checks/`).
- Inspected all nine images at 1920×1080: Japanese glyphs render; headings, subtitles and source notes fit; source notes are outside the two-line subtitle area. Corrected the source-note overlap found during the first inspection and checked the corrected renders.
- Timing audit: all 32 captions match `narration-ja.json` after removing intentional line breaks. SRT cue text matches as well. Cues are ordered and remain inside their scene boundaries.
- All seven 48kHz mono WAV files have exactly the sample count required by their scene duration. Scene durations sum to the composition duration.
- The renderer applies +5dB narration gain. Calculated PCM peaks after gain range from about -4.0 to -4.7dBFS; no PCM clipping. This is a technical check, not a listening assessment.
- Copied screenshot bytes match their original files. Provenance and licenses are in [ASSETS.md](../../video-japanese/ASSETS.md).
- Machine-readable timing, audio-peak and screenshot hash evidence: `video-japanese/out/checks/timing-report.json` (generated local output).

## Export

The export uses Remotion 4.0.534 and the already installed Chromium Headless Shell, avoiding an additional browser download:

```sh
npm run render -- --browser-executable=/Users/nambob/Library/Caches/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-mac-arm64/chrome-headless-shell
```

The browser path is specific to this machine. On another Mac, `npm run render` can use Remotion's managed browser.

Export checks passed:

- Renderer exited successfully after encoding all 6,343 frames.
- `ffprobe` confirmed H.264, 1920×1080, 30fps, 6,343 frames and an AAC audio stream. Metadata is saved in `video-japanese/out/checks/export-metadata.json`.
- Full-file FFmpeg decoding returned exit code 0. Audio measurement: mean -20.0dBFS, peak -4.0dBFS; no clipping. Log: `video-japanese/out/checks/decode.log`.
- Extracted and visually inspected nine frames from the encoded MP4, covering all seven scenes and both changing states. Japanese captions, notes and screenshot labels remained readable after encoding. Files: `video-japanese/out/checks/export-*.png`.
- The MP4 was submitted to the Codex file panel; the tool returned `queued`, so an immediate visible player was not independently observed. The file is directly available through the link above.

## Limitations and scope

- The video animates existing screenshots and explanatory diagrams. It is not a fresh recording of mouse interactions.
- Synthetic narration has not received a native-speaker listening review. A human voice recording can replace it later using new timings.
- Historical cost evidence is summarized qualitatively. No new benchmark or improvement in learning outcomes was measured.
- Work is confined to the video folder, Japanese script, the reference note in the old script and this delivery folder. Existing dirty application work was not edited by this task.
- No commit, push, deployment or publication was performed.
