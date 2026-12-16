# Oral English Studio

An offline-first (`file://`), interactive oral English coaching system tailored for daily **40 min Active Practice + 20 min Consolidation & Global SRS Review**.

## Core Features

- **Offline Daily Hub (`index.html`)**: Searchable lesson catalog, bidirectional progress sync via `localStorage`, and a **Global SRS Review Hub** (`Due Today`, `Upcoming +48h`, `Quick Sprint`, `Weak & Starred`) with one-click coach feedback export.
- **Shared Lesson Architecture (`assets/lesson-core.css` & `assets/lesson-core.js`)**: Zero-build, `file://`-compatible engine powering Blind Listening, Native Chunk Labs, Prosody Shadowing with `MediaRecorder` comparison, 3-Tier Progressive Role-Play, IELTS Part 2/3 timed drills, Flashcard Sprints, and Markdown note exports.
- **Studio Neural Audio (`assets/audio-engine.js`)**: Local Kokoro-82M ONNX speech synthesis (`US` + `UK` cast) converted to `.m4a` clips with gender-matched Web Speech fallback.
- **Live Speech Coach**: Optional browser `Web Speech Recognition` live transcript with fuzzy inflection-tolerant chunk hit detection, speaking pace (WPM), and long-pause (`>2.5s`) tracking.
- **Selective 3D Spatial Context (`assets/three.min.js`)**: Bundled Three.js r149 UMD used purposefully when 3D anchors vocabulary and spatial storytelling (e.g., rail-transit control loops and alpine lighting labs).
- **Automated Quality Gate (`scripts/audit_lessons.py`)**: Validates JS syntax, character voice/gender/pronoun consistency, zero legacy AU voice drift, and dashboard data integrity.

## Directory Structure

```text
.
├── index.html                  # Fluency dashboard, Global SRS Review Hub & Coach Sync
├── assets/
│   ├── audio-engine.js         # Neural-first audio playback + Voice Studio modal
│   ├── lesson-core.css         # Shared styling & light/dark themes
│   ├── lesson-core.js          # Shared lesson engine & Web Speech Live Coach
│   └── three.min.js            # Vendored Three.js r149 UMD for offline 3D scenes
├── lessons/
│   ├── YYYY-MM-DD_Topic.html   # Daily self-contained interactive lessons
│   └── audio/<date>/           # clips.json & manifest.js tracked (.m4a gitignored)
├── plan/
│   ├── learner-profile.json    # Learner goals, interests & focus weights
│   ├── syllabus.md             # 7-day rotation & 40+20 lesson spec
│   ├── daily-coach-prompt.md   # Daily generation checklist
│   ├── progress-log.json       # Lesson & SRS chunk bank source of truth
│   └── dashboard-data.js       # Auto-generated offline bundle for index.html
└── scripts/
    ├── extract_clips.py        # Extract spoken prompts into clips.json
    ├── generate_audio.py       # Local Kokoro-82M ONNX -> .m4a + manifest.js
    ├── build_dashboard_data.py # Build plan/dashboard-data.js from progress-log.json
    ├── sync_srs_feedback.py    # Merge exported learner-feedback.json into progress-log.json
    └── audit_lessons.py        # Automated consistency & audio gate
```

## Quick Start

1. **Open the Hub**: Double-click `index.html` in Chrome, Edge, or Safari (works directly over `file://`).
2. **Regenerate Local Neural Audio (on a fresh clone)**:
   Requires Python `uv` and macOS `afconvert` (or adapt `wav_to_m4a` in `scripts/generate_audio.py` for `ffmpeg`). First run downloads Kokoro-82M weights into `.cache/kokoro/` (~120 MB); subsequent runs work 100% offline:
   ```bash
   uv run --cache-dir ".cache/uv" --with kokoro-onnx --with soundfile \
     python3 scripts/generate_audio.py lessons/audio/*/clips.json
   ```
3. **Verify Consistency Gate**:
   ```bash
   python3 scripts/audit_lessons.py                     # Full check (including .m4a binaries)
   python3 scripts/audit_lessons.py --skip-audio-files  # Fresh clone check before audio synthesis
   ```
4. **Sync Learner Progress Back to Coach**:
   Export `learner-feedback.json` from `index.html` into `plan/learner-feedback.json`, then run:
   ```bash
   python3 scripts/sync_srs_feedback.py
   ```

## Git Commit Convention

Follow [Conventional Commits](https://www.conventionalcommits.org/):
- `feat(lesson): add YYYY-MM-DD topic`
- `feat(srs): ...` / `feat(core): ...`
- `fix(audio): ...` / `chore(repo): ...` / `docs: ...`
