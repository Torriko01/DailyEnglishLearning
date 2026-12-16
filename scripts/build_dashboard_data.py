#!/usr/bin/env python3
"""
Generate plan/dashboard-data.js from plan/progress-log.json + lessons/*.html + lessons/audio/*/manifest.js.

Keeps index.html 100% offline-compatible over file:// while maintaining a single source of truth
for both the lesson catalog and the enriched cross-lesson SRS flashcard bank (with studio .m4a paths).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROGRESS_PATH = ROOT / "plan" / "progress-log.json"
OUTPUT_PATH = ROOT / "plan" / "dashboard-data.js"

NODE_EXTRACT_CHUNKS = r"""
const fs = require("fs");
const vm = require("vm");
const htmlPath = process.argv[1];
const manifestPath = process.argv[2];

const html = fs.readFileSync(htmlPath, "utf8");
const scripts = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi)]
  .filter(m => !/src=/.test(m[0]))
  .map(m => m[1])
  .join("\n");
const m = scripts.match(/const LESSON_DATE[\s\S]*?(?=\/\/ Persistent State|\/\/ State|\/\/ Lesson Bootstrap|function loadState|LessonCore\.)/);
let chunks = [];
if (m) {
  const ctx = {};
  vm.runInNewContext(
    m[0] + "\nthis.__c = (typeof CHUNKS!=='undefined'?CHUNKS:[]).concat(typeof BRIDGES!=='undefined'?BRIDGES:[]);",
    ctx
  );
  chunks = ctx.__c || [];
}

let byText = {};
if (manifestPath && fs.existsSync(manifestPath)) {
  const mCtx = { window: {} };
  vm.runInNewContext(fs.readFileSync(manifestPath, "utf8"), mCtx);
  byText = mCtx.window.LESSON_AUDIO_BY_TEXT || {};
}

console.log(JSON.stringify({ chunks, byText }));
"""


def norm_key(text: str) -> str:
    return " ".join(str(text or "").strip().split())


def extract_lesson_data(lesson_file: Path, lesson_date: str) -> tuple[list[dict], dict[str, str]]:
    manifest_path = ROOT / "lessons" / "audio" / lesson_date / "manifest.js"
    res = subprocess.run(
        ["node", "-e", NODE_EXTRACT_CHUNKS, str(lesson_file), str(manifest_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    parsed = json.loads(res.stdout or "{}")
    return parsed.get("chunks", []), parsed.get("byText", {})


def build_payload() -> dict:
    progress = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))
    lessons_raw = progress.get("lessons", [])
    lesson_by_date: dict[str, dict] = {}
    extracted_by_date: dict[str, tuple[list[dict], dict[str, str]]] = {}

    lessons_out = []
    for l in lessons_raw:
        date = l["date"]
        lesson_by_date[date] = l
        lesson_path = ROOT / l["file"]
        if lesson_path.exists():
            extracted_by_date[date] = extract_lesson_data(lesson_path, date)
        else:
            extracted_by_date[date] = ([], {})

        lessons_out.append({
            "day": l.get("day"),
            "date": date,
            "weekday": l.get("weekday", ""),
            "track": l.get("track", ""),
            "title": l.get("title", ""),
            "file": l.get("file", ""),
            "usesThreeJs": bool(l.get("uses_threejs", False)),
            "summary": l.get("summary", ""),
            "chunks": l.get("chunks", []),
        })

    srs_out = []
    unmatched = []
    for idx, item in enumerate(progress.get("srs_chunk_bank", [])):
        date = item["introduced"]
        phrase = item["chunk"]
        lesson_meta = lesson_by_date.get(date, {})
        chunks, by_text = extracted_by_date.get(date, ([], {}))

        hit = None
        target_norm = phrase.strip().lower()
        for c in chunks:
            if str(c.get("phrase", "")).strip().lower() == target_norm:
                hit = c
                break

        if not hit:
            unmatched.append(f"{date}: {phrase}")
            lesson_chunk_id = f"s{idx + 1}"
            examples_out = []
            zh = ""
            textbook = ""
            register = "Conversational"
            nuance = ""
        else:
            lesson_chunk_id = str(hit.get("id") or f"s{idx + 1}")
            zh = hit.get("zh", "")
            textbook = hit.get("textbook", "")
            register = hit.get("register", "Conversational")
            nuance = hit.get("nuance", "")
            examples_out = []
            for ex in hit.get("examples", []):
                norm = norm_key(ex)
                rel_audio = by_text.get(norm)
                audio_from_root = f"lessons/{rel_audio}" if rel_audio else None
                examples_out.append({
                    "text": ex,
                    "audio": audio_from_root,
                })

        srs_out.append({
            "id": f"{date}::{lesson_chunk_id}",
            "lessonDate": date,
            "lessonChunkId": lesson_chunk_id,
            "lessonTitle": lesson_meta.get("title", ""),
            "lessonFile": lesson_meta.get("file", ""),
            "track": lesson_meta.get("track", ""),
            "chunk": phrase,
            "zh": zh,
            "textbook": textbook,
            "register": register,
            "nuance": nuance,
            "examples": examples_out,
            "introduced": date,
            "nextReview": item.get("next_review", date),
            "stage": int(item.get("stage", 1)),
            "lastRating": item.get("last_rating"),
            "lastReviewed": item.get("last_reviewed"),
            "lapses": int(item.get("lapses", 0)),
            "reviews": int(item.get("reviews", 0)),
            "bookmarked": bool(item.get("bookmarked", False)),
        })

    if unmatched:
        print(f"WARNING: {len(unmatched)} SRS chunks had no HTML metadata match:", file=sys.stderr)
        for u in unmatched:
            print("  -", u, file=sys.stderr)

    phase_raw = progress.get("current_phase", "Phase 1 · B1+ → B2")
    phase_short = phase_raw.replace("->", "→")

    return {
        "schemaVersion": 2,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "currentPhase": phase_short,
        "totalLessons": len(lessons_out),
        "totalChunks": len(srs_out),
        "pendingCatchupTracks": progress.get("pending_catchup_tracks", []),
        "learnerTelemetry": progress.get("learner_telemetry", {}),
        "lessons": lessons_out,
        "srsBank": srs_out,
    }


def main() -> None:
    payload = build_payload()
    js = (
        "// Auto-generated by scripts/build_dashboard_data.py from plan/progress-log.json\n"
        "// Do not edit by hand; rerun build_dashboard_data.py after updating progress-log.json.\n"
        f"window.ORAL_STUDIO_DATA = {json.dumps(payload, ensure_ascii=False, indent=2)};\n"
    )
    OUTPUT_PATH.write_text(js, encoding="utf-8")
    audio_hits = sum(
        1 for c in payload["srsBank"] for ex in c["examples"] if ex.get("audio")
    )
    audio_total = sum(len(c["examples"]) for c in payload["srsBank"])
    print(
        f"Built {OUTPUT_PATH.relative_to(ROOT)}: "
        f"{payload['totalLessons']} lessons, {payload['totalChunks']} SRS chunks, "
        f"{audio_hits}/{audio_total} studio audio clips linked."
    )


if __name__ == "__main__":
    main()
