#!/usr/bin/env python3
"""
Automated consistency & audio audit for Oral English Studio lessons.

Checks:
  1. JS syntax (`node --check`) for assets/audio-engine.js, index.html, and all lessons/*.html.
  2. DIALOGUE entries declare explicit `speaker`, `gender` ('male'|'female'), `accent`, `voice`;
     each speaker's (gender, accent, voice) is invariant across turns; `voice` ends with `_{gender}`.
  3. QUIZ items referencing a single dialogue character use pronouns matching that character's `gender`.
  4. ROLEPLAY / BOSS_TURNS entries declare explicit `partnerName`, `partnerGender`, `partnerAccent`/`accent`,
     `partnerVoice` ending with `_{partnerGender}`; single-partner ROLEPLAY arrays keep 1 invariant partner;
     multi-partner BOSS_TURNS keep invariant (partnerGender, accent, partnerVoice) per `partnerName`.
  5. Every lesson has `lessons/audio/<date>/clips.json` & `manifest.js`, every clip exists as `.m4a` > 1024 bytes,
     and every dialogue + role-play partner/model text is indexed in `LESSON_AUDIO_BY_TEXT`.
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LESSONS_DIR = ROOT / "lessons"

NODE_INSPECTOR = r"""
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
  m[0] + "\nthis.__out = { LESSON_DATE, DIALOGUE: typeof DIALOGUE!=='undefined'?DIALOGUE:[], QUIZ: typeof QUIZ!=='undefined'?QUIZ:[], ROLEPLAY: typeof ROLEPLAY!=='undefined'?ROLEPLAY:[], BOSS_TURNS: typeof BOSS_TURNS!=='undefined'?BOSS_TURNS:[] };",
  ctx
);
console.log(JSON.stringify(ctx.__out));
"""

MALE_PRONOUNS = re.compile(r"\b(he|him|his|himself)\b", re.I)
FEMALE_PRONOUNS = re.compile(r"\b(she|her|hers|herself)\b", re.I)


def check_js_syntax(errors: list[str]) -> None:
    for rel in ("assets/audio-engine.js", "assets/lesson-core.js"):
        js_path = ROOT / rel
        if not js_path.exists():
            errors.append(f"Missing shared script: {rel}")
            continue
        res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"JS syntax error in {rel}: {res.stderr.strip()}")

    html_files = [ROOT / "index.html"] + sorted(LESSONS_DIR.glob("*.html"))
    for path in html_files:
        html = path.read_text(encoding="utf-8")
        scripts = [
            m.group(1)
            for m in re.finditer(r"<script(?:\s[^>]*)?>(.*?)</script>", html, re.S | re.I)
            if "src=" not in m.group(0).split(">", 1)[0]
        ]
        for idx, code in enumerate(scripts):
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as tmp:
                tmp.write(code)
                tmp.flush()
                res = subprocess.run(["node", "--check", tmp.name], capture_output=True, text=True)
                if res.returncode != 0:
                    errors.append(f"JS syntax error in {path.name} <script#{idx}>: {res.stderr.strip()}")


def audit_lesson(html_path: Path, errors: list[str], skip_audio_files: bool = False) -> None:
    raw_html = html_path.read_text(encoding="utf-8")
    if "../assets/lesson-core.css" not in raw_html:
        errors.append(f"{html_path.name}: missing shared ../assets/lesson-core.css link")
    if "../assets/lesson-core.js" not in raw_html:
        errors.append(f"{html_path.name}: missing shared ../assets/lesson-core.js script")

    res = subprocess.run(
        ["node", "-e", NODE_INSPECTOR, str(html_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout or "{}")
    date = data.get("LESSON_DATE")
    name = html_path.name
    if not date:
        errors.append(f"{name}: missing LESSON_DATE")
        return

    # 1. Check DIALOGUE consistency
    dialogue = data.get("DIALOGUE", [])
    if not dialogue:
        errors.append(f"{name}: empty DIALOGUE")
    speakers: dict[str, tuple[str, str, str]] = {}
    for i, d in enumerate(dialogue):
        spk = d.get("speaker")
        gen = d.get("gender")
        acc = d.get("accent")
        voc = d.get("voice")
        if not spk or gen not in ("male", "female") or not acc or not voc:
            errors.append(f"{name} DIALOGUE[{i}]: missing speaker/gender/accent/voice")
            continue
        if not voc.endswith(f"_{gen}"):
            errors.append(f"{name} DIALOGUE[{i}]: speaker '{spk}' voice '{voc}' mismatches gender '{gen}'")
        if acc == "en-AU" or voc.startswith("au_"):
            errors.append(f"{name} DIALOGUE[{i}]: AU accent/voice removed; use en-US/en-GB with us_/uk_ voices")
        sig = (gen, acc, voc)
        if spk in speakers and speakers[spk] != sig:
            errors.append(f"{name} DIALOGUE[{i}]: speaker '{spk}' mutated from {speakers[spk]} to {sig}")
        speakers[spk] = sig

    # 2. Check QUIZ pronoun consistency against DIALOGUE speakers
    for qi, q in enumerate(data.get("QUIZ", [])):
        combined = " ".join([q.get("q", ""), *q.get("opts", []), q.get("exp", "")])
        mentioned = [s for s in speakers if re.search(rf"\b{re.escape(s)}\b", combined)]
        if len(mentioned) == 1:
            spk = mentioned[0]
            expected_gen = speakers[spk][0]
            # Check sentences/options referring to that character without quoting direct speech
            non_quoted = re.sub(r"'[^']*'|\"[^\"]*\"", " ", combined)
            has_male = bool(MALE_PRONOUNS.search(non_quoted))
            has_female = bool(FEMALE_PRONOUNS.search(non_quoted))
            if expected_gen == "male" and has_female:
                errors.append(f"{name} QUIZ[{qi}]: mentions male speaker '{spk}' but uses female pronoun")
            if expected_gen == "female" and has_male:
                errors.append(f"{name} QUIZ[{qi}]: mentions female speaker '{spk}' but uses male pronoun")

    # 3. Check ROLEPLAY / BOSS_TURNS consistency
    roleplay = data.get("ROLEPLAY", [])
    if roleplay:
        rp_sigs = set()
        for i, r in enumerate(roleplay):
            pname = r.get("partnerName")
            pgen = r.get("partnerGender")
            pacc = r.get("partnerAccent")
            pvoc = r.get("partnerVoice")
            if not pname or pgen not in ("male", "female") or not pacc or not pvoc:
                errors.append(f"{name} ROLEPLAY[{i}]: missing partnerName/partnerGender/partnerAccent/partnerVoice")
                continue
            if not pvoc.endswith(f"_{pgen}"):
                errors.append(f"{name} ROLEPLAY[{i}]: partnerVoice '{pvoc}' mismatches partnerGender '{pgen}'")
            rp_sigs.add((pname, pgen, pacc, pvoc))
        if len(rp_sigs) != 1:
            errors.append(f"{name} ROLEPLAY: single-partner role-play drifted across turns: {sorted(rp_sigs)}")

    boss_turns = data.get("BOSS_TURNS", [])
    if boss_turns:
        boss_speakers: dict[str, tuple[str, str, str]] = {}
        for i, r in enumerate(boss_turns):
            pname = r.get("partnerName")
            pgen = r.get("partnerGender")
            pacc = r.get("accent")
            pvoc = r.get("partnerVoice")
            if not pname or pgen not in ("male", "female") or not pacc or not pvoc:
                errors.append(f"{name} BOSS_TURNS[{i}]: missing partnerName/partnerGender/accent/partnerVoice")
                continue
            if not pvoc.endswith(f"_{pgen}"):
                errors.append(f"{name} BOSS_TURNS[{i}]: partnerVoice '{pvoc}' mismatches partnerGender '{pgen}'")
            sig = (pgen, pacc, pvoc)
            if pname in boss_speakers and boss_speakers[pname] != sig:
                errors.append(f"{name} BOSS_TURNS[{i}]: '{pname}' mutated from {boss_speakers[pname]} to {sig}")
            boss_speakers[pname] = sig

    # 4. Check audio clips + manifest.js + .m4a existence
    audio_dir = LESSONS_DIR / "audio" / date
    clips_json = audio_dir / "clips.json"
    manifest_js = audio_dir / "manifest.js"
    if not clips_json.exists():
        errors.append(f"{name}: missing {clips_json}")
        return
    if not manifest_js.exists():
        errors.append(f"{name}: missing {manifest_js}")
        return

    clips_data = json.loads(clips_json.read_text(encoding="utf-8"))
    if not skip_audio_files:
        for clip in clips_data.get("clips", []):
            cid = clip["id"]
            m4a = audio_dir / f"{cid}.m4a"
            if not m4a.exists() or m4a.stat().st_size <= 1024:
                errors.append(f"{name}: missing or too-small audio file {m4a}")

    # Load manifest.js in Node VM to inspect LESSON_AUDIO_BY_TEXT
    m_res = subprocess.run(
        [
            "node",
            "-e",
            "const fs=require('fs'),vm=require('vm');const c={window:{}};vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),c);console.log(JSON.stringify(c.window.LESSON_AUDIO_BY_TEXT||{}));",
            str(manifest_js),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    by_text = json.loads(m_res.stdout or "{}")

    required_texts = (
        [d.get("text", "") for d in dialogue]
        + [r.get("partner", "") for r in roleplay]
        + [r.get("model", "") for r in roleplay]
        + [r.get("partner", "") for r in boss_turns]
        + [r.get("model", "") for r in boss_turns]
    )
    for txt in required_texts:
        norm = " ".join(str(txt).strip().split())
        if norm and norm not in by_text:
            errors.append(f"{name}: text missing from LESSON_AUDIO_BY_TEXT: {norm[:60]}...")


def check_dashboard_sync(errors: list[str], skip_audio_files: bool = False) -> None:
    progress_path = ROOT / "plan" / "progress-log.json"
    dash_js = ROOT / "plan" / "dashboard-data.js"
    if not dash_js.exists():
        errors.append("Missing plan/dashboard-data.js (run python3 scripts/build_dashboard_data.py)")
        return

    res = subprocess.run(["node", "--check", str(dash_js)], capture_output=True, text=True)
    if res.returncode != 0:
        errors.append(f"JS syntax error in plan/dashboard-data.js: {res.stderr.strip()}")
        return

    progress = json.loads(progress_path.read_text(encoding="utf-8"))
    d_res = subprocess.run(
        [
            "node",
            "-e",
            "const fs=require('fs'),vm=require('vm');const c={window:{}};vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),c);console.log(JSON.stringify(c.window.ORAL_STUDIO_DATA||{}));",
            str(dash_js),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    dash = json.loads(d_res.stdout or "{}")

    expected_lessons = len(progress.get("lessons", []))
    expected_chunks = len(progress.get("srs_chunk_bank", []))
    actual_lessons = len(dash.get("lessons", []))
    actual_chunks = len(dash.get("srsBank", []))

    if actual_lessons != expected_lessons:
        errors.append(f"plan/dashboard-data.js lessons count ({actual_lessons}) != progress-log.json ({expected_lessons})")
    if actual_chunks != expected_chunks:
        errors.append(f"plan/dashboard-data.js srsBank count ({actual_chunks}) != progress-log.json ({expected_chunks})")

    for item in dash.get("srsBank", []):
        if not item.get("zh"):
            errors.append(f"dashboard-data.js SRS chunk missing Chinese prompt: {item.get('chunk')}")
        for ex in item.get("examples", []):
            aud = ex.get("audio")
            if not aud:
                errors.append(f"dashboard-data.js SRS example missing audio link: {item.get('chunk')}")
            elif not skip_audio_files:
                aud_path = ROOT / aud
                if not aud_path.exists() or aud_path.stat().st_size <= 1024:
                    errors.append(f"dashboard-data.js references missing/empty audio: {aud}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit Oral English Studio lessons & dashboard sync.")
    parser.add_argument(
        "--skip-audio-files",
        action="store_true",
        help="Skip verifying binary .m4a audio files on disk (useful on fresh clones before running generate_audio.py).",
    )
    args = parser.parse_args()

    errors: list[str] = []
    check_js_syntax(errors)
    lessons = sorted(LESSONS_DIR.glob("*.html"))
    for p in lessons:
        audit_lesson(p, errors, skip_audio_files=args.skip_audio_files)
    check_dashboard_sync(errors, skip_audio_files=args.skip_audio_files)

    if errors:
        print("AUDIT FAILED:")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    audio_note = " (audio binaries skipped)" if args.skip_audio_files else ""
    print(f"AUDIT PASSED: {len(lessons)} lessons + assets/audio-engine.js + index.html + plan/dashboard-data.js verified cleanly{audio_note}.")


if __name__ == "__main__":
    main()
