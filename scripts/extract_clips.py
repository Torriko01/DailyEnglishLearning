#!/usr/bin/env python3
"""
Extract all spoken audio clips from lessons/data/*.json AND bespoke lessons/*.html
into lessons/audio/<date>/clips.json with realistic US/UK speaker voice casting.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LESSONS_DIR = ROOT / "lessons"
DATA_DIR = LESSONS_DIR / "data"

NODE_EXTRACTOR = r"""
const fs = require("fs");
const vm = require("vm");
const html = fs.readFileSync(process.argv[1], "utf8");
const scripts = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi)]
  .filter(m => !/src=/.test(m[0]))
  .map(m => m[1]);
const src = scripts.join("\n");
const m = src.match(/const LESSON_DATE[\s\S]*?(?=\/\/ Persistent State|\/\/ State|\/\/ Lesson Bootstrap|function loadState|LessonCore\.)/);
if (!m) { console.log("{}"); process.exit(0); }
const ctx = {};
vm.runInNewContext(
  m[0] + "\nthis.__out = { LESSON_DATE, WARMUPS: typeof WARMUPS!=='undefined'?WARMUPS:[], DIALOGUE: typeof DIALOGUE!=='undefined'?DIALOGUE:[], CHUNKS: typeof CHUNKS!=='undefined'?CHUNKS:[], BRIDGES: typeof BRIDGES!=='undefined'?BRIDGES:[], SHADOWING: typeof SHADOWING!=='undefined'?SHADOWING:[], ROLEPLAY: typeof ROLEPLAY!=='undefined'?ROLEPLAY:[], BOSS_TURNS: typeof BOSS_TURNS!=='undefined'?BOSS_TURNS:[], LOOP_NODES: typeof LOOP_NODES!=='undefined'?LOOP_NODES:[], LOGIC_STANCES: typeof LOGIC_STANCES!=='undefined'?LOGIC_STANCES:null, MASTERY_DECK: typeof MASTERY_DECK!=='undefined'?MASTERY_DECK:[], EXTRA_CLIPS: typeof EXTRA_CLIPS!=='undefined'?EXTRA_CLIPS:[] };",
  ctx
);
const inlineQs = [...html.matchAll(/speakText\('([^']+)'\)/g)].map(x => x[1]);
ctx.__out.INLINE_QS = inlineQs;
console.log(JSON.stringify(ctx.__out));
"""


def require_voice(item: dict, field: str, ctx: str) -> str:
    v = item.get(field)
    if not v or not isinstance(v, str):
        raise ValueError(f"Missing explicit '{field}' in {ctx}: {item}")
    return v


def emit_clips(date: str, data: dict, source_name: str) -> Path:
    clips = []
    seen = set()

    def add(cid: str, text: str, voice: str = "us_male"):
        norm = " ".join(str(text).strip().split())
        if not norm or (cid, norm) in seen:
            return
        seen.add((cid, norm))
        clips.append({"id": cid, "text": norm, "voice": voice})

    for i, w in enumerate(data.get("WARMUPS", [])):
        add(f"w_{i}", w.get("native", ""), "us_male" if i % 2 == 0 else "us_female")

    for i, n in enumerate(data.get("LOOP_NODES", [])):
        add(f"node_{i}", n.get("analogy", ""), "us_male")

    for i, d in enumerate(data.get("DIALOGUE", [])):
        add(f"dlg_{i}", d.get("text", ""), require_voice(d, "voice", f"{source_name} DIALOGUE[{i}]"))

    for i, c in enumerate(data.get("CHUNKS", [])):
        for j, ex in enumerate(c.get("examples", [])):
            add(f"ex_{i}_{j}", ex, "us_male" if j == 0 else "us_female")

    for i, b in enumerate(data.get("BRIDGES", [])):
        for j, ex in enumerate(b.get("examples", [])):
            add(f"br_{i}_{j}", ex, "us_male" if j == 0 else "uk_female")

    for i, s in enumerate(data.get("SHADOWING", [])):
        add(f"sh_{i}", s.get("plain", ""), "us_male" if i % 2 == 0 else "us_female")

    for i, r in enumerate(data.get("ROLEPLAY", [])):
        add(f"rp_p_{i}", r.get("partner", ""), require_voice(r, "partnerVoice", f"{source_name} ROLEPLAY[{i}]"))
        add(f"rp_m_{i}", r.get("model", ""), "us_male")

    for i, r in enumerate(data.get("BOSS_TURNS", [])):
        add(f"boss_p_{i}", r.get("partner", ""), require_voice(r, "partnerVoice", f"{source_name} BOSS_TURNS[{i}]"))
        add(f"boss_m_{i}", r.get("model", ""), "us_male")

    stances = data.get("LOGIC_STANCES") or {}
    for k, v in stances.items():
        full = " ".join(s.get("text", "") for s in v.get("steps", []))
        add(f"logic_{k}", full, "us_male")

    for i, q in enumerate(data.get("INLINE_QS", [])):
        add(f"ielts_q_{i}", q, "uk_female" if i % 2 == 0 else "us_male")

    for i, m in enumerate(data.get("MASTERY_DECK", [])):
        add(f"md_{i}", f"{m.get('phrase', '')}. {m.get('ex', '')}", "us_male")

    for i, e in enumerate(data.get("EXTRA_CLIPS", [])):
        add(f"extra_{i}", e.get("text", ""), e.get("voice", "us_male"))

    out_dir = LESSONS_DIR / "audio" / date
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "clips.json"
    out_path.write_text(json.dumps({"date": date, "clips": clips}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Extracted {len(clips)} clips -> {out_path}")
    return out_path


def extract_json_lesson(json_path: Path) -> Path | None:
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    date = raw.get("date")
    if not date:
        return None

    logic_stances = None
    extra_clips = list(raw.get("extraClips", []))
    for w in raw.get("widgets", []):
        if w.get("type") == "logic_stance_builder":
            logic_stances = w.get("stances") or {}
        elif w.get("type") == "escalation_ladder" and not extra_clips:
            warm = (w.get("modes") or {}).get("warm", [])
            extra_clips = [{"text": item.get("text", ""), "voice": "us_male"} for item in warm]

    ielts = raw.get("ielts") or {}
    inline_qs: list[str] = []
    seen_q: set[str] = set()
    for q in list(ielts.get("followUps") or []) + [c.get("question", "") for c in (ielts.get("followUpCards") or [])]:
        norm_q = " ".join(str(q).strip().split())
        if norm_q and norm_q not in seen_q:
            seen_q.add(norm_q)
            inline_qs.append(norm_q)

    normalized = {
        "WARMUPS": raw.get("warmups", []),
        "DIALOGUE": (raw.get("listening") or {}).get("dialogue", []),
        "CHUNKS": raw.get("chunks", []),
        "BRIDGES": raw.get("bridges", []),
        "SHADOWING": raw.get("shadowing", []),
        "ROLEPLAY": raw.get("roleplay", []),
        "BOSS_TURNS": raw.get("bossTurns", []),
        "LOOP_NODES": raw.get("loopNodes", []),
        "LOGIC_STANCES": logic_stances,
        "INLINE_QS": inline_qs,
        "MASTERY_DECK": raw.get("masteryDeck", []),
        "EXTRA_CLIPS": extra_clips,
    }
    return emit_clips(date, normalized, json_path.name)


def extract_html_lesson(html_path: Path) -> Path | None:
    if html_path.name == "player.html":
        return None
    res = subprocess.run(
        ["node", "-e", NODE_EXTRACTOR, str(html_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout or "{}")
    date = data.get("LESSON_DATE")
    if not date:
        return None
    return emit_clips(date, data, html_path.name)


def main():
    if len(sys.argv) > 1:
        targets = [Path(a) for a in sys.argv[1:]]
    else:
        targets = sorted(DATA_DIR.glob("*.json")) + [
            p for p in sorted(LESSONS_DIR.glob("*.html")) if p.name != "player.html"
        ]

    for p in targets:
        if p.suffix == ".json":
            extract_json_lesson(p)
        elif p.suffix == ".html":
            extract_html_lesson(p)


if __name__ == "__main__":
    main()
