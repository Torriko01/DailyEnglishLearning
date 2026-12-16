# Oral English Coaching Syllabus & Lesson Specification

> **Learner**: Mason (B1+/Low B2 → C1+ Barrier-Free Fluency)  
> **Schedule**: Daily at 20:00 (`Asia/Shanghai`)  
> **Daily Routine**: 40 min Interactive Lesson + 20 min Guided Consolidation & Review  
> **Core Principle**: *High-efficiency, pedagogically meaningful interaction only. Zero decorative fluff.*

---

## 1. Coaching Philosophy & Methodology

This curriculum synthesizes five evidence-based international speaking methodologies:

1. **IELTS Speaking Assessment Framework (4-Pillar Alignment)**
   - **Fluency & Coherence**: Eliminate Chinese-to-English mental translation lag through timed speaking drills, fillers/discourse markers (*"to be fair"*, *"come to think of it"*, *"the way I see it"*), and logical frameworks (PREP, PPF, STAR, Storytelling Arc).
   - **Lexical Resource**: Train high-frequency collocations, phrasal verbs, idioms, and register-shifting (casual hostel chat vs. engineering review).
   - **Grammatical Range & Accuracy**: Practice spoken grammar patterns natively used in speech (hedging, conditionals for hypotheticals, cleft sentences for emphasis, narrative tenses for travel/life stories).
   - **Pronunciation**: Focus on *intelligibility and natural rhythm*—sentence stress, weak forms (schwa `/ə/`), linking, flap-T (General American), and pitch contour rather than robotic word-by-word enunciation.

2. **Lexical Approach (Michael Lewis)**
   - Every lesson centers on **8–12 high-leverage spoken chunks** rather than isolated vocabulary lists.
   - Always include **Textbook/Chinglish vs. Native** side-by-side contrasts with pragmatic notes (tone, warmth, politeness).

