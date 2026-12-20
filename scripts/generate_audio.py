#!/usr/bin/env python3
"""
Generate studio-grade local Neural TTS audio (.m4a) for Oral English lessons
using on-device Kokoro-82M ONNX (`kokoro-onnx`) + macOS built-in `afconvert`.

Once the model files are cached inside `<project>/.cache/kokoro/`, generation
runs 100% locally and offline with zero cloud dependencies!

Usage:
  uv run --cache-dir ".cache/uv" --with kokoro-onnx --with soundfile \
    python3 scripts/generate_audio.py lessons/audio/2026-12-15/clips.json
"""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache" / "kokoro"

MODEL_CANDIDATES = [
    (
        "kokoro-v1.0.int8.onnx",
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx",
    ),
    (
        "kokoro-v1.0.onnx",
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    ),
]
VOICES_FILE = "voices-v1.0.bin"
VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"

# Curated human-sounding Kokoro v1.0 neural voices (US + UK)
VOICE_MAP = {
    "us_male": ("am_michael", "en-us"),
    "us_female": ("af_heart", "en-us"),
    "uk_female": ("bf_emma", "en-gb"),
    "uk_male": ("bm_george", "en-gb"),
}


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"Downloading {dest.name} via curl ...", flush=True)
    for extra in ([], ["--http1.1"]):
        tmp.unlink(missing_ok=True)
        cmd = [
            "/usr/bin/curl",
            "-fL",
            "--retry", "8",
            "--retry-delay", "2",
            "--retry-all-errors",
            "--connect-timeout", "20",
            *extra,
            "-o", str(tmp),
            url,
        ]
        res = subprocess.run(cmd)
        if res.returncode == 0 and tmp.exists() and tmp.stat().st_size > 1_000_000:
            if dest.suffix == ".onnx":
                import onnxruntime as ort
                try:
                    ort.InferenceSession(str(tmp), providers=["CPUExecutionProvider"])
                except Exception as exc:
                    print(f"ONNX validation failed for {dest.name}: {exc}", flush=True)
                    tmp.unlink(missing_ok=True)
                    continue
            tmp.replace(dest)
            print(f"Saved {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)", flush=True)
            return
    tmp.unlink(missing_ok=True)
    raise RuntimeError(f"curl failed downloading {url}")


def ensure_models() -> tuple[Path, Path]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    voices_path = CACHE_DIR / VOICES_FILE
    if not voices_path.exists() or voices_path.stat().st_size < 1_000_000:
        download_file(VOICES_URL, voices_path)

    for fname, _ in MODEL_CANDIDATES:
        p = CACHE_DIR / fname
        if p.exists() and p.stat().st_size > 20_000_000:
            return p, voices_path

    last_err = None
    for fname, url in MODEL_CANDIDATES:
        p = CACHE_DIR / fname
        try:
            download_file(url, p)
            return p, voices_path
        except Exception as exc:
            last_err = exc
            print(f"Fallback from {fname}: {exc}", flush=True)
    raise RuntimeError(f"Could not download Kokoro ONNX model: {last_err}")


def normalize_text(text: str) -> str:
    return (
        " ".join(str(text).strip().split())
        .replace("—", ", ")
        .replace("–", ", ")
    )


def encode_audio(wav_path: Path, out_dir: Path, cid: str) -> tuple[Path, str]:
    """Encode WAV -> .m4a using macOS afconvert or cross-platform ffmpeg; fall back to .wav."""
    m4a_path = out_dir / f"{cid}.m4a"
    if m4a_path.exists() and m4a_path.stat().st_size >= 1000:
        return m4a_path, m4a_path.name

    if platform.system() == "Darwin" and Path("/usr/bin/afconvert").exists():
        subprocess.run(
            ["/usr/bin/afconvert", "-f", "m4af", "-d", "aac", "-b", "64000", str(wav_path), str(m4a_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return m4a_path, m4a_path.name

    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(wav_path), "-c:a", "aac", "-b:a", "64k", str(m4a_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return m4a_path, m4a_path.name

    # Pure offline cross-platform fallback if neither afconvert nor ffmpeg is installed
    wav_out = out_dir / f"{cid}.wav"
    shutil.copyfile(wav_path, wav_out)
    return wav_out, wav_out.name


def process_clips_file(kokoro: Kokoro, clips_json_path: Path) -> None:
    data = json.loads(clips_json_path.read_text(encoding="utf-8"))
    out_dir = clips_json_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest = {}
    by_text = {}
    generated = 0

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_wav = Path(tmpdir) / "clip.wav"
        for clip in data["clips"]:
            cid = clip["id"]
            raw_text = " ".join(str(clip["text"]).strip().split())
            synth_text = normalize_text(raw_text)
            voice_name, lang = VOICE_MAP.get(clip.get("voice", "us_male"), ("am_michael", "en-us"))

            existing_m4a = out_dir / f"{cid}.m4a"
            existing_wav = out_dir / f"{cid}.wav"
            if existing_m4a.exists() and existing_m4a.stat().st_size >= 1000:
                out_name = existing_m4a.name
            elif existing_wav.exists() and existing_wav.stat().st_size >= 1000:
                out_name = existing_wav.name
            else:
                samples, sr = kokoro.create(synth_text, voice=voice_name, speed=1.0, lang=lang)
                sf.write(str(tmp_wav), samples, sr)
                _, out_name = encode_audio(tmp_wav, out_dir, cid)
                generated += 1

            rel = f"audio/{out_dir.name}/{out_name}"
            manifest[cid] = rel
            by_text[raw_text] = rel

    manifest_js = (
        "// Auto-generated by scripts/generate_audio.py (Kokoro-82M Neural TTS)\n"
        f"window.LESSON_AUDIO_MANIFEST = {json.dumps(manifest, indent=2, ensure_ascii=False)};\n"
        f"window.LESSON_AUDIO_BY_TEXT = {json.dumps(by_text, indent=2, ensure_ascii=False)};\n"
    )
    (out_dir / "manifest.js").write_text(manifest_js, encoding="utf-8")
    print(f"[{out_dir.name}] Ready: {len(manifest)} clips ({generated} newly synthesized) -> manifest.js", flush=True)


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: generate_audio.py <path-to-clips.json> [...]", file=sys.stderr)
        sys.exit(1)

    model_path, voices_path = ensure_models()
    kokoro = Kokoro(str(model_path), str(voices_path))
    for arg in sys.argv[1:]:
        process_clips_file(kokoro, Path(arg))


if __name__ == "__main__":
    main()
