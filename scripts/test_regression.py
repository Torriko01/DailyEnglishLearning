#!/usr/bin/env python3
"""
Automated regression test suite for Oral English Studio.

All filesystem mutations run inside isolated temporary copies (never modifying the live workspace):
  1. Deep schema audit on live lessons + negative gate tests (missing label, OOB quiz.ans,
     en-AU drift, flipped quiz pronoun, unexpected typo property MUST fail audit_lessons.py).
  2. Fresh-clone Day 0 simulation (`init_profile.py --reset-progress` archives sample lessons
     and `audit_lessons.py` passes cleanly on 0 lessons).
  3. Full `generate_lesson.py --from-json --no-audio` hermetic offline E2E
     (testing `followUpCards` -> `ielts_q_*` extraction, `logic_stance_builder` widget, and audit pass)
     + rollback test on downstream audit/validation failure (`progress-log.json` untouched).
  4. `sync_srs_feedback.py` anti-regression test (unreviewed/stale snapshot must NOT clobber higher SRS stage)
     + positive merge path verifying newer feedback advances stage and telemetry.
  5. Node.js core unit tests: non-Mason profile isolation (`profileId="alex"`, `activeMinutes=20`),
     `initSessionTimer` reading profile minutes, `initTheme` isolation from legacy Mason keys,
     `createStore` isolation (`setCompleted`, `syncChunkBookmark`, `syncChunkFlashcard`),
     `sanitizeInlineHtml` stripping XSS payloads (including unquoted handlers & `javascript:`),
     and 54/54 fuzzy chunk self-match.
  6. `generate_lesson.py` LLM adapter unit tests (Gemini / OpenAI-compatible / Anthropic, missing key,
     HTTP 429 error) via in-process `urllib.request.urlopen` mock + 2-attempt auto-repair loop E2E.
  7. `generate_audio.py` cross-platform `encode_audio()` branches (macOS `afconvert` -> `ffmpeg` -> `.wav`)
     and idempotent `process_clips_file()` caching with mocked `soundfile` and `kokoro_onnx`.
  8. Node.js `assets/audio-engine.js` regression tests: `refreshVoices()` empty-voices no-recursion check,
     no `en-AU` options/pools, Studio manifest `Audio` playback, and `speechSynthesis` fallback.
"""
from __future__ import annotations

import email.message
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def copy_sandbox_workspace(dest: Path) -> None:
    """Copy minimal workspace files (excluding .cache and .git) into an isolated temp directory."""
    for folder in ("assets", "plan", "scripts", "lessons"):
        src = ROOT / folder
        shutil.copytree(
            src,
            dest / folder,
            ignore=shutil.ignore_patterns(".cache", ".git", "*.pyc", "__pycache__"),
        )
    shutil.copy2(ROOT / "index.html", dest / "index.html")


def make_valid_mock_lesson(date_str: str = "2026-12-20") -> dict:
    base = json.loads((ROOT / "lessons" / "data" / "2026-12-12.json").read_text(encoding="utf-8"))
    base["date"] = date_str
    base["day"] = 99
    base["track"] = "Everyday Living"
    base["title"] = "Mock Everyday Coffee Chat"
    # Guarantee completely distinct chunk phrases so duplicate check passes
    for idx, ch in enumerate(base["chunks"]):
        ch["phrase"] = f"mock unique chunk {idx + 1}"
    return base


