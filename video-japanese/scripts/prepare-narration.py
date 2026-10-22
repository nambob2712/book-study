"""Build local Japanese narration and exact sentence captions using macOS say."""

import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
RATE = 48000
FPS = 30


def run(args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


def spoken(text):
    return text.replace("Book Keeper", "ブックキーパー").replace("PDF", "ピーディーエフ").replace("AI", "エーアイ").replace("Claude", "クロード")


def subtitle(text):
    if len(text) <= 36:
        return text
    breaks = [i + 1 for i, c in enumerate(text) if c in '、。' and len(text) * 0.3 < i < len(text) * 0.7]
    if not breaks:
        return text
    cut = min(breaks, key=lambda i: abs(i - len(text) / 2))
    return text[:cut] + '\n' + text[cut:]


def main():
    for name in ("say", "ffmpeg"):
        if not shutil.which(name):
            raise SystemExit(f"Required local command not found: {name}")
    script = json.loads((ROOT / "narration-ja.json").read_text())
    cache = ROOT / ".cache" / "speech"
    audio = ROOT / "public" / "audio"
    cache.mkdir(parents=True, exist_ok=True)
    audio.mkdir(parents=True, exist_ok=True)
    timeline = []
    global_samples = 0
    srt = []

    def timestamp(samples):
        ms = round(samples * 1000 / RATE)
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"

    for scene in script["scenes"]:
        chunks = [bytes(round(0.8 * RATE) * 2)]
        samples = round(0.8 * RATE)
        captions = []
        for cue in scene["cues"]:
            text = cue["text"]
            fingerprint = hashlib.sha256((script["voice"] + str(script["rate"]) + spoken(text)).encode()).hexdigest()[:20]
            wav_path = cache / f"{fingerprint}.wav"
            if not wav_path.exists():
                text_path = cache / f"{fingerprint}.txt"
                aiff_path = cache / f"{fingerprint}.aiff"
                text_path.write_text(spoken(text), encoding="utf-8")
                run(["say", "-v", script["voice"], "-r", str(script["rate"]), "-f", str(text_path), "-o", str(aiff_path)])
                run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff_path), "-ar", str(RATE), "-ac", "1", "-c:a", "pcm_s16le", str(wav_path)])
            with wave.open(str(wav_path), "rb") as recording:
                if recording.getframerate() != RATE or recording.getnchannels() != 1 or recording.getsampwidth() != 2:
                    raise ValueError(f"Unexpected cached audio format: {wav_path}")
                length = recording.getnframes()
                chunks.append(recording.readframes(length))
            captions.append({"text": subtitle(text), "startMs": samples * 1000 / RATE, "endMs": (samples + length) * 1000 / RATE, "timestampMs": None, "confidence": None, "pageBreakAfter": True})
            srt.append(f"{len(srt) + 1}\n{timestamp(global_samples + samples)} --> {timestamp(global_samples + samples + length)}\n{subtitle(text)}\n")
            samples += length
            pause = round(0.3 * RATE)
            chunks.append(bytes(pause * 2))
            samples += pause
        frames = math.ceil((samples / RATE + 1) * FPS)
        padded_samples = frames * (RATE // FPS)
        chunks.append(bytes((padded_samples - samples) * 2))
        with wave.open(str(audio / f"{scene['id']}.wav"), "wb") as result:
            result.setnchannels(1)
            result.setsampwidth(2)
            result.setframerate(RATE)
            result.writeframes(b"".join(chunks))
        timeline.append({"id": scene["id"], "startFrame": global_samples // (RATE // FPS), "durationInFrames": frames, "captions": captions})
        global_samples += padded_samples
    data = {"fps": FPS, "durationInFrames": global_samples // (RATE // FPS), "scenes": timeline}
    (ROOT / "src" / "timing.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    (ROOT / "public" / "book-keeper-ja.srt").write_text("\n".join(srt), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / 'scripts/sync-timeline.py')], check=True)
    print(json.dumps({"seconds": global_samples / RATE, "frames": data["durationInFrames"], "scenes": [{"id": x["id"], "frames": x["durationInFrames"]} for x in timeline]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
