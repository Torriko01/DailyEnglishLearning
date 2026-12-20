#!/usr/bin/env python3
"""
BYOK (Bring Your Own Key) Daily Lesson Generator for Oral English Studio.

Reads `plan/learner-profile.json`, `plan/progress-log.json`, and `plan/lesson.schema.json`,
generates a personalized `lessons/data/YYYY-MM-DD.json` lesson via Gemini / OpenAI-compatible /
Anthropic APIs using only the Python standard library, validates character/gender/voice
invariance, updates `plan/progress-log.json`, extracts & synthesizes local Kokoro audio,
and runs `scripts/audit_lessons.py`.

Examples:
  python3 scripts/generate_lesson.py --dry-run-prompt
  python3 scripts/generate_lesson.py --from-json /path/to/pasted_lesson.json --no-audio
  GEMINI_API_KEY=... python3 scripts/generate_lesson.py --provider gemini
  OPENAI_API_KEY=... python3 scripts/generate_lesson.py --provider openai --model gpt-4.1-mini
  OPENAI_API_KEY=ollama python3 scripts/generate_lesson.py --provider openai --base-url http://localhost:11434/v1 --model qwen2.5:14b
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "plan" / "learner-profile.json"
PROGRESS_PATH = ROOT / "plan" / "progress-log.json"
SCHEMA_PATH = ROOT / "plan" / "lesson.schema.json"
DATA_DIR = ROOT / "lessons" / "data"


def today_in_profile(profile: dict) -> tuple[str, str]:
    tz_name = (profile.get("daily_schedule") or {}).get("timezone", "UTC")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    now = datetime.now(tz)
    return now.strftime("%Y-%m-%d"), now.strftime("%A")


def pick_track(profile: dict, progress: dict, weekday: str, override_track: str | None) -> tuple[str, str | None]:
    if override_track:
        return override_track, None
    pending = progress.get("pending_catchup_tracks") or []
    if pending:
        return pending[0]["track"], pending[0]["track"]
    for item in profile.get("weekly_rotation", []):
        if str(item.get("day", "")).lower() == weekday.lower():
            return item.get("track", "Everyday Living"), None
    return "Everyday Living", None


def select_due_chunks(progress: dict, target_date: str, limit: int = 4) -> list[dict]:
    weak_names = [w["chunk"] for w in ((progress.get("learner_telemetry") or {}).get("weak_chunks") or [])]
    weak_rank = {name.lower(): idx for idx, name in enumerate(weak_names)}
    bank = progress.get("srs_chunk_bank") or []
    due = [c for c in bank if str(c.get("next_review", "9999-99-99")) <= target_date]
    due.sort(key=lambda c: (
        0 if c["chunk"].lower() in weak_rank else 1,
        weak_rank.get(c["chunk"].lower(), 999),
        c.get("next_review", target_date),
    ))
    selected = due[:limit]
    if len(selected) < limit and bank:
        # Top up with weakest/lowest-stage chunks so Module 1 always warms up effectively
        rest = [c for c in bank if c not in selected]
        rest.sort(key=lambda c: (c.get("stage", 1), c.get("next_review", target_date)))
        selected.extend(rest[: limit - len(selected)])
    return selected


def build_prompt(profile: dict, progress: dict, schema: dict, target_date: str, weekday: str, track: str, custom_topic: str | None) -> str:
    next_day = int(progress.get("total_lessons", 0)) + 1
    due_chunks = select_due_chunks(progress, target_date, limit=4)
    past_titles = [f"- {l['date']} ({l['track']}): {l['title']}" for l in (progress.get("lessons") or [])[-12:]]
    existing_phrases = [c["chunk"] for c in (progress.get("srs_chunk_bank") or [])]
    weak_list = (progress.get("learner_telemetry") or {}).get("weak_chunks") or []
    recent_sentences = (progress.get("learner_telemetry") or {}).get("recent_personal_sentences") or []

    sched = profile.get("daily_schedule", {})
    bg = profile.get("background_and_interests", {})
    lvl = profile.get("current_level", {})

    due_text = "\n".join(f"- {c['chunk']} (introduced {c['introduced']}, stage {c.get('stage', 1)})" for c in due_chunks) or "- Day 1 baseline diagnostic (no prior chunks yet)"
    weak_text = "\n".join(f"- {w['chunk']} [{w['status']}, lapses={w['lapses']}]" for w in weak_list[:8]) or "- None reported yet"
    sent_text = "\n".join(f"- [{s.get('date','')}] {s.get('text','')}" for s in recent_sentences[:5]) or "- None yet"

    topic_line = f"Specific requested topic: {custom_topic}" if custom_topic else f"Pick a fresh, vivid topic within track '{track}' personalized to the learner's background."

    return f"""You are an expert IELTS & Conversational Oral English Coach generating a structured daily JSON lesson for `lessons/player.html`.

