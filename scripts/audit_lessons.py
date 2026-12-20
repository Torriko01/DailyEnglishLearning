#!/usr/bin/env python3
"""
Automated consistency, deep schema & audio audit for Oral English Studio.

Checks:
  1. Python py_compile syntax for all scripts/*.py.
  2. JS syntax (`node --check`) for assets/audio-engine.js, assets/lesson-core.js, index.html,
     lessons/player.html, and all bespoke lessons/*.html.
  3. Canonical JSON lessons (`lessons/data/*.json`) validated recursively against `plan/lesson.schema.json`
     + sibling compiled `.js` bundles (`lessons/data/*.js`).
  4. Dialogue/Quiz/Role-Play/Boss consistency (explicit gender, voice ending in _{gender}, no AU drift,
     in-bounds quiz answers, non-empty chunk examples).
  5. Every lesson has `lessons/audio/<date>/clips.json` & `manifest.js` covering dialogue/roleplay text,
     and audio files exist on disk (unless `--skip-audio-files` or `window.LESSON_AUDIO_SKIPPED === true`).
  6. `plan/dashboard-data.js` sync with `plan/progress-log.json`, bespoke HTMLs load `../plan/dashboard-data.js`,
     disk <-> progress-log.json symmetry, and duplicate-chunk check.
"""
from __future__ import annotations

