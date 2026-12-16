# Daily Oral English Coach — Execution Prompt

Use this specification for every daily 20:00 (`Asia/Shanghai`) lesson delivery inside the project root directory:

1. Sync & Read:
   - If `plan/learner-feedback.json` exists and is newer than `learner_telemetry.last_synced` in `plan/progress-log.json`, run `python3 scripts/sync_srs_feedback.py` first so Mason's real SRS ratings (`forgot` / `shaky` / `bookmarked`) and completions are merged.
   - Read:
     - `plan/learner-profile.json`
     - `plan/syllabus.md`
     - `plan/progress-log.json`
2. Determine today's date (`YYYY-MM-DD`) and weekday in `Asia/Shanghai` (Beijing Time).
   - If a lesson for today's date already exists in `plan/progress-log.json`, do NOT overwrite or duplicate it. Instead, send a concise Chinese 20:00 reminder with a clickable link to tonight's ready lesson, today's due SRS count, and a pointer to the Global SRS Review Hub in `index.html`.
3. Plan today's lesson:
   - Check `pending_catchup_tracks` in `plan/progress-log.json`. If a catch-up track is queued (e.g., `Global Living` from missed Monday `2026-12-14`), prioritize that track for today's lesson and remove it from `pending_catchup_tracks` once delivered; otherwise match the weekday to the 7-day rotation in `plan/syllabus.md`.
   - Select a fresh, high-value topic tailored to Mason's profile (rail-transit embedded SWE; photography, travel, movies, cycling, hiking; world travel & global friendships) that has never been used before.
   - Pull up to 4 due SRS review chunks from `srs_chunk_bank` in `plan/progress-log.json`, prioritizing `learner_telemetry.weak_chunks` (`forgot` > `shaky` > `lapses` > `bookmarked`) before regular overdue items. Remind Mason to clear any remaining due chunks in `index.html`'s Global SRS Review Hub.
4. Generate the interactive lesson at:
   - `lessons/YYYY-MM-DD_English-Topic-Title.html`
   - **Shared Architecture Contract (Zero Duplication)**:
     - MUST link `../assets/lesson-core.css` and load `../assets/lesson-core.js` alongside `audio/YYYY-MM-DD/manifest.js` and `../assets/audio-engine.js`.
     - Standard lessons MUST call `LessonCore.initStandard({ lessonDate, topic, warmups, dialogue, quiz, chunks, shadowing, roleplay, auditItems, ... })` instead of duplicating CSS, timer, theme, mic, IELTS, flashcard, or export code.
     - Bespoke/gamified lessons MUST compose `LessonCore.initTheme()`, `LessonCore.initSessionTimer()`, `LessonCore.createStore()`, `LessonCore.createMicController()`, `LessonCore.mountIelts()`, and `LessonCore.mountJournalAndMarkdown()` so dashboard completion & Global SRS Hub sync work automatically.
     - Keep all lesson data declarations (`const LESSON_DATE`, `const WARMUPS`, `const DIALOGUE`, `const QUIZ`, `const CHUNKS`, `const SHADOWING`, `const ROLEPLAY`, `const AUDIT_ITEMS`) cleanly above `// Lesson Bootstrap`.
   - Follow the exact **40-minute Active Session + 20-minute Consolidation Hub** architecture in `plan/syllabus.md`:
     - Module 1: SRS Warm-Up / Flash Recall (5 min)
     - Module 2: Blind Listening & Context Immersion (7 min) — use Three.js (`../assets/three.min.js` r149 UMD) ONLY if 3D meaningfully enhances spatial/contextual memory; never for decoration
     - Module 3: Native Chunk Lab — Chinglish vs. Native (8 min)
     - Module 4: Connected Speech & Shadowing Studio (7 min) — MUST load `audio/YYYY-MM-DD/manifest.js` and `../assets/audio-engine.js` (`OralAudio` neural-first engine) + `MediaRecorder` mic comparison
     - Module 5: 3-Tier Progressive Role-Play (7 min) — Guided / Cues Only / Timed Blind Pressure
     - Module 6: IELTS Part 2/3 Structured Output Drill (6 min) — 1-min Prep + 2-min Speak Timers + 4-pillar self-audit
     - Part B (20 min): Active Flashcard Sprint + 3 Personal Output Sentences (`localStorage`) + One-Click Markdown Study Note Export
   - Every single interaction must directly improve learning efficiency (zero gimmicks).
   - Ensure every `DIALOGUE` entry declares `speaker`, `gender`, `accent` (`"en-US"` | `"en-GB"` only — no AU), `voice` (`"us_male"`, `"us_female"`, `"uk_male"`, `"uk_female"`) and every `ROLEPLAY`/`BOSS_TURNS` entry declares `partnerName`, `partnerGender`, `partnerAccent`/`accent`, `partnerVoice` consistently with quiz pronouns. Topbar `<select id="accentSelect">` should only list `en-US` and `en-GB` (auto-hidden when Studio Neural Audio is active).
   - After creating the lesson HTML, ALWAYS extract, synthesize local Kokoro-82M Neural audio clips (`.m4a`), rebuild dashboard data, and run the automated consistency gate:
     - `python3 scripts/extract_clips.py lessons/YYYY-MM-DD_*.html`
     - `uv run --offline --cache-dir ".cache/uv" --with kokoro-onnx --with soundfile python3 scripts/generate_audio.py lessons/audio/YYYY-MM-DD/clips.json`
     - Update `plan/progress-log.json` (increment `total_lessons`, append lesson record, add new chunks with scheduled review dates, clear delivered `pending_catchup_tracks`).
     - `python3 scripts/build_dashboard_data.py`
     - `python3 scripts/audit_lessons.py`
5. Deliver a concise Chinese coaching summary with a clickable link to today's HTML file, key chunks preview, due SRS reminder, and tonight's focus tip.