class RegressionSuite(unittest.TestCase):
    def test_01_live_audit_passes_and_negative_gates_fail(self) -> None:
        # Live workspace passes strict and skip-audio audits
        res = subprocess.run([sys.executable, str(ROOT / "scripts" / "audit_lessons.py")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

        res_skip = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "audit_lessons.py"), "--skip-audio-files"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_skip.returncode, 0, res_skip.stderr + res_skip.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            copy_sandbox_workspace(ws)
            target_json = ws / "lessons" / "data" / "2026-12-11.json"

            # A. Missing schema-required `label` on journalPrompts[0] -> must fail
            data = json.loads(target_json.read_text(encoding="utf-8"))
            bad = json.loads(json.dumps(data))
            del bad["consolidation"]["journalPrompts"][0]["label"]
            target_json.write_text(json.dumps(bad), encoding="utf-8")
            r1 = subprocess.run([sys.executable, str(ws / "scripts" / "audit_lessons.py")], capture_output=True, text=True)
            self.assertNotEqual(r1.returncode, 0)
            self.assertIn("missing required field 'label'", r1.stdout + r1.stderr)

            # B. Out-of-bounds quiz.ans -> must fail
            bad = json.loads(json.dumps(data))
            bad["listening"]["quiz"][0]["ans"] = 9
            target_json.write_text(json.dumps(bad), encoding="utf-8")
            r2 = subprocess.run([sys.executable, str(ws / "scripts" / "audit_lessons.py")], capture_output=True, text=True)
            self.assertNotEqual(r2.returncode, 0)
            self.assertIn("out of range", r2.stdout + r2.stderr)

            # C. Legacy en-AU accent -> must fail
            bad = json.loads(json.dumps(data))
            bad["listening"]["dialogue"][0]["accent"] = "en-AU"
            bad["listening"]["dialogue"][0]["voice"] = "au_female"
            target_json.write_text(json.dumps(bad), encoding="utf-8")
            r3 = subprocess.run([sys.executable, str(ws / "scripts" / "audit_lessons.py")], capture_output=True, text=True)
            self.assertNotEqual(r3.returncode, 0)
            self.assertIn("en-AU", r3.stdout + r3.stderr)

            # D. Pronoun gender mismatch in single-character quiz[2] (Maya = female) -> must fail
            bad = json.loads(json.dumps(data))
            bad["listening"]["quiz"][2]["q"] = "3. What does Maya usually expect when he hears a film has huge buzz?"
            bad["listening"]["quiz"][2]["opts"] = ["He expects it to be overhyped.", "He always goes blind."]
            bad["listening"]["quiz"][2]["ans"] = 0
            bad["listening"]["quiz"][2]["exp"] = "Maya said he expects buzzworthy movies to lose steam."
            target_json.write_text(json.dumps(bad), encoding="utf-8")
            r4 = subprocess.run([sys.executable, str(ws / "scripts" / "audit_lessons.py")], capture_output=True, text=True)
            self.assertNotEqual(r4.returncode, 0)
            self.assertIn("male pronoun", r4.stdout + r4.stderr)

            # E. Unexpected typo property in schema-validated object -> must fail
            bad = json.loads(json.dumps(data))
            bad["ielts"]["followUpCard"] = []
            target_json.write_text(json.dumps(bad), encoding="utf-8")
            r5 = subprocess.run([sys.executable, str(ws / "scripts" / "audit_lessons.py")], capture_output=True, text=True)
            self.assertNotEqual(r5.returncode, 0)
            self.assertIn("unexpected property 'followUpCard'", r5.stdout + r5.stderr)

    def test_02_fresh_clone_reset_progress_day_zero_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            copy_sandbox_workspace(ws)
            res = subprocess.run(
                [
                    sys.executable,
                    str(ws / "scripts" / "init_profile.py"),
                    "--non-interactive",
                    "--name", "Alex",
                    "--timezone", "America/New_York",
                    "--minutes", "30",
                    "--profession", "Product Designer",
                    "--hobbies", "Coffee, Running",
                    "--reset-progress",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("Archived", res.stdout)

            audit = subprocess.run(
                [sys.executable, str(ws / "scripts" / "audit_lessons.py")],
                capture_output=True,
                text=True,
            )
            self.assertEqual(audit.returncode, 0, audit.stderr + audit.stdout)
            self.assertIn("0 JSON lessons + 0 bespoke HTML lessons", audit.stdout)

            # Ensure backup actually exists in .cache/sample-lessons-backup
            self.assertTrue((ws / ".cache" / "sample-lessons-backup" / "data" / "2026-12-11.json").exists())

    def test_03_generate_lesson_no_audio_e2e_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            copy_sandbox_workspace(ws)
            target_date = "2026-12-28"
            mock_in = Path(tmp) / "mock_good.json"
            mock_in.write_text(json.dumps(make_valid_mock_lesson(target_date)), encoding="utf-8")

            # 1. Successful E2E --no-audio generation via --from-json (hermetic offline)
            res = subprocess.run(
                [
                    sys.executable,
                    str(ws / "scripts" / "generate_lesson.py"),
                    "--from-json", str(mock_in),
                    "--date", target_date,
                    "--no-audio",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            clips = json.loads((ws / "lessons" / "audio" / target_date / "clips.json").read_text(encoding="utf-8"))["clips"]
            ielts_clips = [c for c in clips if c["id"].startswith("ielts_q_")]
            self.assertEqual(len(ielts_clips), 2, "Part 3 followUpCards must produce ielts_q_* clips")
            self.assertTrue((ws / "lessons" / "data" / f"{target_date}.js").exists())

            # 2. Rollback test: pass JSON that clears quick_validate but fails deep audit_lessons (title length < 4)
            bad_date = "2026-12-29"
            bad_lesson = make_valid_mock_lesson(bad_date)
            bad_lesson["title"] = "Abc"
            bad_in = Path(tmp) / "mock_bad.json"
            bad_in.write_text(json.dumps(bad_lesson), encoding="utf-8")
            before_prog = (ws / "plan" / "progress-log.json").read_text(encoding="utf-8")

            res_fail = subprocess.run(
                [
                    sys.executable,
                    str(ws / "scripts" / "generate_lesson.py"),
                    "--from-json", str(bad_in),
                    "--date", bad_date,
                    "--no-audio",
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_fail.returncode, 0)
            after_prog = (ws / "plan" / "progress-log.json").read_text(encoding="utf-8")
            self.assertEqual(before_prog, after_prog, "progress-log.json must roll back cleanly on failure")
            self.assertFalse((ws / "lessons" / "data" / f"{bad_date}.json").exists())

    def test_04_sync_srs_feedback_prevents_stale_regression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            copy_sandbox_workspace(ws)
            prog_path = ws / "plan" / "progress-log.json"
            prog = json.loads(prog_path.read_text(encoding="utf-8"))
            target_item = prog["srs_chunk_bank"][0]
            target_item["stage"] = 4
            target_item["next_review"] = "2026-12-30"
            target_item["last_rating"] = "got"
            target_item["last_reviewed"] = "2026-12-16T10:00:00Z"
            target_item["reviews"] = 3
            prog_path.write_text(json.dumps(prog, indent=2), encoding="utf-8")

            stale_feedback = {
                "schema": "oral_english_feedback_v1",
                "exportedAt": "2026-12-16T12:00:00Z",
                "completedLessons": [],
                "reviewSessions": 0,
                "streakDays": 0,
                "recentPersonalSentences": [],
                "chunks": [
                    {
                        "chunk": target_item["chunk"],
                        "stage": 1,
                        "nextReview": "2026-12-17",
                        "lastRating": None,
                        "lastReviewed": None,
                        "lapses": 0,
                        "reviews": 0,
                        "bookmarked": True,
                    }
                ],
            }
            res = subprocess.run(
                [sys.executable, str(ws / "scripts" / "sync_srs_feedback.py"), "--stdin"],
                input=json.dumps(stale_feedback),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            updated = json.loads(prog_path.read_text(encoding="utf-8"))["srs_chunk_bank"][0]
            self.assertEqual(updated["stage"], 4)
            self.assertEqual(updated["next_review"], "2026-12-30")
            self.assertEqual(updated["last_rating"], "got")
            self.assertTrue(updated["bookmarked"])

            # Positive merge path: newer feedback must advance SRS stage and telemetry
            newer_feedback = {
                "schema": "oral_english_feedback_v1",
                "exportedAt": "2026-12-18T12:30:00Z",
                "completedLessons": ["2026-12-11"],
                "reviewSessions": 2,
                "streakDays": 3,
                "recentPersonalSentences": [],
                "chunks": [
                    {
                        "chunk": target_item["chunk"],
                        "stage": 5,
                        "nextReview": "2027-01-17",
                        "lastRating": "got",
                        "lastReviewed": "2026-12-18T12:00:00Z",
                        "lapses": 0,
                        "reviews": 4,
                        "bookmarked": True,
                    }
                ],
            }
            res_new = subprocess.run(
                [sys.executable, str(ws / "scripts" / "sync_srs_feedback.py"), "--stdin"],
                input=json.dumps(newer_feedback),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_new.returncode, 0, res_new.stderr + res_new.stdout)
            after_prog = json.loads(prog_path.read_text(encoding="utf-8"))
            updated2 = after_prog["srs_chunk_bank"][0]
            self.assertEqual(updated2["stage"], 5)
            self.assertEqual(updated2["next_review"], "2027-01-17")
            self.assertEqual(updated2["last_rating"], "got")
            tel = after_prog["learner_telemetry"]
            self.assertIn("2026-12-11", tel["completed_lessons"])
            self.assertEqual(tel["review_sessions"], 2)
            self.assertEqual(tel["streak_days"], 3)

    def test_05_lesson_core_js_isolation_timer_xss_and_matcher(self) -> None:
        node_script = r"""
const fs = require("fs"), vm = require("vm");

function makeStorage() {
  const m = new Map();
  return {
    _map: m,
    getItem: k => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v))
  };
}

// 1. Test non-Mason profile isolation + 20-min timer (30-min total split: 20m active + 10m review)
const ls = makeStorage();
const domAttrs = {};
const phaseEl = { textContent: "" };
const clockEl = { textContent: "" };
const toggleBtn = { textContent: "Start", addEventListener() {} };
const themeBtn = { textContent: "Light", addEventListener() {} };

const doc = {
  documentElement: { setAttribute: (k, v) => (domAttrs[k] = v), getAttribute: k => domAttrs[k] || "dark" },
  getElementById(id) {
    if (id === "sessionPhaseLabel") return phaseEl;
    if (id === "sessionClock") return clockEl;
    if (id === "sessionToggleBtn") return toggleBtn;
    if (id === "themeBtn") return themeBtn;
    return null;
  },
  querySelectorAll() { return []; },
  querySelector() { return null; }
};

const ctx = {
  window: {
    ORAL_STUDIO_DATA: {
      profile: { profileId: "alex", learnerName: "Alex", timezone: "America/New_York", activeMinutes: 20, reviewMinutes: 10 }
    }
  },
  document: doc,
  localStorage: ls,
  Intl, Date, Math, Set, Map, Array, Object, Number, String, Boolean, RegExp, JSON, Error,
  setInterval: () => 1, clearInterval() {}
};
vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
const LC = ctx.window.LessonCore;

if (LC.storagePrefix() !== "oral_english_alex_") {
  throw new Error("Expected oral_english_alex_, got " + LC.storagePrefix());
}

LC.initTheme();
if (ls.getItem("oral_english_lesson_theme") !== null || ls.getItem("oral_english_dashboard_theme_v1") !== null) {
  throw new Error("Non-Mason profile polluted legacy Mason theme keys!");
}
if (ls.getItem("oral_english_alex_theme_v1") !== "dark") {
  throw new Error("Expected isolated alex theme key to be written");
}

const timer = LC.initSessionTimer();
if (phaseEl.textContent !== "20m Active" || clockEl.textContent !== "20:00") {
  throw new Error(`Timer failed to pick up profile 20m: phase=${phaseEl.textContent}, clock=${clockEl.textContent}`);
}

const xss = LC.sanitizeInlineHtml('<mark>hit</mark><script>alert(1)</script><img src=x onerror="evil()"><img src=y onerror=evil()><a href="javascript:alert(1)">link</a><em>safe</em>');
if (xss.includes("<script") || /onerror\s*=/i.test(xss) || /javascript\s*:/i.test(xss)) {
  throw new Error("sanitizeInlineHtml leaked unsafe payload: " + xss);
}

// 1b. Test createStore isolation under profileId="alex"
const store = LC.createStore("2026-12-20", {});
store.setCompleted(true);
store.syncChunkBookmark("c1", "mock phrase", true);
store.syncChunkFlashcard("c1", "mock phrase", "mastered");
for (const legacyKey of ["oral_english_dashboard_completed_v1", "oral_english_lesson_progress_v1", "oral_english_srs_v1", "oral_english_2026-12-20"]) {
  if (ls.getItem(legacyKey) !== null) {
    throw new Error("Non-Mason store polluted legacy Mason key: " + legacyKey);
  }
}
if (JSON.parse(ls.getItem("oral_english_alex_dashboard_completed_v1") || "{}")["2026-12-20"] !== true) {
  throw new Error("Expected alex completed map to record 2026-12-20");
}
const alexSrs = JSON.parse(ls.getItem("oral_english_alex_srs_v1") || "{}");
const alexRec = alexSrs.chunks && alexSrs.chunks["2026-12-20::c1"];
if (!alexRec || alexRec.bookmarked !== true || alexRec.lastRating !== "got" || alexRec.stage < 2) {
  throw new Error("Expected alex SRS record to capture bookmark and mastered rating");
}

// 2. Test 54/54 fuzzy chunk self-match against dashboard-data.js
const dCtx = { window: {} };
vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), dCtx);
let hits = 0;
for (const item of dCtx.window.ORAL_STUDIO_DATA.srsBank) {
  const combined = (item.examples || []).map(e => e.text).join(" ");
  if (LC.matchChunksInText(combined, [item.chunk]).length === 1) hits++;
}
if (hits !== dCtx.window.ORAL_STUDIO_DATA.srsBank.length) {
  throw new Error(`Chunk self-match regression: ${hits}/${dCtx.window.ORAL_STUDIO_DATA.srsBank.length}`);
}
console.log("JS unit checks OK: profile isolation, store isolation, 20m timer, XSS sanitizer, and", hits, "chunk matches.");
"""
        res = subprocess.run(
            ["node", "-e", node_script, str(ROOT / "assets" / "lesson-core.js"), str(ROOT / "plan" / "dashboard-data.js")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

    def _load_script_module(self, name: str, rel_path: str):
        spec = importlib.util.spec_from_file_location(name, str(ROOT / rel_path))
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_06_generate_lesson_llm_adapters_and_repair_loop(self) -> None:
        gl = self._load_script_module("generate_lesson_test", "scripts/generate_lesson.py")

        captured: list[tuple[str, dict[str, str], dict]] = []

        class DummyResp:
            def __init__(self, body_dict: dict) -> None:
                self._raw = json.dumps(body_dict).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self) -> bytes:
                return self._raw

        def fake_urlopen(req, timeout=120):
            headers = {k.lower(): v for k, v in req.header_items()}
            payload = json.loads(req.data.decode("utf-8"))
            captured.append((req.full_url, headers, payload))
            if "generativelanguage.googleapis.com" in req.full_url:
                return DummyResp({"candidates": [{"content": {"parts": [{"text": '```json\n{"ok": "gemini"}\n```'}]}}]})
            if req.full_url.endswith("/chat/completions"):
                return DummyResp({"choices": [{"message": {"content": '{"ok": "openai"}'}}]})
            if "api.anthropic.com" in req.full_url:
                return DummyResp({"content": [{"text": '{"ok": "anthropic"}'}]})
            raise AssertionError(f"Unexpected URL: {req.full_url}")

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "g-test", "OPENAI_API_KEY": "o-test", "ANTHROPIC_API_KEY": "a-test"}, clear=False):
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                g_raw = gl.call_llm("gemini", "gemini-2.5-flash", "hello", None)
                self.assertEqual(gl.extract_json_text(g_raw), {"ok": "gemini"})
                self.assertIn(":generateContent", captured[-1][0])
                self.assertEqual(captured[-1][2]["generationConfig"]["responseMimeType"], "application/json")

                o_raw = gl.call_llm("openai", "qwen2.5:14b", "hello", "http://localhost:11434/v1")
                self.assertEqual(gl.extract_json_text(o_raw), {"ok": "openai"})
                self.assertEqual(captured[-1][0], "http://localhost:11434/v1/chat/completions")
                self.assertEqual(captured[-1][1].get("authorization"), "Bearer o-test")

                a_raw = gl.call_llm("anthropic", "claude-3-7-sonnet-latest", "hello", None)
                self.assertEqual(gl.extract_json_text(a_raw), {"ok": "anthropic"})
                self.assertEqual(captured[-1][1].get("x-api-key"), "a-test")
                self.assertIn("anthropic-version", captured[-1][1])

        # Error paths: missing GEMINI_API_KEY & HTTP 429
        env_no_gem = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
        with mock.patch.dict(os.environ, env_no_gem, clear=True):
            with self.assertRaises(RuntimeError) as ctx_key:
                gl.call_llm("gemini", "", "hello", None)
            self.assertIn("GEMINI_API_KEY", str(ctx_key.exception))

        def fake_429(req, timeout=120):
            raise urllib.error.HTTPError(
                req.full_url,
                429,
                "Too Many Requests",
                email.message.Message(),
                io.BytesIO(b'{"error":"rate limited"}'),
            )

        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "o-test"}, clear=False):
            with mock.patch("urllib.request.urlopen", side_effect=fake_429):
                with self.assertRaises(RuntimeError) as ctx_429:
                    gl.call_llm("openai", "gpt-4.1-mini", "hello", None)
                self.assertIn("HTTP 429", str(ctx_429.exception))

        # 2-attempt auto-repair loop E2E in an isolated temp sandbox
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            copy_sandbox_workspace(ws)
            target_date = "2026-12-30"
            bad_lesson = make_valid_mock_lesson(target_date)
            bad_lesson["listening"]["dialogue"][0]["accent"] = "en-AU"
            bad_lesson["listening"]["dialogue"][0]["voice"] = "au_female"
            good_lesson = make_valid_mock_lesson(target_date)

            prompts_seen: list[str] = []

            def fake_call_llm(provider, model, prompt, base_url):
                prompts_seen.append(prompt)
                return json.dumps(bad_lesson if len(prompts_seen) == 1 else good_lesson)

            with (
                mock.patch.object(gl, "ROOT", ws),
                mock.patch.object(gl, "PROFILE_PATH", ws / "plan" / "learner-profile.json"),
                mock.patch.object(gl, "PROGRESS_PATH", ws / "plan" / "progress-log.json"),
                mock.patch.object(gl, "SCHEMA_PATH", ws / "plan" / "lesson.schema.json"),
                mock.patch.object(gl, "DATA_DIR", ws / "lessons" / "data"),
                mock.patch.object(gl, "call_llm", side_effect=fake_call_llm),
                mock.patch.object(sys, "argv", ["generate_lesson.py", "--provider", "openai", "--date", target_date, "--no-audio"]),
            ):
                gl.main()

            self.assertEqual(len(prompts_seen), 2)
            self.assertIn("REPAIR REQUIRED", prompts_seen[1])
            audit = subprocess.run(
                [sys.executable, str(ws / "scripts" / "audit_lessons.py"), "--skip-audio-files"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(audit.returncode, 0, audit.stderr + audit.stdout)

    def test_07_generate_audio_cross_platform_fallbacks(self) -> None:
        class FakeSf:
            @staticmethod
            def write(path, samples, sr):
                Path(path).write_bytes(b"RIFF" + b"\x00" * 2044)

        class FakeKokoro:
            def __init__(self, *args, **kwargs):
                self.calls = 0

            def create(self, text, voice="am_michael", speed=1.0, lang="en-us"):
                self.calls += 1
                return [0.0] * 16, 24000

        fake_kokoro_mod = type("kokoro_onnx", (), {"Kokoro": FakeKokoro})
        with mock.patch.dict(sys.modules, {"soundfile": FakeSf, "kokoro_onnx": fake_kokoro_mod}):
            ga = self._load_script_module("generate_audio_test", "scripts/generate_audio.py")

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            wav_in = tdir / "src.wav"
            wav_in.write_bytes(b"RIFF" + b"\x00" * 2044)

            # Branch A: Darwin + /usr/bin/afconvert
            out_a = tdir / "darwin"
            out_a.mkdir()
            orig_exists = Path.exists
            cmds_a: list[list[str]] = []

            def fake_run_a(cmd, **kwargs):
                cmds_a.append(list(cmd))
                Path(cmd[-1]).write_bytes(b"M4A" * 500)
                return subprocess.CompletedProcess(cmd, 0)

            with (
                mock.patch.object(ga.platform, "system", return_value="Darwin"),
                mock.patch.object(Path, "exists", lambda p: True if str(p) == "/usr/bin/afconvert" else orig_exists(p)),
                mock.patch.object(ga.subprocess, "run", side_effect=fake_run_a),
            ):
                p_a, name_a = ga.encode_audio(wav_in, out_a, "d1")
            self.assertEqual(name_a, "d1.m4a")
            self.assertTrue(p_a.exists())
            self.assertEqual(cmds_a[0][0], "/usr/bin/afconvert")

            # Branch B: Linux + ffmpeg
            out_b = tdir / "linux_ffmpeg"
            out_b.mkdir()
            cmds_b: list[list[str]] = []

            def fake_run_b(cmd, **kwargs):
                cmds_b.append(list(cmd))
                Path(cmd[-1]).write_bytes(b"M4A" * 500)
                return subprocess.CompletedProcess(cmd, 0)

            with (
                mock.patch.object(ga.platform, "system", return_value="Linux"),
                mock.patch.object(ga.shutil, "which", return_value="/usr/bin/ffmpeg"),
                mock.patch.object(ga.subprocess, "run", side_effect=fake_run_b),
            ):
                p_b, name_b = ga.encode_audio(wav_in, out_b, "d1")
            self.assertEqual(name_b, "d1.m4a")
            self.assertTrue(p_b.exists())
            self.assertEqual(cmds_b[0][0], "/usr/bin/ffmpeg")

            # Branch C: Linux without ffmpeg -> pure .wav fallback
            out_c = tdir / "2026-12-31"
            out_c.mkdir()
            clips_json = out_c / "clips.json"
            clips_json.write_text(
                json.dumps({"clips": [{"id": "d1", "text": "Hello from offline fallback.", "voice": "us_male"}]}),
                encoding="utf-8",
            )
            fake_k = FakeKokoro()
            with (
                mock.patch.object(ga.platform, "system", return_value="Linux"),
                mock.patch.object(ga.shutil, "which", return_value=None),
            ):
                ga.process_clips_file(fake_k, clips_json)
                self.assertEqual(fake_k.calls, 1)
                self.assertTrue((out_c / "d1.wav").exists())
                manifest_text = (out_c / "manifest.js").read_text(encoding="utf-8")
                self.assertIn("audio/2026-12-31/d1.wav", manifest_text)
                self.assertIn("LESSON_AUDIO_BY_TEXT", manifest_text)

                # Idempotent second run reuses cached .wav without re-invoking Kokoro
                ga.process_clips_file(fake_k, clips_json)
                self.assertEqual(fake_k.calls, 1)

    def test_08_audio_engine_recursion_and_fallback_node(self) -> None:
        node_script = r"""
const fs = require("fs"), vm = require("vm");

function runAudioHarness({ manifest, skipped, audioPlayMode }) {
  const synthCalls = [];
  const audioCreated = [];
  const lsMap = new Map();
  const docListeners = {};
  const ctx = {
    window: {
      LESSON_AUDIO_MANIFEST: manifest,
      LESSON_AUDIO_BY_TEXT: {},
      LESSON_AUDIO_SKIPPED: Boolean(skipped),
      speechSynthesis: {
        getVoices: () => [],
        cancel() {},
        speak(u) { synthCalls.push(u); },
        onvoiceschanged: null
      }
    },
    SpeechSynthesisUtterance: class {
      constructor(t) { this.text = t; }
    },
    Audio: class {
      constructor(src) {
        this.src = src;
        this.listeners = {};
        audioCreated.push(this);
      }
      addEventListener(ev, fn) { this.listeners[ev] = fn; }
      pause() {}
      play() {
        if (audioPlayMode === "fail") {
          return Promise.reject(new Error("decode error"));
        }
        if (this.listeners.ended) this.listeners.ended();
        return Promise.resolve();
      }
    },
    document: {
      readyState: "complete",
      getElementById() { return null; },
      querySelector() { return null; },
      querySelectorAll() { return []; },
      addEventListener(ev, fn) { docListeners[ev] = fn; },
      createElement() { return { style: {}, addEventListener() {}, querySelector() { return null; }, querySelectorAll() { return []; } }; }
    },
    localStorage: {
      getItem: k => lsMap.has(k) ? lsMap.get(k) : null,
      setItem: (k, v) => lsMap.set(k, String(v))
    },
    setTimeout, clearTimeout, Promise, Object, Array, String, Number, Boolean, RegExp, JSON, Math, Error
  };
  vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
  return { ctx, synthCalls, audioCreated };
}

// 1. Empty voices refresh must NOT recurse / throw RangeError
const h1 = runAudioHarness({ manifest: { d1: "audio/test/d1.m4a" }, skipped: false, audioPlayMode: "ok" });
const voices = h1.ctx.window.OralAudio.refreshVoices();
if (!Array.isArray(voices) || voices.length !== 0) {
  throw new Error("Expected empty voices array without recursion");
}

// 2. Studio manifest plays via Audio when available
let endedOk = false;
h1.ctx.window.OralAudio.speak({ clipId: "d1", text: "Hello there", lang: "en-US", onEnd: () => { endedOk = true; } });
if (h1.audioCreated.length !== 1 || h1.audioCreated[0].src !== "audio/test/d1.m4a" || !endedOk || h1.synthCalls.length !== 0) {
  throw new Error("Expected Audio playback via LESSON_AUDIO_MANIFEST");
}

// 3. No en-AU in active voice selection or manifest UI options
const srcText = fs.readFileSync(process.argv[1], "utf8");
if (/value\s*=\s*["']en-AU["']|au_male|au_female/.test(srcText)) {
  throw new Error("Unexpected legacy AU voice reference in audio-engine.js");
}

// 4. Skipped audio / empty manifest falls back directly to speechSynthesis.speak()
const h2 = runAudioHarness({ manifest: {}, skipped: true, audioPlayMode: "ok" });
h2.ctx.window.OralAudio.speak({ clipId: "d1", text: "Fallback line", lang: "en-US" });
if (h2.audioCreated.length !== 0 || h2.synthCalls.length !== 1 || h2.synthCalls[0].text !== "Fallback line") {
  throw new Error("Expected speechSynthesis fallback when manifest is empty / skipped");
}

// 5. Audio playback failure falls back to speechSynthesis.speak()
const h3 = runAudioHarness({ manifest: { d1: "audio/test/missing.m4a" }, skipped: false, audioPlayMode: "fail" });
h3.ctx.window.OralAudio.speak({ clipId: "d1", text: "Recover via TTS", lang: "en-GB" });
setTimeout(() => {
  if (h3.audioCreated.length !== 1 || h3.synthCalls.length !== 1 || h3.synthCalls[0].text !== "Recover via TTS") {
    console.error("Expected speechSynthesis fallback after Audio.play() rejection", h3.audioCreated.length, h3.synthCalls.length);
    process.exit(1);
  }
  console.log("audio-engine.js checks OK: no recursion, no AU options, manifest Audio, skipped & error TTS fallbacks.");
}, 25);
"""
        res = subprocess.run(
            ["node", "-e", node_script, str(ROOT / "assets" / "audio-engine.js")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