import argparse
import json
import py_compile
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LESSONS_DIR = ROOT / "lessons"
DATA_DIR = LESSONS_DIR / "data"
SCRIPTS_DIR = ROOT / "scripts"
SCHEMA_PATH = ROOT / "plan" / "lesson.schema.json"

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
  m[0] + "\nthis.__out = { LESSON_DATE, DIALOGUE: typeof DIALOGUE!=='undefined'?DIALOGUE:[], QUIZ: typeof QUIZ!=='undefined'?QUIZ:[], CHUNKS: typeof CHUNKS!=='undefined'?CHUNKS:[], ROLEPLAY: typeof ROLEPLAY!=='undefined'?ROLEPLAY:[], BOSS_TURNS: typeof BOSS_TURNS!=='undefined'?BOSS_TURNS:[] };",
  ctx
);
console.log(JSON.stringify(ctx.__out));
"""

MALE_PRONOUNS = re.compile(r"\b(he|him|his|himself)\b", re.I)
FEMALE_PRONOUNS = re.compile(r"\b(she|her|hers|herself)\b", re.I)


def validate_against_schema(value: object, schema: dict, path: str, errors: list[str]) -> None:
    """Zero-dependency recursive JSON Schema subset validator for plan/lesson.schema.json."""
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")
        return
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']!r}")
        return

    expected_type = schema.get("type")
    if expected_type == "object":
        if not isinstance(value, dict):
            errors.append(f"{path}: expected object, got {type(value).__name__}")
            return
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required field '{req}'")
        props = schema.get("properties", {})
        addl = schema.get("additionalProperties")
        for k, v in value.items():
            if k in props:
                validate_against_schema(v, props[k], f"{path}.{k}", errors)
            elif isinstance(addl, dict):
                validate_against_schema(v, addl, f"{path}.{k}", errors)
            elif props and addl is not True:
                errors.append(f"{path}: unexpected property '{k}' (not defined in lesson.schema.json)")
    elif expected_type == "array":
        if not isinstance(value, list):
            errors.append(f"{path}: expected array, got {type(value).__name__}")
            return
        min_items = schema.get("minItems")
        max_items = schema.get("maxItems")
        if min_items is not None and len(value) < min_items:
            errors.append(f"{path}: expected at least {min_items} items, got {len(value)}")
        if max_items is not None and len(value) > max_items:
            errors.append(f"{path}: expected at most {max_items} items, got {len(value)}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(value):
                validate_against_schema(item, item_schema, f"{path}[{idx}]", errors)
    elif expected_type == "string":
        if not isinstance(value, str):
            errors.append(f"{path}: expected string, got {type(value).__name__}")
            return
        min_len = schema.get("minLength")
        if min_len is not None and len(value) < min_len:
            errors.append(f"{path}: string length {len(value)} < minLength {min_len}")
        pat = schema.get("pattern")
        if pat and not re.search(pat, value):
            errors.append(f"{path}: string {value!r} does not match pattern {pat!r}")
    elif expected_type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            errors.append(f"{path}: expected integer, got {type(value).__name__}")
            return
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: integer {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: integer {value} > maximum {schema['maximum']}")


def check_code_syntax(errors: list[str]) -> None:
    for py_path in sorted(SCRIPTS_DIR.glob("*.py")):
        try:
            py_compile.compile(str(py_path), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"Python syntax error in {py_path.name}: {exc}")

    for rel in ("assets/audio-engine.js", "assets/lesson-core.js"):
        js_path = ROOT / rel
        if not js_path.exists():
            errors.append(f"Missing shared script: {rel}")
            continue
        res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"JS syntax error in {rel}: {res.stderr.strip()}")

    html_files = [ROOT / "index.html", LESSONS_DIR / "player.html"] + [
        p for p in sorted(LESSONS_DIR.glob("*.html")) if p.name != "player.html"
    ]
    for path in html_files:
        if not path.exists():
            errors.append(f"Missing HTML file: {path.relative_to(ROOT)}")
            continue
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


def validate_lesson_payload(
    name: str,
    date: str,
    dialogue: list[dict],
    quiz: list[dict],
    chunks: list[dict],
    roleplay: list[dict],
    boss_turns: list[dict],
    errors: list[str],
    skip_audio_files: bool = False,
) -> bool:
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

    for qi, q in enumerate(quiz):
        opts = q.get("opts", [])
        ans = q.get("ans")
        if not isinstance(ans, int) or ans < 0 or ans >= len(opts):
            errors.append(f"{name} QUIZ[{qi}]: answer index {ans!r} out of range for {len(opts)} opts")
        combined = " ".join([q.get("q", ""), *opts, q.get("exp", "")])
        mentioned = [s for s in speakers if re.search(rf"\b{re.escape(s)}\b", combined)]
        if len(mentioned) == 1:
            spk = mentioned[0]
            expected_gen = speakers[spk][0]
            non_quoted = re.sub(r"'[^']*'|\"[^\"]*\"", " ", combined)
            has_male = bool(MALE_PRONOUNS.search(non_quoted))
            has_female = bool(FEMALE_PRONOUNS.search(non_quoted))
            if expected_gen == "male" and has_female:
                errors.append(f"{name} QUIZ[{qi}]: mentions male speaker '{spk}' but uses female pronoun")
            if expected_gen == "female" and has_male:
                errors.append(f"{name} QUIZ[{qi}]: mentions female speaker '{spk}' but uses male pronoun")

    for ci, c in enumerate(chunks):
        ex = c.get("examples", [])
        if not isinstance(ex, list) or not ex or not all(isinstance(x, str) and x.strip() for x in ex):
            errors.append(f"{name} CHUNKS[{ci}] ({c.get('phrase')}): missing non-empty examples[]")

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
            if pacc == "en-AU" or pvoc.startswith("au_"):
                errors.append(f"{name} ROLEPLAY[{i}]: AU accent/voice removed; use en-US/en-GB")
            rp_sigs.add((pname, pgen, pacc, pvoc))
        if len(rp_sigs) != 1:
            errors.append(f"{name} ROLEPLAY: single-partner role-play drifted across turns: {sorted(rp_sigs)}")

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

    audio_dir = LESSONS_DIR / "audio" / date
    clips_json = audio_dir / "clips.json"
    manifest_js = audio_dir / "manifest.js"
    if not clips_json.exists():
        errors.append(f"{name}: missing {clips_json}")
        return False
    if not manifest_js.exists():
        errors.append(f"{name}: missing {manifest_js}")
        return False

    clips_data = json.loads(clips_json.read_text(encoding="utf-8"))
    m_res = subprocess.run(
        [
            "node",
            "-e",
            "const fs=require('fs'),vm=require('vm');const c={window:{}};vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),c);console.log(JSON.stringify({s:Boolean(c.window.LESSON_AUDIO_SKIPPED),m:c.window.LESSON_AUDIO_MANIFEST||{},t:c.window.LESSON_AUDIO_BY_TEXT||{}}));",
            str(manifest_js),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    parsed_m = json.loads(m_res.stdout or "{}")
    audio_skipped = bool(parsed_m.get("s"))
    manifest_map = parsed_m.get("m", {})
    by_text = parsed_m.get("t", {})

    if not skip_audio_files and not audio_skipped:
        for clip in clips_data.get("clips", []):
            cid = clip["id"]
            rel = manifest_map.get(cid)
            aud_file = (LESSONS_DIR / rel) if rel else (audio_dir / f"{cid}.m4a")
            if not aud_file.exists() or aud_file.stat().st_size <= 1024:
                errors.append(f"{name}: missing or too-small audio file {aud_file}")

    if not audio_skipped:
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
    return audio_skipped


def audit_json_lesson(json_path: Path, schema: dict, errors: list[str], skip_audio_files: bool = False) -> tuple[str | None, bool]:
    name = f"data/{json_path.name}"
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    validate_against_schema(raw, schema, name, errors)
    date = raw.get("date")
    if not date:
        return None, False

    js_bundle = json_path.with_suffix(".js")
    if not js_bundle.exists():
        errors.append(f"{name}: missing compiled {js_bundle.relative_to(ROOT)} (run build_dashboard_data.py)")
    else:
        res = subprocess.run(["node", "--check", str(js_bundle)], capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"{name}: JS syntax error in {js_bundle.name}: {res.stderr.strip()}")

    listening = raw.get("listening") or {}
    audio_skipped = validate_lesson_payload(
        name=name,
        date=date,
        dialogue=listening.get("dialogue", []),
        quiz=listening.get("quiz", []),
        chunks=raw.get("chunks", []),
        roleplay=raw.get("roleplay", []),
        boss_turns=raw.get("bossTurns", []),
        errors=errors,
        skip_audio_files=skip_audio_files,
    )
    return date, audio_skipped


def audit_html_lesson(html_path: Path, errors: list[str], skip_audio_files: bool = False) -> tuple[str | None, bool]:
    raw_html = html_path.read_text(encoding="utf-8")
    if "../assets/lesson-core.css" not in raw_html:
        errors.append(f"{html_path.name}: missing shared ../assets/lesson-core.css link")
    if "../assets/lesson-core.js" not in raw_html:
        errors.append(f"{html_path.name}: missing shared ../assets/lesson-core.js script")
    if "../plan/dashboard-data.js" not in raw_html:
        errors.append(f"{html_path.name}: missing ../plan/dashboard-data.js script (required for profile isolation)")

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
        return None, False

    audio_skipped = validate_lesson_payload(
        name=name,
        date=date,
        dialogue=data.get("DIALOGUE", []),
        quiz=data.get("QUIZ", []),
        chunks=data.get("CHUNKS", []),
        roleplay=data.get("ROLEPLAY", []),
        boss_turns=data.get("BOSS_TURNS", []),
        errors=errors,
        skip_audio_files=skip_audio_files,
    )
    return date, audio_skipped


def check_dashboard_sync(
    disk_dates: set[str],
    skipped_audio_dates: set[str],
    errors: list[str],
    skip_audio_files: bool = False,
) -> None:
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

    prog_lessons = progress.get("lessons", [])
    expected_lessons = len(prog_lessons)
    expected_chunks = len(progress.get("srs_chunk_bank", []))
    actual_lessons = len(dash.get("lessons", []))
    actual_chunks = len(dash.get("srsBank", []))

    if actual_lessons != expected_lessons:
        errors.append(f"plan/dashboard-data.js lessons count ({actual_lessons}) != progress-log.json ({expected_lessons})")
    if actual_chunks != expected_chunks:
        errors.append(f"plan/dashboard-data.js srsBank count ({actual_chunks}) != progress-log.json ({expected_chunks})")
    if not dash.get("profile") or not dash["profile"].get("profileId"):
        errors.append("plan/dashboard-data.js missing embedded profile metadata")

    # Disk <-> progress-log.json symmetry check
    prog_dates = {l.get("date") for l in prog_lessons if l.get("date")}
    for l in prog_lessons:
        rel = str(l.get("file", "")).split("?", 1)[0]
        if not rel or not (ROOT / rel).exists():
            errors.append(f"progress-log.json references missing lesson file: {l.get('file')}")
        if "player.html" in str(l.get("file", "")) and not (DATA_DIR / f"{l.get('date')}.json").exists():
            errors.append(f"progress-log.json lesson {l.get('date')} points to player.html without lessons/data/{l.get('date')}.json")
    missing_from_log = disk_dates - prog_dates
    if missing_from_log:
        errors.append(f"Lesson(s) on disk not registered in plan/progress-log.json: {sorted(missing_from_log)}")

    # Duplicate chunk check in SRS bank
    seen_chunks: set[str] = set()
    for item in progress.get("srs_chunk_bank", []):
        norm_c = str(item.get("chunk", "")).strip().lower()
        if norm_c in seen_chunks:
            errors.append(f"progress-log.json srs_chunk_bank has duplicate chunk: {item.get('chunk')}")
        seen_chunks.add(norm_c)

    for item in dash.get("srsBank", []):
        if not item.get("zh"):
            errors.append(f"dashboard-data.js SRS chunk missing native prompt (zh): {item.get('chunk')}")
        if item.get("lessonDate") in skipped_audio_dates:
            continue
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
    check_code_syntax(errors)
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    json_lessons = sorted(DATA_DIR.glob("*.json")) if DATA_DIR.exists() else []
    html_lessons = [p for p in sorted(LESSONS_DIR.glob("*.html")) if p.name != "player.html"]

    disk_dates: set[str] = set()
    skipped_audio_dates: set[str] = set()

    for jp in json_lessons:
        dt, skipped = audit_json_lesson(jp, schema, errors, skip_audio_files=args.skip_audio_files)
        if dt:
            disk_dates.add(dt)
            if skipped:
                skipped_audio_dates.add(dt)
    for hp in html_lessons:
        dt, skipped = audit_html_lesson(hp, errors, skip_audio_files=args.skip_audio_files)
        if dt:
            disk_dates.add(dt)
            if skipped:
                skipped_audio_dates.add(dt)

    check_dashboard_sync(disk_dates, skipped_audio_dates, errors, skip_audio_files=args.skip_audio_files)

    if errors:
        print("AUDIT FAILED:")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    audio_note = " (audio binaries skipped)" if args.skip_audio_files else ""
    print(
        f"AUDIT PASSED: {len(json_lessons)} JSON lessons + {len(html_lessons)} bespoke HTML lessons + "
        f"player.html + shared core + dashboard-data.js verified cleanly{audio_note}."
    )


if __name__ == "__main__":
    main()
