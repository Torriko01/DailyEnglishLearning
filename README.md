# Oral English Studio

An open-source, offline-first (`file://`), JSON-driven **AI Oral English Coach** that turns any learner's profession, hobbies, and speaking goals into tailored daily interactive lessons (`40 min Active Practice + 20 min Global SRS Consolidation`).

## Clone → 3-Minute Quick Start (Make It Yours)

```bash
git clone https://github.com/Torriko01/DailyEnglishLearning.git
cd DailyEnglishLearning

# 1. Create your personal profile + custom 7-day topic rotation (60 seconds)
python3 scripts/init_profile.py --reset-progress

# 2. Generate today's personalized JSON lesson using your own LLM key (Gemini / OpenAI / Anthropic / Ollama)
export GEMINI_API_KEY="your-key"
python3 scripts/generate_lesson.py --provider gemini
# Or skip local neural TTS for ultra-fast browser-TTS preview:
# python3 scripts/generate_lesson.py --provider openai --model gpt-4.1-mini --no-audio

# 3. Open index.html directly in your browser (works 100% offline over file://!)
open index.html
```

## Core Architecture (Data ↔ View Separation)

- **Universal JSON Lesson Engine (`lessons/data/*.json` → `lessons/player.html`)**: Daily content lives in clean, schema-validated JSON (`plan/lesson.schema.json`), compiled into zero-CORS `.js` bundles by `scripts/build_dashboard_data.py`, and rendered by a single shared player (`lessons/player.html?date=YYYY-MM-DD`). Standard lessons require zero HTML/CSS/JS duplication, while bespoke 3D/gamified HTML lessons (`assets/three.min.js`) remain supported seamlessly.
- **Profile-Driven & Storage-Isolated (`plan/learner-profile.json`)**: Learner name, native prompt language, timezone, study split, and 7-day theme rotation all drive the UI dynamically with isolated `localStorage` namespaces per `profile_id`.
- **Offline Studio Neural Audio (`assets/audio-engine.js` & `scripts/generate_audio.py`)**: Synthesizes local Kokoro-82M ONNX voices (`US` + `UK` cast) into `.m4a` (macOS `afconvert` or cross-platform `ffmpeg`, with `.wav` fallback) and clean gender-matched Web Speech fallback.
- **Live Speech Coach (`assets/lesson-core.js`)**: Real-time `Web Speech Recognition` live transcript with inflection-tolerant chunk hit detection, speaking pace (WPM), and long-pause (`>2.5s`) telemetry.
- **Global SRS Review Hub & Coach Feedback Loop (`index.html`)**: Cross-lesson spaced repetition (`Due Today`, `Upcoming +48h`, `Quick Sprint`, `Weak & Starred`), live bookmark/rating sync, and one-click `learner-feedback.json` export back to `scripts/sync_srs_feedback.py`.
- **Automated Quality Gate (`scripts/audit_lessons.py`)**: Validates Python/JS syntax, `oral_lesson_v1` schema integrity, character gender/voice/pronoun consistency, and audio manifests.

## Directory Structure

```text
.
├── index.html                        # Profile-aware dashboard, Global SRS Hub & Coach Sync
├── assets/
│   ├── audio-engine.js               # Studio Neural + US/UK Browser TTS engine
│   ├── lesson-core.css               # Shared theme, layout & declarative widget styles
│   ├── lesson-core.js                # Profile-scoped store, modules & Live Speech Coach
│   └── three.min.js                  # Vendored Three.js r149 UMD for bespoke 3D lessons
├── lessons/
│   ├── player.html                   # Universal JSON lesson renderer (?date=YYYY-MM-DD)
│   ├── data/                         # Canonical lesson JSONs + compiled .js bundles
│   ├── audio/<date>/                 # clips.json & manifest.js tracked (.m4a gitignored)
│   └── *.html                        # Optional bespoke 3D / experimental gamified lessons
├── plan/
│   ├── learner-profile.example.json  # Generic starter profile template
│   ├── learner-profile.json          # Active learner profile & 7-day rotation
│   ├── lesson.schema.json            # Formal JSON Schema (oral_lesson_v1)
│   ├── syllabus.md                   # Pedagogical specification (IELTS + Lexical + CLT)
│   ├── daily-coach-prompt.md         # Agent/coach execution specification
│   ├── progress-log.json             # Lesson catalog & SRS chunk bank source of truth
│   └── dashboard-data.js             # Auto-generated offline bundle for index.html
└── scripts/
    ├── init_profile.py               # Interactive 60s learner onboarding CLI
    ├── generate_lesson.py            # BYOK daily lesson generator (Gemini/OpenAI/Anthropic/Ollama)
    ├── extract_clips.py              # Extract spoken prompts from JSON & bespoke HTML lessons
    ├── generate_audio.py             # Cross-platform Kokoro-82M neural audio synthesizer
    ├── build_dashboard_data.py       # Compile lessons/data/*.js & plan/dashboard-data.js
    ├── sync_srs_feedback.py          # Merge exported learner-feedback.json into progress-log.json
    └── audit_lessons.py              # Automated consistency & schema gate
```

## Useful Commands

```bash
# Regenerate all local neural audio clips on a fresh clone
uv run --cache-dir ".cache/uv" --with kokoro-onnx --with soundfile \
  python3 scripts/generate_audio.py lessons/audio/*/clips.json

# Run full validation (or skip audio binaries before generating .m4a files)
python3 scripts/audit_lessons.py
python3 scripts/audit_lessons.py --skip-audio-files

# Run isolated automated regression tests (schema, fresh clone, BYOK mock, rollback, JS core)
python3 scripts/test_regression.py

# Sync exported SRS progress back to plan/progress-log.json
python3 scripts/sync_srs_feedback.py path/to/learner-feedback.json
```

## Git Commit Convention

Follow [Conventional Commits](https://www.conventionalcommits.org/):
- `feat(lesson): add YYYY-MM-DD topic`
- `feat(engine): ...` / `feat(srs): ...` / `feat(cli): ...`
- `fix(audio): ...` / `chore(repo): ...` / `docs: ...`