OUTPUT RULES:
- Return ONE valid JSON object ONLY (no markdown fences, no commentary).
- `"schema"` MUST be `"oral_lesson_v1"`, `"date"` MUST be `"{target_date}"`, `"day"` MUST be {next_day}, `"weekday"` MUST be `"{weekday}"`, `"track"` MUST be `"{track}"`.
- Native prompt language (`zh` fields): `{profile.get("native_language", "zh-CN")}` (concise natural explanations in the learner's language; all English lines strictly idiomatic US/UK English).
- NO Australian accent (`en-AU` / `au_male` / `au_female` are forbidden). Use ONLY `"en-US"` (`"us_male"`/`"us_female"`) or `"en-GB"` (`"uk_male"`/`"uk_female"`).
- CHARACTER INVARIANCE CONTRACT (CRITICAL):
  1. Every `listening.dialogue` entry must declare `speaker`, `gender` (`"male"`|`female`), `accent` (`"en-US"`|`en-GB`), `voice` (`"us_male"`|`us_female"`|`uk_male"`|`uk_female"` ending in `_{{gender}}`), `text`, `html` (highlighting target chunks with `<mark>...</mark>`). Keep `(gender, accent, voice)` identical for every turn of the same speaker.
  2. Every `listening.quiz` question referencing a single character must use pronouns matching their declared `gender`.
  3. All 5 `roleplay` turns must share ONE single partner (`partnerName`, `partnerGender`, `partnerAccent`, `partnerVoice` invariant across all turns, `partnerVoice` ending in `_{{partnerGender}}`).
- Provide 4 `warmups` (reusing the due SRS chunks below in fresh contexts if available), 8 `listening.dialogue` turns, 3 `listening.quiz` questions, 10 `chunks` (with 2 realistic `examples` each, zero overlap with `existing_phrases`), 4 `shadowing` items (with `<span class="stress">`, `<span class="link-arc">‿</span>`, `<span class="reduced">`, `<span class="pitch">↗↘</span>`), 5 `roleplay` turns, 1 `ielts` Part 2/3 card (`arcSteps` of 4 items + 2 `followUpCards` + 4 `auditItems`), and 3 `consolidation.journalPrompts` (`j1`, `j2`, `j3`).
- Optional `widgets`: include at most 1 declarative widget when pedagogically fitting (`type: "logic_stance_builder"` for debate/thinking topics, or `type: "escalation_ladder"` for social/pragmatics topics).

LEARNER PROFILE:
- Name: {profile.get("learner_name", "Learner")}
- CEFR / Level: {lvl.get("cefr_estimate", "B1+ -> B2")} ({lvl.get("self_assessment", "")})
- Profession: {bg.get("profession", "")}
- Hobbies / Interests: {", ".join(bg.get("hobbies", []))}
- Ultimate Goal: {profile.get("ultimate_goal", "")}
- Daily Split: {sched.get("interactive_lesson_minutes", 40)}m Active + {sched.get("consolidation_review_minutes", 20)}m Review

TODAY'S ASSIGNMENT:
- {topic_line}

DUE SRS CHUNKS FOR MODULE 1 WARM-UP:
{due_text}

PRIORITY WEAK CHUNKS (weave naturally into quiz/dialogue/journal when natural):
{weak_text}

LEARNER'S RECENT PERSONAL SENTENCES:
{sent_text}

PAST TOPICS TO AVOID REPEATING:
{chr(10).join(past_titles) or "- None"}

EXISTING CHUNKS ALREADY LEARNED (do NOT duplicate these as new `chunks`):
{json.dumps(existing_phrases, ensure_ascii=False)}

JSON SCHEMA REFERENCE:
{schema_summary(schema)}
"""


def schema_summary(schema: dict) -> str:
    ielts_props = schema["properties"]["ielts"]["properties"]
    cons_props = schema["properties"]["consolidation"]["properties"]
    widget_props = schema["properties"]["widgets"]["items"]["properties"]
    return json.dumps({
        "required": schema.get("required", []),
        "dialogue_item": schema["properties"]["listening"]["properties"]["dialogue"]["items"]["properties"],
        "quiz_item": schema["properties"]["listening"]["properties"]["quiz"]["items"]["properties"],
        "chunk_item": schema["properties"]["chunks"]["items"]["properties"],
        "shadowing_item": schema["properties"]["shadowing"]["items"]["properties"],
        "roleplay_item": schema["properties"]["roleplay"]["items"]["properties"],
        "ielts_shape": {
            "required": schema["properties"]["ielts"]["required"],
            "followUps": "array of question strings",
            "followUpCards_item": ielts_props["followUpCards"]["items"]["properties"],
            "arcSteps_item": ielts_props["arcSteps"]["items"]["properties"],
            "auditItems_item": ielts_props["auditItems"]["items"]["properties"],
        },
        "consolidation_shape": {
            "journalHeading": "string",
            "journalIntro": "string",
            "journalPrompts_count": 3,
            "journalPrompts_item": cons_props["journalPrompts"]["items"]["properties"],
        },
        "optional_widgets_shape": {
            "logic_stance_builder": {
                "type": "logic_stance_builder",
                "module": "m6",
                "title": "string",
                "subtitle": "string",
                "defaultStance": "key from stances",
                "stances": {"<key>": {"label": "string", "steps": [{"label": "string", "text": "string"}]}},
            },
            "escalation_ladder": {
                "type": "escalation_ladder",
                "module": "m6",
                "title": "string",
                "subtitle": "string",
                "modes": {"warm": [{"stage": "string", "text": "string"}], "stiff": [{"stage": "string", "text": "string"}]},
            },
            "allowed_widget_types": widget_props["type"]["enum"],
        },
    }, indent=2)


def http_json(url: str, headers: dict[str, str], payload: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body[:500]}") from exc


def extract_json_text(raw: str) -> dict:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def call_llm(provider: str, model: str, prompt: str, base_url: str | None) -> str:
    if provider == "gemini":
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise RuntimeError("Missing GEMINI_API_KEY environment variable.")
        chosen = model or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{chosen}:generateContent?key={key}"
        res = http_json(url, {}, {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
        })
        return res["candidates"][0]["content"]["parts"][0]["text"]

    if provider == "openai":
        key = os.environ.get("OPENAI_API_KEY", "ollama")
        chosen = model or "gpt-4.1-mini"
        root_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        url = f"{root_url}/chat/completions"
        res = http_json(url, {"Authorization": f"Bearer {key}"}, {
            "model": chosen,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.7,
        })
        return res["choices"][0]["message"]["content"]

    if provider == "anthropic":
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("Missing ANTHROPIC_API_KEY environment variable.")
        chosen = model or "claude-3-7-sonnet-latest"
        url = "https://api.anthropic.com/v1/messages"
        res = http_json(url, {"x-api-key": key, "anthropic-version": "2023-06-01"}, {
            "model": chosen,
            "max_tokens": 8192,
            "messages": [{"role": "user", "content": prompt}],
        })
        return res["content"][0]["text"]

    raise ValueError(f"Unsupported provider: {provider}")


MALE_PRONOUNS = re.compile(r"\b(he|him|his|himself)\b", re.I)
FEMALE_PRONOUNS = re.compile(r"\b(she|her|hers|herself)\b", re.I)


def quick_validate(lesson: dict, expected_date: str, existing_phrases: list[str] | None = None) -> list[str]:
    errs = []
    if lesson.get("schema") != "oral_lesson_v1":
        errs.append("schema must equal 'oral_lesson_v1'")
    if lesson.get("date") != expected_date:
        errs.append(f"date must equal '{expected_date}'")
    for sec in ("title", "summary", "heroDescription", "goals", "track", "warmups", "listening", "chunks", "shadowing", "roleplay", "ielts", "consolidation"):
        if not lesson.get(sec):
            errs.append(f"missing section '{sec}'")

    listening = lesson.get("listening") or {}
    dlg = listening.get("dialogue") or []
    seen: dict[str, tuple[str | None, str | None, str | None]] = {}
    for i, d in enumerate(dlg):
        g, a, v = d.get("gender"), d.get("accent"), d.get("voice")
        if g not in ("male", "female") or a not in ("en-US", "en-GB") or not str(v).endswith(f"_{g}"):
            errs.append(f"dialogue[{i}] invalid gender/accent/voice: {g}/{a}/{v}")
        s = d.get("speaker")
        if s in seen and seen[s] != (g, a, v):
            errs.append(f"dialogue[{i}] speaker '{s}' drifted voice/gender")
        if s:
            seen[s] = (g, a, v)

    for qi, q in enumerate(listening.get("quiz") or []):
        opts = q.get("opts") or []
        ans = q.get("ans")
        if not isinstance(ans, int) or ans < 0 or ans >= len(opts):
            errs.append(f"listening.quiz[{qi}].ans ({ans}) out of range for opts length {len(opts)}")
        combined = " ".join([q.get("q", ""), *opts, q.get("exp", "")])
        mentioned = [s for s in seen if re.search(rf"\b{re.escape(s)}\b", combined)]
        if len(mentioned) == 1:
            spk = mentioned[0]
            expected_gen = seen[spk][0]
            non_quoted = re.sub(r"'[^']*'|\"[^\"]*\"", " ", combined)
            if expected_gen == "male" and FEMALE_PRONOUNS.search(non_quoted):
                errs.append(f"listening.quiz[{qi}] mentions male '{spk}' but uses female pronoun")
            if expected_gen == "female" and MALE_PRONOUNS.search(non_quoted):
                errs.append(f"listening.quiz[{qi}] mentions female '{spk}' but uses male pronoun")

    existing_norm = {p.strip().lower() for p in (existing_phrases or [])}
    chunks = lesson.get("chunks") or []
    for ci, ch in enumerate(chunks):
        ex = ch.get("examples") or []
        if not isinstance(ex, list) or not ex or not all(isinstance(x, str) and x.strip() for x in ex):
            errs.append(f"chunks[{ci}] must provide non-empty string examples[]")
        phrase = str(ch.get("phrase", "")).strip().lower()
        if phrase and phrase in existing_norm:
            errs.append(f"chunks[{ci}] phrase '{ch.get('phrase')}' duplicates an already-learned chunk")

    rp = lesson.get("roleplay") or []
    rp_sigs = {(r.get("partnerName"), r.get("partnerGender"), r.get("partnerAccent"), r.get("partnerVoice")) for r in rp}
    if len(rp_sigs) != 1:
        errs.append(f"roleplay partner must remain invariant across turns, got {rp_sigs}")
    for i, r in enumerate(rp):
        if not str(r.get("partnerVoice", "")).endswith(f"_{r.get('partnerGender')}") or r.get("partnerAccent") not in ("en-US", "en-GB"):
            errs.append(f"roleplay[{i}] invalid partnerAccent/partnerVoice")

    prompts = (lesson.get("consolidation") or {}).get("journalPrompts") or []
    if len(prompts) != 3:
        errs.append(f"consolidation.journalPrompts must have exactly 3 items (got {len(prompts)})")
    for ji, jp in enumerate(prompts):
        for req_k in ("id", "label", "placeholder"):
            if not jp.get(req_k):
                errs.append(f"consolidation.journalPrompts[{ji}] missing required '{req_k}'")

    return errs


def update_progress_log(progress: dict, lesson: dict, cleared_catchup: str | None) -> None:
    date = lesson["date"]
    progress["total_lessons"] = int(progress.get("total_lessons", 0)) + 1
    if not progress.get("started_date"):
        progress["started_date"] = date
    if cleared_catchup:
        progress["pending_catchup_tracks"] = [
            c for c in (progress.get("pending_catchup_tracks") or []) if c.get("track") != cleared_catchup
        ]
    progress.setdefault("lessons", []).append({
        "day": lesson["day"],
        "date": date,
        "weekday": lesson["weekday"],
        "track": lesson["track"],
        "title": lesson["title"],
        "file": f"lessons/player.html?date={date}",
        "uses_threejs": False,
        "summary": lesson["summary"],
        "chunks": [c["phrase"] for c in lesson.get("chunks", [])],
    })
    dt = datetime.strptime(date, "%Y-%m-%d").date()
    intervals = [1, 1, 1, 1, 3, 3, 3, 3, 7, 7]
    for i, c in enumerate(lesson.get("chunks", [])):
        days_ahead = intervals[i] if i < len(intervals) else 3
        progress.setdefault("srs_chunk_bank", []).append({
            "chunk": c["phrase"],
            "introduced": date,
            "next_review": (dt + timedelta(days=days_ahead)).isoformat(),
            "stage": 1,
        })
    PROGRESS_PATH.write_text(json.dumps(progress, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="BYOK Personalized Daily Lesson Generator")
    parser.add_argument("--provider", choices=["gemini", "openai", "anthropic"], default="gemini")
    parser.add_argument("--model", default="", help="Model override (e.g. gemini-2.5-flash, gpt-4.1-mini)")
    parser.add_argument("--base-url", default=None, help="OpenAI-compatible base URL (OpenRouter, DeepSeek, Ollama)")
    parser.add_argument("--date", default="", help="Target YYYY-MM-DD (defaults to today in learner timezone)")
    parser.add_argument("--track", default=None, help="Override theme track")
    parser.add_argument("--topic", default=None, help="Override specific topic")
    parser.add_argument("--no-audio", action="store_true", help="Skip local Kokoro-82M .m4a audio synthesis")
    parser.add_argument("--from-json", default=None, help="Import a lesson JSON file directly (e.g. pasted from web LLM chat) instead of calling an API")
    parser.add_argument("--dry-run-prompt", action="store_true", help="Print prompt without calling any LLM API")
    args = parser.parse_args()

    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    progress = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    target_date, weekday = today_in_profile(profile)
    if args.date:
        target_date = args.date
        weekday = datetime.strptime(target_date, "%Y-%m-%d").strftime("%A")

    existing_dates = {l["date"] for l in (progress.get("lessons") or [])}
    if target_date in existing_dates and not args.dry_run_prompt:
        print(f"Lesson for {target_date} already exists in plan/progress-log.json. Skipping generation.")
        return

    track, cleared_catchup = pick_track(profile, progress, weekday, args.track)
    prompt = build_prompt(profile, progress, schema, target_date, weekday, track, args.topic)

    if args.dry_run_prompt:
        print(prompt)
        return

    existing_phrases = [c["chunk"] for c in (progress.get("srs_chunk_bank") or [])]
    if args.from_json:
        raw = Path(args.from_json).read_text(encoding="utf-8")
        lesson = extract_json_text(raw)
        if not args.date and lesson.get("date"):
            target_date = lesson["date"]
        if target_date in existing_dates:
            print(f"Lesson for {target_date} already exists in plan/progress-log.json. Skipping generation.")
            return
        errs = quick_validate(lesson, target_date, existing_phrases=existing_phrases)
        if errs:
            raise RuntimeError(f"Imported JSON failed validation: {errs}")
    else:
        print(f"Generating {target_date} ({weekday} · {track}) for {profile.get('learner_name', 'Learner')} via {args.provider} ...")
        raw = call_llm(args.provider, args.model, prompt, args.base_url)
        lesson = extract_json_text(raw)
        errs = quick_validate(lesson, target_date, existing_phrases=existing_phrases)
        if errs:
            print("Validation errors detected on attempt 1, requesting repair:", errs)
            repair_prompt = prompt + "\n\nREPAIR REQUIRED — Fix these exact errors in your JSON and return the corrected JSON only:\n" + "\n".join(f"- {e}" for e in errs)
            lesson = extract_json_text(call_llm(args.provider, args.model, repair_prompt, args.base_url))
            errs = quick_validate(lesson, target_date, existing_phrases=existing_phrases)
            if errs:
                raise RuntimeError(f"Generated lesson failed schema validation after repair: {errs}")

    # Snapshot progress-log.json and track newly created artifacts so any downstream error rolls back cleanly
    progress_backup = PROGRESS_PATH.read_text(encoding="utf-8")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_json = DATA_DIR / f"{target_date}.json"
    out_js = DATA_DIR / f"{target_date}.js"
    audio_dir = ROOT / "lessons" / "audio" / target_date
    audio_dir_preexisted = audio_dir.exists()

    try:
        out_json.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {out_json.relative_to(ROOT)}")

        update_progress_log(progress, lesson, cleared_catchup)

        subprocess.run([sys.executable, str(ROOT / "scripts" / "extract_clips.py"), str(out_json)], check=True)
        if not args.no_audio:
            clips_json = audio_dir / "clips.json"
            uv_cache = ROOT / ".cache" / "uv"
            uv_base = [
                "uv", "run", "--cache-dir", str(uv_cache),
                "--with", "kokoro-onnx", "--with", "soundfile",
                "python3", str(ROOT / "scripts" / "generate_audio.py"), str(clips_json),
            ]
            if uv_cache.exists() and any(uv_cache.iterdir()):
                # Try fast offline uv first, automatically retry online if packages aren't cached yet
                res = subprocess.run([uv_base[0], uv_base[1], "--offline", *uv_base[2:]])
                if res.returncode != 0:
                    print("Offline uv cache miss; retrying online uv run...", flush=True)
                    subprocess.run(uv_base, check=True)
            else:
                subprocess.run(uv_base, check=True)
        else:
            audio_dir.mkdir(parents=True, exist_ok=True)
            (audio_dir / "manifest.js").write_text(
                "window.LESSON_AUDIO_SKIPPED = true;\nwindow.LESSON_AUDIO_MANIFEST = {};\nwindow.LESSON_AUDIO_BY_TEXT = {};\n",
                encoding="utf-8",
            )

        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_dashboard_data.py")], check=True)
        audit_cmd = [sys.executable, str(ROOT / "scripts" / "audit_lessons.py")]
        if args.no_audio:
            audit_cmd.append("--skip-audio-files")
        subprocess.run(audit_cmd, check=True)
        print(f"Done! Open index.html or lessons/player.html?date={target_date}")
    except Exception:
        print("Pipeline error encountered — rolling back partial lesson artifacts and progress-log.json...", file=sys.stderr)
        PROGRESS_PATH.write_text(progress_backup, encoding="utf-8")
        out_json.unlink(missing_ok=True)
        out_js.unlink(missing_ok=True)
        if not audio_dir_preexisted and audio_dir.exists():
            shutil.rmtree(audio_dir, ignore_errors=True)
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_dashboard_data.py")], check=False)
        raise


if __name__ == "__main__":
    main()