3. **Communicative & Task-Based Language Teaching (CLT & TBLT)**
   - Every lesson targets a concrete real-world communication task (e.g., *striking up a genuine conversation on a mountain trail*, *explaining an embedded system bug to a non-technical stakeholder*, *debating why a movie's ending worked*).

4. **Shadowing & Connected Speech Decoding**
   - Break down real-speed native utterances visually (stress markers, linking arcs, reduced forms) with adjustable-speed Studio Neural audio (`en-US` primary + `en-GB` UK mix) and browser microphone **Record & Compare** (`MediaRecorder`).

5. **Spaced Repetition (SRS) + Progressive Scaffolding**
   - Review past chunks at **Day +1, +3, +7, +14** intervals automatically from `plan/progress-log.json`.
   - Scaffold speaking output from **Full Script → Keyword Prompts → Blind Timed Response**.

---

## 2. Seven-Day Topic Rotation Matrix

Topics rotate daily to guarantee broad real-world coverage while weaving in Mason's background (rail-transit embedded engineering) and passions (photography, travel, cinema, cycling, hiking, global friendships):

| Day | Theme Track | Focus & Sample Topics | IELTS & Real-World Alignment |
| :--- | :--- | :--- | :--- |
| **Mon** | **Global Living & Everyday Encounters** | Cafes, street food, hostels, local transit, dealing with unexpected snags, spontaneous small talk with locals | Part 1 Agility + Pragmatics |
| **Tue** | **Tech, Engineering & Clear Explaining** | Explaining rail-transit/embedded concepts simply, debugging trade-offs, design reviews, tech news & AI impact | Precision + Analogies + Part 3 |
| **Wed** | **Social Connection & Cross-Cultural Chat** | Turning small talk into real friendship, humor & banter, active listening, polite disagreement, sharing personal stories | Warmth + Discourse Markers |
| **Thu** | **Outdoors, Travel & Visual Storytelling** | Hiking trail conversations, cycling adventures, describing light/composition in photography, slow travel experiences | Part 2 Descriptive Storytelling |
| **Fri** | **Cinema, Culture & Humanistic Worlds** | Dissecting a film's pacing/theme, local history & architecture, cultural differences, food & music traditions | Nuanced Vocabulary + Critique |
| **Sat** | **Deep Thinking & Structured Expression** | Work-life philosophy, globalization vs. local identity, future of mobility, risk & freedom—structured 2-min speeches & follow-ups | Part 2 Cue Card + Part 3 Debate |
| **Sun** | **Weekly Synthesis & Unscripted Boss Challenge** | Multi-turn realistic scenario combining the week's chunks + SRS rapid-fire recall + self-audit of weekly progress | Full Integration & Fluency Test |

---

## 3. Progression Phases (Spiral Mastery)

- **Phase 1 (Days 1–30): Fluency Ignition & Anti-Hesitation (B1+ → Solid B2)**
  - Build automaticity with core discourse markers, natural reactions, narrative tenses, and everyday/travel/hobby expression. Eliminate long pauses.
- **Phase 2 (Days 31–60): Idiomatic Nuance & Logical Depth (Solid B2 → B2+)**
  - Master hedging, indirect politeness, humor, vivid storytelling, film/culture critique, and clean technical-to-layman explanations.
- **Phase 3 (Days 61–90): Global Native-Like Agility (B2+ → C1)**
  - Spontaneous abstract debate, subtle register shifts, fast multi-accent listening comprehension, irony/metaphor, and extended 3–5 minute unscripted conversation.

---

## 4. Standard 40 + 20 Minute Daily Lesson Architecture

Every delivered HTML file (`lessons/YYYY-MM-DD_English-Topic-Title.html`) MUST be self-contained (zero build step; opens directly via double-click in Chrome/Safari/Edge; CDN only for Three.js when used, with graceful fallback) and strictly organized around the **40-minute active session + 20-minute consolidation protocol**:

### Part A — 40-Minute Active Interactive Lesson

1. **Module 1: Warm-Up & SRS Flash Recall (5 min)**
   - 3–4 rapid active-recall challenges pulling due chunks from `plan/progress-log.json` (on Day 1, use a baseline diagnostic warm-up instead).
   - Interactive mechanic: **Hidden-answer self-test** (see Chinese intent or scenario → speak out loud → reveal native chunk & listen → mark *Got it / Shaky / Forgot*).

2. **Module 2: Context Immersion & Real-Speed Listening (7 min)**
   - A realistic 6–10 turn native dialogue or short monologue set in today's theme.
   - Interactive mechanics:
     - **Blind Listen First** (transcript blurred/hidden by default to genuinely train listening comprehension!) → Comprehension check → Reveal transcript.
     - Studio Neural US + UK character voices (with optional Browser TTS accent override in Voice Studio) + speed control (`0.8x`, `1.0x`, `1.15x`).
     - *(Optional Three.js)*: Only include a compact, purposeful Three.js interactive scene when spatial/visual context directly anchors today's language (e.g., an interactive 3D camera/composition rig for photography vocabulary, a 3D rail/signaling node diagram for engineering explanations, or a 3D walkable street/cafe vignette with clickable situational triggers).

3. **Module 3: Native Chunk Lab — Chinglish vs. Natural (8 min)**
   - 8–10 core spoken chunks/expressions with:
     - *"What learners often say"* vs. *"What natives actually say"*
     - Usage nuance, register tag (`Casual / Conversational / Semi-Formal`), and 2 realistic example sentences.
     - Interactive mechanic: **Active Recall Filter & Upgrade Drill** (click to flip/test yourself, bookmark tricky chunks into today's 20-min review deck).

4. **Module 4: Connected Speech & Shadowing Studio (7 min)**
   - 4–5 high-value sentences extracted from today's context.
   - Visual markup showing **STRESSED** syllables, **linking** (`‿`), **dropped/flapped sounds**, and **intonation arrows** (`↗`, `↘`).
   - Interactive mechanics:
     - Click-to-play sentence or single-phrase loop.
     - **Built-in Microphone Recorder (`MediaRecorder`)** with instant playback so the learner compares their own rhythm/intonation directly against the model.

5. **Module 5: Progressive Scaffolding Role-Play (7 min)**
   - A 5–6 turn interactive conversation simulator with **3 difficulty tiers**:
     - *Tier 1 (Guided)*: Full response model visible.
     - *Tier 2 (Cues Only)*: Only keywords/intent prompts visible—learner constructs the sentence live.
     - *Tier 3 (Real-World Pressure)*: Prompt + 8-second response countdown timer + optional mic recording.

6. **Module 6: Structured Output Drill — IELTS Part 2/3 Style (6 min)**
   - A 2-minute monologue prompt (Cue Card) + 2 deeper follow-up questions.
   - Interactive mechanics:
     - **Logic Framework Scaffold** (e.g., `Hook → Context → Turning Point → Reflection` or `Point → Reason → Example → Contrast`).
     - Built-in **1-min Prep Timer + 2-min Speaking Timer** + Microphone Recording.
     - **4-Pillar Self-Audit Checklist** (Fluency, Native Chunks Used, Grammar Variety, Stress/Intonation).

### Part B — 20-Minute Guided Consolidation & Review Hub (Built into Every Page)

A dedicated bottom tab/section designed specifically for the final **20 minutes**:
- **Minute 40–48 (Active Flashcard Sprint)**: Auto-generated spaced-recall deck of today's chunks (prioritizing any items the learner marked *Shaky* or *Bookmarked*).
- **Minute 48–55 (Personalization & Output Journal)**: Editable scratchpad (persisted in `localStorage`) prompting the learner to write/say **3 personal sentences** connecting today's chunks to their own real life (work, trips, photos, films).
- **Minute 55–60 (One-Click Markdown Study Note Export)**: Exports today's mastered chunks, tricky items, personal sentences, and self-audit score as a clean Markdown summary (copy to clipboard or download `.md`) for long-term retention or feeding back to the coach.

---

## 5. Strict Engineering & UX Guardrails for Automated Generation

Every daily generated lesson MUST satisfy these quality checks:
- **Zero Meaningless Interactions**: Every button, slider, timer, toggle, or 3D canvas must directly serve listening, speaking, active recall, or logical structuring. No confetti spam, no pointless hover gimmicks, no distracting background particle storms.
- **High Readability & Typography**: Clean, calm evening-friendly palette (easy on the eyes at 20:00–21:00; dark/warm-slate or switchable light/dark reading mode), generous line height, clear visual hierarchy.
- **Resilient Studio Audio & Offline 3D**: Load `audio/YYYY-MM-DD/manifest.js` and `../assets/audio-engine.js` (`OralAudio`), synthesize local Kokoro-82M neural `.m4a` clips for every spoken prompt, and display a clean fallback notice if mic permission is denied. When a lesson uses Three.js, ALWAYS load the bundled local `../assets/three.min.js` (r149 UMD) rather than remote r160+ `unpkg` URLs so 3D renders reliably offline and over `file://`.
- **Character, Gender & Audio Consistency Contract**:
  - Every `DIALOGUE` item MUST explicitly declare `speaker`, `gender` (`"male"` | `"female"`), `accent` (`"en-US"` | `"en-GB"`), and `voice` (`"us_male"`, `"us_female"`, `"uk_male"`, `"uk_female"`), with `voice` ending in `_{gender}` and remaining invariant per `speaker`.
  - Every `QUIZ` question, option, and explanation referencing a dialogue character MUST use pronouns matching that character's declared `gender`.
  - Every single-partner `ROLEPLAY` array MUST explicitly declare and maintain ONE invariant `(partnerName, partnerGender, partnerAccent, partnerVoice)` across all turns (never drift accents or genders mid-conversation). Multi-friend `BOSS_TURNS` MUST declare invariant `(partnerName, partnerGender, accent, partnerVoice)` per named friend.
  - Every lesson MUST pass `python3 scripts/audit_lessons.py` with zero errors before delivery.
- **Shared Core & Zero Boilerplate Duplication**: Every lesson MUST link `../assets/lesson-core.css` and load `../assets/lesson-core.js` (`LessonCore.initStandard(...)` for standard lessons, or composable `LessonCore` primitives for bespoke/gamified lessons). Inline `<style>` and `<script>` inside each lesson HTML should contain ONLY lesson-specific data and bespoke widgets.
- **State Persistence & Unified Dashboard Sync**: Save progress, bookmarks, ratings, and personal notes in `localStorage` keyed by lesson date (`oral_english_YYYY-MM-DD`) via `LessonCore.createStore(...)`, which automatically syncs lesson completion, module progress (`oral_english_lesson_progress_v1`), theme (`oral_english_theme_v1`), and chunk bookmarks/ratings (`oral_english_srs_v1`) with `index.html`.
- **Synchronized Workspace Updates**: After generating `lessons/YYYY-MM-DD_Topic.html`, ALWAYS update:
  1. `plan/progress-log.json` (append lesson metadata, delivered chunks with next SRS review dates, topic track, and summary; clear any delivered `pending_catchup_tracks`).
  2. Run `python3 scripts/build_dashboard_data.py` to regenerate `plan/dashboard-data.js` (single source of truth for `index.html`'s lesson list and Global SRS Review Hub over `file://`).
  3. Run `python3 scripts/audit_lessons.py` and confirm 0 errors.
