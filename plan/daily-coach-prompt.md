# Daily Oral English Coach — Execution Prompt

Use this specification for every daily lesson delivery inside the project root directory:

1. Sync & Read:
   - If `plan/learner-feedback.json` exists and is newer than `learner_telemetry.last_synced` in `plan/progress-log.json`, run `python3 scripts/sync_srs_feedback.py` first so real SRS ratings (`forgot` / `shaky` / `bookmarked`) and completions are merged.
   - Read:
     - `plan/learner-profile.json`
     - `plan/lesson.schema.json`
     - `plan/syllabus.md`
     - `plan/progress-log.json`
2. Determine today's date (`YYYY-MM-DD`) and weekday in the timezone specified by `plan/learner-profile.json` (`daily_schedule.timezone`).
   - If a lesson for today's date already exists in `plan/progress-log.json`, do NOT overwrite or duplicate it. Instead, send a concise reminder in `native_language` with a clickable link to tonight's ready lesson, today's due SRS count, and a pointer to the Global SRS Review Hub in `index.html`.
3. Plan today's lesson:
   - Check `pending_catchup_tracks` in `plan/progress-log.json`. If a catch-up track is queued, prioritize that track for today's lesson and remove it from `pending_catchup_tracks` once delivered; otherwise match `weekday` to `weekly_rotation` in `plan/learner-profile.json`.
   - Select a fresh, high-value topic tailored to `background_and_interests` and `ultimate_goal` in `plan/learner-profile.json` that has never been used before.
   - Pull up to 4 due SRS review chunks from `srs_chunk_bank` in `plan/progress-log.json`, prioritizing `learner_telemetry.weak_chunks` (`forgot` > `shaky` > `lapses` > `bookmarked`) before regular overdue items.
4. Generate the lesson (JSON-first by default):
   - **Standard & Widget Lessons (default)**: Write `lessons/data/YYYY-MM-DD.json` conforming strictly to `plan/lesson.schema.json` (`schema: "oral_lesson_v1"`). `lessons/player.html?date=YYYY-MM-DD` renders it automatically with `assets/lesson-core.css`, `assets/lesson-core.js`, `assets/audio-engine.js`, Live Speech Coach, and optional declarative `widgets` (`logic_stance_builder`, `escalation_ladder`). Or automate this step via `python3 scripts/generate_lesson.py`.
   - **Bespoke 3D / Experimental Gamified Lessons**: When Three.js (`../assets/three.min.js`) or bespoke game mechanics materially elevate learning, build `lessons/YYYY-MM-DD_English-Topic-Title.html` composing `../assets/lesson-core.css` + `../assets/lesson-core.js` (`initTheme`, `initSessionTimer`, `createStore`, `createMicController`, `mountIelts`, `mountJournalAndMarkdown`).
   - Ensure every `dialogue` entry declares `speaker`, `gender`, `accent` (`"en-US"` | `"en-GB"` only — no AU), `voice` (`"us_male"`, `"us_female"`, `"uk_male"`, `"uk_female"`) and every `roleplay` / `bossTurns` entry declares consistent `partnerName`, `partnerGender`, `partnerAccent`/`accent`, `partnerVoice`.
5. Build audio & verify gate:
   - `python3 scripts/extract_clips.py lessons/data/YYYY-MM-DD.json` (or `.html`)
   - `uv run --offline --cache-dir ".cache/uv" --with kokoro-onnx --with soundfile python3 scripts/generate_audio.py lessons/audio/YYYY-MM-DD/clips.json`
   - Update `plan/progress-log.json` (`total_lessons`, lesson entry pointing to `lessons/player.html?date=YYYY-MM-DD`, new chunks with scheduled review dates, clear delivered `pending_catchup_tracks`).
   - `python3 scripts/build_dashboard_data.py` (compiles `lessons/data/YYYY-MM-DD.js` and updates `plan/dashboard-data.js`)
   - `python3 scripts/audit_lessons.py`
6. Deliver a concise summary in the learner's `native_language` with a clickable link to today's lesson, key chunks preview, due SRS reminder, and tonight's focus tip.
