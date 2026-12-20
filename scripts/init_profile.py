#!/usr/bin/env python3
"""
60-second onboarding wizard for Oral English Studio.

Creates a personalized `plan/learner-profile.json` and 7-day weekly rotation tailored to
any user's profession, hobbies, English level, native language, and timezone — then
rebuilds `plan/dashboard-data.js` so `index.html` immediately reflects the new profile.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "plan" / "learner-profile.json"
PROGRESS_PATH = ROOT / "plan" / "progress-log.json"
BUILD_SCRIPT = ROOT / "scripts" / "build_dashboard_data.py"


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").strip().lower()).strip("-")
    return s or "learner"


def split_csv(text: str, default: list[str]) -> list[str]:
    parts = [x.strip() for x in re.split(r"[,，;/]+", text or "") if x.strip()]
    return parts or default


def build_weekly_rotation(profession: str, hobbies: list[str], goal: str) -> list[dict]:
    hobby_str = ", ".join(hobbies[:4]) if hobbies else "travel, films, everyday life"
    return [
        {
            "day": "Monday",
            "track": "Everyday Living",
            "focus": f"Cafes, local errands, transit & spontaneous surprises ({hobbies[0] if hobbies else 'daily life'})",
        },
        {
            "day": "Tuesday",
            "track": "Work & Explaining",
            "focus": f"Explaining {profession} ideas simply with everyday analogies & trade-offs",
        },
        {
            "day": "Wednesday",
            "track": "Social Connection",
            "focus": f"Turning small talk into real friendships over shared interests ({hobby_str})",
        },
        {
            "day": "Thursday",
            "track": "Passions & Storytelling",
            "focus": f"Vivid descriptive stories anchored in {hobby_str}",
        },
        {
            "day": "Friday",
            "track": "Culture & Media",
            "focus": "Discussing films, books, food, and cultural nuances beyond 'it was good'",
        },
        {
            "day": "Saturday",
            "track": "Deep Thinking",
            "focus": f"Structured 2-minute opinions & debate aligned with your goal ({goal[:48]})",
        },
        {
            "day": "Sunday",
            "track": "Weekly Synthesis",
            "focus": "Multi-turn unscripted role-play integrating the week's chunks",
        },
    ]


def prompt_with_default(label: str, default: str) -> str:
    ans = input(f"{label} [{default}]: ").strip()
    return ans or default


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize a personalized learner profile for Oral English Studio.")
    parser.add_argument("--non-interactive", action="store_true", help="Skip prompts and use CLI flags/defaults.")
    parser.add_argument("--name", default="Learner", help="Learner display name")
    parser.add_argument("--profile-id", default="", help="Storage namespace id (auto-slugged from name if omitted)")
    parser.add_argument("--native-language", default="zh-CN", help="Native prompt language code (e.g., zh-CN, ja-JP, es-ES)")
    parser.add_argument("--cefr", default="B1+ to Low B2", help="Current CEFR level estimate")
    parser.add_argument("--timezone", default="UTC", help="IANA timezone (e.g., Asia/Shanghai, America/New_York)")
    parser.add_argument("--time", default="20:00", help="Daily study reminder time (HH:MM)")
    parser.add_argument("--minutes", type=int, default=60, help="Total daily minutes (e.g., 30, 45, 60)")
    parser.add_argument("--profession", default="Software Engineer", help="Your profession or field")
    parser.add_argument("--hobbies", default="Travel, Photography, Movies, Outdoors", help="Comma-separated interests")
    parser.add_argument("--goal", default="Speak fluently and naturally with native & global speakers", help="Primary speaking goal")
    parser.add_argument("--out", default=str(PROFILE_PATH), help="Output profile JSON path")
    parser.add_argument("--reset-progress", action="store_true", help="Also reset plan/progress-log.json to empty Day 0 state")
    args = parser.parse_args()

    if not args.non_interactive:
        print("=== Oral English Studio — 60s Profile Setup ===")
        name = prompt_with_default("Your name", args.name)
        profile_id = prompt_with_default("Profile ID (for browser storage isolation)", args.profile_id or slugify(name))
        native_lang = prompt_with_default("Native hint language (e.g., zh-CN, ja-JP, ko-KR)", args.native_language)
        cefr = prompt_with_default("Current level (e.g., B1, B1+ to Low B2, B2+)", args.cefr)
        tz = prompt_with_default("Your IANA timezone (e.g., Asia/Shanghai, Europe/London)", args.timezone)
        study_time = prompt_with_default("Daily study time (HH:MM)", args.time)
        total_min = int(prompt_with_default("Daily study minutes (30 or 60)", str(args.minutes)))
        profession = prompt_with_default("Your work / major", args.profession)
        hobbies_raw = prompt_with_default("3-5 favorite hobbies (comma-separated)", args.hobbies)
        goal = prompt_with_default("Your #1 English speaking goal", args.goal)
    else:
        name = args.name
        profile_id = args.profile_id or slugify(name)
        native_lang = args.native_language
        cefr = args.cefr
        tz = args.timezone
        study_time = args.time
        total_min = max(15, args.minutes)
        profession = args.profession
        hobbies_raw = args.hobbies
        goal = args.goal

    hobbies = split_csv(hobbies_raw, ["Travel", "Movies", "Everyday Conversation"])
    active_min = max(10, round(total_min * 2 / 3))
    review_min = max(5, total_min - active_min)

    profile = {
        "profile_id": slugify(profile_id),
        "learner_name": name,
        "native_language": native_lang,
        "current_level": {
            "cefr_estimate": cefr,
            "ielts_speaking_estimate": "5.5 - 6.5",
            "self_assessment": f"Tailored for {name} ({profession}); focus on fluent real-time speaking, natural chunks, and clear structure.",
        },
        "ultimate_goal": goal,
        "daily_schedule": {
            "delivery_time": study_time,
            "timezone": tz,
            "total_study_minutes": total_min,
            "interactive_lesson_minutes": active_min,
            "consolidation_review_minutes": review_min,
        },
        "accent_preference": {
            "primary": "General American (en-US)",
            "exposure_mix": ["en-US", "en-GB"],
            "notes": "Prioritize General American for active production while mixing British English in listening dialogues.",
        },
        "background_and_interests": {
            "profession": profession,
            "hobbies": hobbies,
            "aspirations": [goal],
        },
        "deliverable_preferences": {
            "filename_format": "YYYY-MM-DD.json",
            "lessons_dir": "lessons/data",
            "threejs_policy": "Selective and topic-driven; bespoke HTML only when 3D adds real spatial memory value.",
            "interaction_principle": "Every interactive element directly boosts listening comprehension, active recall, or spoken fluency.",
        },
        "pedagogical_focus_weights": {
            "fluency_and_anti_hesitation": 0.25,
            "idiomatic_chunks_and_pragmatics": 0.25,
            "connected_speech_and_listening": 0.25,
            "logical_structuring_and_storytelling": 0.25,
        },
        "weekly_rotation": build_weekly_rotation(profession, hobbies, goal),
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved learner profile -> {out_path}")

    if args.reset_progress:
        # Archive existing sample lessons cleanly so lessons/ and progress-log.json remain in sync on Day 0
        backup_dir = ROOT / ".cache" / "sample-lessons-backup"
        moved = 0
        lessons_dir = ROOT / "lessons"
        data_dir = lessons_dir / "data"
        audio_dir = lessons_dir / "audio"
        if data_dir.exists():
            for p in list(data_dir.glob("*.json")) + list(data_dir.glob("*.js")):
                dest = backup_dir / "data" / p.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(dest))
                moved += 1
        for p in lessons_dir.glob("20*.html"):
            dest = backup_dir / p.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(dest))
            moved += 1
        if audio_dir.exists():
            for p in audio_dir.glob("20*"):
                if p.is_dir():
                    dest = backup_dir / "audio" / p.name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if dest.exists():
                        shutil.rmtree(dest)
                    shutil.move(str(p), str(dest))
                    moved += 1
        if moved:
            print(f"Archived {moved} existing sample lesson artifact(s) -> {backup_dir.relative_to(ROOT)}")

        empty_log = {
            "schema_version": 2,
            "started_date": None,
            "total_lessons": 0,
            "current_phase": f"Phase 1: Fluency Ignition ({cefr})",
            "pending_catchup_tracks": [],
            "learner_telemetry": {
                "last_synced": None,
                "completed_lessons": [],
                "weak_chunks": [],
                "review_sessions": 0,
                "streak_days": 0,
                "recent_personal_sentences": [],
            },
            "lessons": [],
            "srs_chunk_bank": [],
        }
        PROGRESS_PATH.write_text(json.dumps(empty_log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Reset progress log -> {PROGRESS_PATH}")

    if out_path.resolve() == PROFILE_PATH.resolve():
        subprocess.run([sys.executable, str(BUILD_SCRIPT)], check=True)


if __name__ == "__main__":
    main()
