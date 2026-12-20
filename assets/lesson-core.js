/**
 * Oral English Studio — Shared Lesson Core Engine (v1)
 *
 * Eliminates repetitive boilerplate across daily lessons while unifying:
 *   - Theme sync (`oral_english_theme_v1`) between dashboard and lessons
 *   - Real-time lesson completion & module progress sync to index.html
 *   - Live bookmark, warmup & flashcard rating sync to Global SRS Hub (`oral_english_srs_v1`)
 *   - Reusable composable module controllers (Standard 1-call bootstrap OR bespoke composition)
 */
(function () {
  function getProfile() {
    const p = window.ORAL_STUDIO_PROFILE || (window.ORAL_STUDIO_DATA && window.ORAL_STUDIO_DATA.profile) || {};
    return p && typeof p === "object" ? p : {};
  }

  function storagePrefix() {
    const pid = String(getProfile().profileId || "").trim();
    if (!pid || pid === "mason") return "oral_english_";
    return "oral_english_" + pid + "_";
  }

  function keys() {
    const pfx = storagePrefix();
    return {
      THEME_KEY: pfx + "theme_v1",
      LEGACY_THEME_KEYS: ["oral_english_dashboard_theme_v1", "oral_english_lesson_theme"],
      COMPLETED_KEY: pfx + "dashboard_completed_v1",
      PROGRESS_KEY: pfx + "lesson_progress_v1",
      SRS_KEY: pfx + "srs_v1"
    };
  }

  const STAGE_INTERVALS = { 1: 1, 2: 3, 3: 7, 4: 14, 5: 30 };

  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function saveJson(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch {}
  }

  function getTodayYmd() {
    try {
      const tz = getProfile().timezone || Intl.DateTimeFormat().resolvedOptions().timeZone;
      return new Intl.DateTimeFormat("en-CA", {
        ...(tz ? { timeZone: tz } : {}),
        year: "numeric",
        month: "2-digit",
        day: "2-digit"
      }).format(new Date());
    } catch {
      return new Date().toISOString().slice(0, 10);
    }
  }

  function addDaysYmd(ymd, days) {
    const [y, m, d] = ymd.split("-").map(Number);
    return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
  }

  function fmtClock(sec) {
    const s = Math.max(0, Math.floor(sec));
    return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
  }

  function escAttr(str) {
    return String(str || "").replace(/&/g, "&amp;").replace(/"/g, "&quot;");
  }

  // Safe inline HTML sanitizer (for rich instructional markup from external JSONs / BYOK LLMs)
  const SAFE_INLINE_TAGS = new Set(["EM", "STRONG", "MARK", "CODE", "SPAN", "S", "BR", "B", "I", "U"]);
  function sanitizeInlineHtml(raw) {
    const str = String(raw || "");
    if (!str) return "";
    if (typeof document === "undefined" || !document.createElement) {
      return str
        .replace(/<script[\s\S]*?<\/script>/gi, "")
        .replace(/\son\w+\s*=\s*(?:(['"])[\s\S]*?\1|[^\s>]+)/gi, "")
        .replace(/javascript\s*:/gi, "");
    }
    const tpl = document.createElement("template");
    tpl.innerHTML = str;
    const walk = (node) => {
      const children = Array.from(node.childNodes || []);
      for (const child of children) {
        if (child.nodeType === 3) continue; // text node
        if (child.nodeType !== 1) {
          child.remove();
          continue;
        }
        const tag = child.tagName ? child.tagName.toUpperCase() : "";
        if (!SAFE_INLINE_TAGS.has(tag)) {
          if (tag === "SCRIPT" || tag === "STYLE" || tag === "IFRAME" || tag === "OBJECT" || tag === "EMBED" || tag === "SVG") {
            child.remove();
          } else {
            // Unwrap disallowed container tags while keeping safe inner text/children
            walk(child);
            const frag = document.createDocumentFragment();
            while (child.firstChild) frag.appendChild(child.firstChild);
            node.replaceChild(frag, child);
          }
          continue;
        }
        for (const attr of Array.from(child.attributes || [])) {
          const aname = attr.name.toLowerCase();
          if (aname === "class" && /^[a-z0-9_\-\s]+$/i.test(attr.value || "")) continue;
          child.removeAttribute(attr.name);
        }
        walk(child);
      }
    };
    walk(tpl.content);
    return tpl.innerHTML;
  }

  function accentShort(code) {
    if (!code) return "US";
    const c = String(code).toUpperCase();
    if (c.includes("GB")) return "UK";
    return "US";
  }

  // Fuzzy Spoken-English Chunk Matcher + Fluency Telemetry (Web Speech Coach)
  const VERB_INFLECTIONS = {
    go: "(?:go|goes|went|going|gone)",
    hit: "(?:hit|hits|hitting)",
    stick: "(?:stick|sticks|stuck|sticking)",
    lose: "(?:lose|loses|lost|losing)",
    take: "(?:take|takes|took|taking|taken)",
    make: "(?:make|makes|made|making)",
    break: "(?:break|breaks|broke|breaking|broken)",
    burn: "(?:burn|burns|burned|burnt|burning)",
    catch: "(?:catch|catches|caught|catching)",
    keep: "(?:keep|keeps|kept|keeping)",
    grab: "(?:grab|grabs|grabbed|grabbing)",
    pick: "(?:pick|picks|picked|picking)",
    play: "(?:play|plays|played|playing)",
    pull: "(?:pull|pulls|pulled|pulling)",
    soak: "(?:soak|soaks|soaked|soaking)",
    tick: "(?:tick|ticks|ticked|ticking)",
    check: "(?:check|checks|checked|checking)",
    boil: "(?:boil|boils|boiled|boiling)",
    err: "(?:err|errs|erred|erring)",
    walk: "(?:walk|walks|walked|walking)",
    scratch: "(?:scratch|scratches|scratched|scratching)",
    frame: "(?:frame|frames|framed|framing)",
    draw: "(?:draw|draws|drew|drawing|drawn)",
    push: "(?:push|pushes|pushed|pushing)",
    pace: "(?:pace|paces|paced|pacing)",
    turn: "(?:turn|turns|turned|turning)",
    roll: "(?:roll|rolls|rolled|rolling)",
    feel: "(?:feel|feels|felt|feeling)",
    hear: "(?:hear|hears|heard|hearing)",
    tag: "(?:tag|tags|tagged|tagging)",
    live: "(?:live|lives|lived|living)",
    get: "(?:get|gets|got|gotten|getting)",
    give: "(?:give|gives|gave|given|giving)",
    think: "(?:think|thinks|thought|thinking)",
    come: "(?:come|comes|came|coming)",
    remind: "(?:remind|reminds|reminded|reminding)",
    bring: "(?:bring|brings|brought|bringing)",
    stay: "(?:stay|stays|stayed|staying)"
  };

  function escapeRegex(str) {
    return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function buildChunkPatterns(chunkLabel) {
    // Strip trailing SRS notes or parenthetical guidance like "(Day 2 SRS!)" or "(between X and Y)"
    const cleaned = String(chunkLabel || "")
      .replace(/\([^)]*\)/g, " ")
      .replace(/\.{2,}/g, " ")
      .replace(/[?!.,;:—–]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (!cleaned) return [];

    const variants = cleaned
      .split("/")
      .map(v => v.trim().replace(/^(?:be|to)\s+/i, "").trim())
      .filter(v => v.length >= 3);

    const regexes = [];
    variants.forEach(variant => {
      const tokens = variant.toLowerCase().split(/\s+/).filter(Boolean);
      if (!tokens.length) return;
      const parts = tokens.map(tok => {
        if (tok === "someone's" || tok === "someones" || tok === "your" || tok === "my") {
          return "(?:my|your|his|her|their|our|someone'?s|[a-z]+'?s)";
        }
        if (tok === "someone") {
          return "(?:me|you|him|her|them|us|someone|people|[a-z]+)";
        }
        if (tok === "yourself" || tok === "myself") {
          return "(?:myself|yourself|himself|herself|ourselves|themselves)";
        }
        if (VERB_INFLECTIONS[tok]) return VERB_INFLECTIONS[tok];
        // Allow hyphenated words like fail-safe or slow burn to match with space or hyphen
        if (tok.includes("-")) {
          return tok.split("-").map(escapeRegex).join("[\\s\\-]+");
        }
        return escapeRegex(tok);
      });
      try {
        regexes.push(new RegExp("\\b" + parts.join("[\\s,;\\-–—]+") + "\\b", "i"));
      } catch {}
    });
    return regexes;
  }

  function matchChunksInText(transcript, targetChunks) {
    const text = String(transcript || "").replace(/[’']/g, "'").trim();
    if (!text || !Array.isArray(targetChunks)) return [];
    const hits = [];
    targetChunks.forEach(label => {
      const patterns = buildChunkPatterns(label);
      if (patterns.some(re => re.test(text))) hits.push(label);
    });
    return hits;
  }

  function analyzeSpeech(transcript, elapsedSec, longPauses) {
    const words = String(transcript || "").trim().split(/\s+/).filter(Boolean).length;
    const sec = Math.max(0, Number(elapsedSec || 0));
    const wpm = sec >= 3 && words > 0 ? Math.round((words / sec) * 60) : 0;
    let paceLabel = "Speak aloud...";
    let paceTier = "";
    if (words >= 4 && wpm > 0) {
      if (wpm < 95) { paceLabel = "Building Pace"; paceTier = "warn"; }
      else if (wpm <= 165) { paceLabel = "Natural Flow"; paceTier = "good"; }
      else { paceLabel = "Fast Pace"; paceTier = ""; }
    }
    return {
      words,
      wpm,
      elapsedSec: Math.round(sec),
      longPauses: Number(longPauses || 0),
      paceLabel,
      paceTier
    };
  }

  function getSpeechRecognitionCtor() {
    return window.SpeechRecognition || window.webkitSpeechRecognition || null;
  }

  function createSpeechCoach(opts) {
    const cfg = opts || {};
    const Ctor = getSpeechRecognitionCtor();
    let rec = null;
    let listening = false;
    let manualStop = false;
    let startTs = 0;
    let lastSpeechTs = 0;
    let finalText = "";
    let interimText = "";
    let longPauses = 0;
    let elapsedTimer = null;
    const firedHits = new Set();
    let targets = Array.isArray(cfg.targetChunks) ? [...cfg.targetChunks] : [];

    function emit(extraStatus) {
      const fullText = [finalText, interimText].filter(Boolean).join(" ").trim();
      const elapsedSec = startTs ? (Date.now() - startTs) / 1000 : 0;
      const stats = analyzeSpeech(fullText, elapsedSec, longPauses);
      const hits = matchChunksInText(fullText, targets);
      hits.forEach(h => {
        if (!firedHits.has(h)) {
          firedHits.add(h);
          if (typeof cfg.onChunkHit === "function") cfg.onChunkHit(h);
        }
      });
      if (typeof cfg.onUpdate === "function") {
        cfg.onUpdate({
          finalText,
          interimText,
          fullText,
          hits,
          targets,
          stats,
          listening,
          status: extraStatus || null
        });
      }
    }

    function friendlyError(code) {
      if (code === "not-allowed" || code === "service-not-allowed") {
        return "Mic/Speech permission blocked — you can still record audio or type/use macOS Dictation (Fn Fn) below.";
      }
      if (code === "network") {
        return "Browser speech recognition needs an internet connection — offline fallback: use macOS Dictation (Fn Fn) or manual chunk tap.";
      }
      if (code === "audio-capture") {
        return "No microphone detected — manual check & typing still work.";
      }
      if (code === "no-speech") {
        return "No speech detected yet — speak clearly near your mic.";
      }
      return "Live speech recognition paused (" + code + ") — manual mode stays active.";
    }

    function start(newTargets) {
      if (Array.isArray(newTargets)) targets = [...newTargets];
      if (!Ctor) {
        if (typeof cfg.onError === "function") {
          cfg.onError("Web Speech Recognition is unavailable in this browser — use Chrome/Edge/Safari, or type/use macOS Dictation (Fn Fn) below.");
        }
        return false;
      }
      stop();
      manualStop = false;
      finalText = "";
      interimText = "";
      longPauses = 0;
      firedHits.clear();
      startTs = Date.now();
      lastSpeechTs = startTs;

      rec = new Ctor();
      rec.lang = cfg.lang || "en-US";
      rec.continuous = true;
      rec.interimResults = true;
      rec.maxAlternatives = 1;

      rec.onstart = () => {
        listening = true;
        emit("Listening live — speak naturally...");
      };

      rec.onresult = (ev) => {
        const now = Date.now();
        if (lastSpeechTs && now - lastSpeechTs >= 2500 && (finalText || interimText)) {
          longPauses++;
        }
        lastSpeechTs = now;

        let fin = finalText;
        let inter = "";
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const t = (ev.results[i][0] && ev.results[i][0].transcript) || "";
          if (ev.results[i].isFinal) fin = (fin + " " + t).trim();
          else inter += t;
        }
        finalText = fin;
        interimText = inter.trim();
        emit();
      };

      rec.onerror = (ev) => {
        if (ev.error === "no-speech" && !manualStop) {
          emit(friendlyError("no-speech"));
          return;
        }
        listening = false;
        if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null; }
        if (typeof cfg.onError === "function") cfg.onError(friendlyError(ev.error || "error"));
        emit(friendlyError(ev.error || "error"));
      };

      rec.onend = () => {
        if (!manualStop && listening) {
          // Auto-restart for continuous 2-minute monologues when browser ends a silence segment
          try { rec.start(); return; } catch {}
        }
        listening = false;
        if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null; }
        emit("Live check paused.");
      };

      try {
        rec.start();
        listening = true;
        elapsedTimer = setInterval(() => {
          if (listening) emit();
        }, 1000);
        emit("Starting live speech check...");
        return true;
      } catch (err) {
        listening = false;
        if (typeof cfg.onError === "function") cfg.onError(friendlyError(err.message || "start-failed"));
        return false;
      }
    }

    function stop() {
      manualStop = true;
      listening = false;
      if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null; }
      if (rec) {
        try { rec.stop(); } catch {}
        rec = null;
      }
      emit("Stopped.");
    }

    function evaluateManualText(text, customSec) {
      finalText = String(text || "");
      interimText = "";
      if (!startTs) startTs = Date.now() - (customSec ? customSec * 1000 : 15000);
      emit("Checked from transcript.");
    }

    return {
      supported: Boolean(Ctor),
      isListening: () => listening,
      setTargets(arr) { targets = Array.isArray(arr) ? [...arr] : []; },
      start,
      stop,
      evaluateManualText,
      getSnapshot() {
        const fullText = [finalText, interimText].filter(Boolean).join(" ").trim();
        const elapsedSec = startTs ? (Date.now() - startTs) / 1000 : 0;
        return {
          fullText,
          hits: matchChunksInText(fullText, targets),
          stats: analyzeSpeech(fullText, elapsedSec, longPauses)
        };
      }
    };
  }

  // Reusable UI renderer for any Live Speech Coach panel (Role-Play, Boss Fight, IELTS)
  function mountSpeechCoachBox(mountEl, opts) {
    if (!mountEl) return null;
    const cfg = opts || {};
    const targets = Array.isArray(cfg.targetChunks) ? cfg.targetChunks : [];
    const showAllChips = cfg.showAllChips !== false;

    mountEl.innerHTML = `
      <div class="speech-coach-box" data-sc-box>
        <div class="speech-metrics">
          <span class="speech-metric-pill" data-sc-wpm>Pace: <strong>-- WPM</strong></span>
          <span class="speech-metric-pill" data-sc-pauses>Pauses (&gt;2.5s): <strong>0</strong></span>
          <span class="speech-metric-pill" data-sc-hits>Chunks Hit: <strong>0 / ${targets.length}</strong></span>
        </div>
        ${showAllChips && targets.length ? `
          <div class="speech-hits" data-sc-chips>
            ${targets.map(t => `<span class="speech-hit-chip" data-chip="${escAttr(t)}">${t}</span>`).join("")}
          </div>` : `<div class="speech-hits" data-sc-chips></div>`}
        <textarea class="speech-transcript" data-sc-text placeholder="${cfg.placeholder || "Click Live Check and speak aloud — or type / use macOS Dictation (Fn Fn) to auto-detect target chunks..."}"></textarea>
        <div class="speech-status" data-sc-status>${getSpeechRecognitionCtor() ? "Ready: Live Web Speech Recognition available (en-US)." : "Offline/Browser fallback: type or use macOS Dictation (Fn Fn) here for instant chunk checking."}</div>
      </div>`;

    const box = mountEl.querySelector("[data-sc-box]");
    const wpmEl = mountEl.querySelector("[data-sc-wpm]");
    const pauseEl = mountEl.querySelector("[data-sc-pauses]");
    const hitsEl = mountEl.querySelector("[data-sc-hits]");
    const chipsEl = mountEl.querySelector("[data-sc-chips]");
    const textEl = mountEl.querySelector("[data-sc-text]");
    const statusEl = mountEl.querySelector("[data-sc-status]");

    function renderSnapshot(snap) {
      box.classList.toggle("listening", Boolean(snap.listening));
      const st = snap.stats || { words: 0, wpm: 0, longPauses: 0, paceLabel: "", paceTier: "" };
      wpmEl.className = "speech-metric-pill " + (st.paceTier || "");
      wpmEl.innerHTML = st.wpm > 0
        ? `Pace: <strong>${st.wpm} WPM</strong> (${st.paceLabel})`
        : `Words: <strong>${st.words}</strong>`;

      pauseEl.className = "speech-metric-pill " + (st.longPauses >= 3 ? "warn" : st.words >= 8 && st.longPauses === 0 ? "good" : "");
      pauseEl.innerHTML = `Pauses (&gt;2.5s): <strong>${st.longPauses}</strong>`;

      const hitSet = new Set(snap.hits || []);
      hitsEl.className = "speech-metric-pill " + (hitSet.size > 0 ? "good" : "");
      hitsEl.innerHTML = `Chunks Hit: <strong>${hitSet.size} / ${targets.length}</strong>`;

      if (showAllChips) {
        chipsEl.querySelectorAll("[data-chip]").forEach(ch => {
          const hit = hitSet.has(ch.dataset.chip);
          ch.classList.toggle("hit", hit);
          ch.textContent = (hit ? "✓ " : "") + ch.dataset.chip;
        });
      } else {
        chipsEl.innerHTML = hitSet.size
          ? [...hitSet].map(h => `<span class="speech-hit-chip hit">✓ ${h}</span>`).join("")
          : `<span class="speech-hit-chip">Speak any lesson chunk aloud to light it up here</span>`;
      }

      if (document.activeElement !== textEl && typeof snap.fullText === "string") {
        textEl.value = snap.fullText;
      }
      if (snap.status) statusEl.textContent = snap.status;
      if (typeof cfg.onSnapshot === "function") cfg.onSnapshot(snap);
    }

    const coach = createSpeechCoach({
      targetChunks: targets,
      onChunkHit: cfg.onChunkHit,
      onUpdate: renderSnapshot,
      onError(msg) { statusEl.textContent = msg; }
    });

    textEl.addEventListener("input", () => {
      if (!coach.isListening()) {
        coach.evaluateManualText(textEl.value);
      }
    });

    return {
      coach,
      toggle(btnEl) {
        if (coach.isListening()) {
          coach.stop();
          if (btnEl) {
            btnEl.classList.remove("recording");
            btnEl.textContent = btnEl.dataset.idleLabel || "🎙 Live Check";
          }
          return false;
        }
        if (btnEl && !btnEl.dataset.idleLabel) btnEl.dataset.idleLabel = btnEl.textContent;
        const ok = coach.start(targets);
        if (btnEl && ok) {
          btnEl.classList.add("recording");
          btnEl.textContent = "■ Stop Live";
        }
        return ok;
      },
      stop(btnEl) {
        coach.stop();
        if (btnEl) {
          btnEl.classList.remove("recording");
          btnEl.textContent = btnEl.dataset.idleLabel || "🎙 Live Check";
        }
      },
      getSnapshot: () => coach.getSnapshot()
    };
  }

  function stopAudio() {
    if (window.OralAudio) window.OralAudio.stop();
  }

  function speakText(text, overrideLang, onEnd) {
    if (window.OralAudio) window.OralAudio.speak(text, overrideLang, onEnd);
  }

  // Unified Theme Controller (strictly isolated for non-Mason profiles)
  function initTheme(btnId, labels) {
    const { THEME_KEY, LEGACY_THEME_KEYS } = keys();
    const isLegacyMason = storagePrefix() === "oral_english_";
    const btn = document.getElementById(btnId || "themeBtn");
    const lightLbl = (labels && labels.light) || "Light";
    const darkLbl = (labels && labels.dark) || "Dark";

    function readSaved() {
      try {
        const direct = localStorage.getItem(THEME_KEY);
        if (direct) return direct;
        if (isLegacyMason) {
          for (const k of LEGACY_THEME_KEYS) {
            const v = localStorage.getItem(k);
            if (v) return v;
          }
        }
      } catch {}
      return "dark";
    }

    function apply(theme) {
      document.documentElement.setAttribute("data-theme", theme);
      if (btn) btn.textContent = theme === "light" ? darkLbl : lightLbl;
      try {
        localStorage.setItem(THEME_KEY, theme);
        if (isLegacyMason) {
          LEGACY_THEME_KEYS.forEach(k => localStorage.setItem(k, theme));
        }
      } catch {}
    }

    apply(readSaved());
    if (btn) {
      btn.addEventListener("click", () => {
        apply(document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light");
      });
    }
    return { apply };
  }

  // Profile-aware Active + Review Session Timer
  function initSessionTimer(opts) {
    const cfg = opts || {};
    const profile = getProfile();
    const activeMin = Number(cfg.activeMinutes || profile.activeMinutes || 40);
    const reviewMin = Number(cfg.reviewMinutes || profile.reviewMinutes || 20);
    const toggleBtn = document.getElementById(cfg.toggleId || "sessionToggleBtn");
    const clockEl = document.getElementById(cfg.clockId || "sessionClock");
    const phaseEl = document.getElementById(cfg.phaseId || "sessionPhaseLabel");
    if (!toggleBtn || !clockEl || !phaseEl) return null;

    let running = false;
    let phase = "active";
    let seconds = Math.max(60, Math.round(activeMin * 60));
    let interval = null;

    phaseEl.textContent = `${activeMin}m Active`;
    clockEl.textContent = fmtClock(seconds);

    toggleBtn.addEventListener("click", () => {
      if (running) {
        clearInterval(interval);
        running = false;
        toggleBtn.textContent = "Resume";
        return;
      }
      running = true;
      toggleBtn.textContent = "Pause";
      interval = setInterval(() => {
        if (seconds > 0) {
          seconds--;
          clockEl.textContent = fmtClock(seconds);
        } else if (phase === "active") {
          phase = "review";
          seconds = Math.max(60, Math.round(reviewMin * 60));
          phaseEl.textContent = `${reviewMin}m Review`;
          clockEl.textContent = fmtClock(seconds);
        } else {
          clearInterval(interval);
          running = false;
          phaseEl.textContent = `${activeMin + reviewMin}m Complete!`;
          toggleBtn.textContent = "Done";
        }
      }, 1000);
    });

    return {
      stop() {
        if (interval) clearInterval(interval);
        running = false;
      },
      getActiveMinutes: () => activeMin,
      getReviewMinutes: () => reviewMin
    };
  }

  // Unified Persistent State + Real-time Dashboard Progress & Global SRS Sync
  function createStore(lessonDate, defaults, opts) {
    const pfx = storagePrefix();
    const { COMPLETED_KEY, PROGRESS_KEY, SRS_KEY } = keys();
    const storageKey = pfx + lessonDate;
    const cfg = opts || {};
    const saved = loadJson(storageKey, {});
    const state = Object.assign(
      {
        doneModules: {},
        warmupRatings: {},
        bookmarks: {},
        fcStatus: {},
        audit: {},
        prepNotes: "",
        journal: { j1: "", j2: "", j3: "" }
      },
      defaults || {},
      saved
    );

    const listeners = [];

    function syncDashboardProgress() {
      const navCount = document.querySelectorAll(".nav-tab").length || cfg.totalModules || 7;
      const doneCount = Object.values(state.doneModules || {}).filter(Boolean).length;
      const completedMap = loadJson(COMPLETED_KEY, {});
      const progressMap = loadJson(PROGRESS_KEY, {});

      // Auto-complete when all active modules (e.g., 6 of 7 tabs or 5 of 6 stages) are checked off,
      // unless the user explicitly toggled it back to unread.
      const autoReady = doneCount >= Math.max(1, navCount - 1);
      if (typeof state.manualCompleted === "boolean") {
        completedMap[lessonDate] = state.manualCompleted;
      } else if (autoReady) {
        completedMap[lessonDate] = true;
      }

      progressMap[lessonDate] = {
        doneCount,
        totalModules: navCount,
        completed: Boolean(completedMap[lessonDate]),
        updatedAt: new Date().toISOString()
      };

      saveJson(COMPLETED_KEY, completedMap);
      saveJson(PROGRESS_KEY, progressMap);
    }

    function updateGlobalSrsRecord(chunkId, chunkPhrase, updater) {
      const srs = loadJson(SRS_KEY, null);
      if (!srs || !srs.chunks) {
        // Initialize a minimal store so lesson signals are captured even before opening index.html
        const init = {
          version: 1,
          chunks: {},
          reviewSessions: 0,
          lastSessionDate: null,
          streakDays: 0,
          importedLessonSignals: {}
        };
        const key = lessonDate + "::" + chunkId;
        init.chunks[key] = {
          chunk: chunkPhrase || chunkId,
          lessonDate,
          lessonChunkId: chunkId,
          stage: 1,
          nextReview: getTodayYmd(),
          lastRating: null,
          lastReviewed: null,
          lapses: 0,
          reviews: 0,
          bookmarked: false
        };
        updater(init.chunks[key]);
        saveJson(SRS_KEY, init);
        return;
      }

      let rec = chunkId ? srs.chunks[lessonDate + "::" + chunkId] : null;
      if (!rec && chunkPhrase) {
        const needle = String(chunkPhrase).trim().toLowerCase();
        rec = Object.values(srs.chunks).find(x => String(x.chunk || "").trim().toLowerCase() === needle) || null;
      }
      if (!rec && chunkId && chunkPhrase) {
        const key = lessonDate + "::" + chunkId;
        rec = {
          chunk: chunkPhrase,
          lessonDate,
          lessonChunkId: chunkId,
          stage: 1,
          nextReview: getTodayYmd(),
          lastRating: null,
          lastReviewed: null,
          lapses: 0,
          reviews: 0,
          bookmarked: false
        };
        srs.chunks[key] = rec;
      }
      if (rec) {
        updater(rec);
        saveJson(SRS_KEY, srs);
      }
    }

    function save() {
      if (typeof cfg.beforeSave === "function") cfg.beforeSave(state);
      saveJson(storageKey, state);
      syncDashboardProgress();
      listeners.forEach(fn => {
        try { fn(state); } catch {}
      });
    }

    function isCompleted() {
      const completedMap = loadJson(COMPLETED_KEY, {});
      return Boolean(completedMap[lessonDate]);
    }

    function setCompleted(flag) {
      state.manualCompleted = Boolean(flag);
      save();
    }

    function syncChunkBookmark(chunkId, chunkPhrase, bookmarked) {
      updateGlobalSrsRecord(chunkId, chunkPhrase, rec => {
        rec.bookmarked = Boolean(bookmarked);
      });
    }

    function syncChunkFlashcard(chunkId, chunkPhrase, status) {
      const today = getTodayYmd();
      const nowIso = new Date().toISOString();
      updateGlobalSrsRecord(chunkId, chunkPhrase, rec => {
        rec.lastReviewed = nowIso;
        rec.reviews = (rec.reviews || 0) + 1;
        if (status === "again") {
          rec.lastRating = "shaky";
          rec.stage = 1;
          rec.nextReview = addDaysYmd(today, 1);
          rec.lapses = (rec.lapses || 0) + 1;
        } else if (status === "mastered") {
          rec.lastRating = "got";
          rec.stage = Math.min(5, Math.max(2, (rec.stage || 1) + 1));
          rec.nextReview = addDaysYmd(today, STAGE_INTERVALS[rec.stage] || 7);
        }
      });
    }

    function syncWarmupRating(warmupItem, rating) {
      if (!warmupItem) return;
      const srs = loadJson(SRS_KEY, null);
      if (!srs || !srs.chunks) return;
      const hay = (String(warmupItem.native || "") + " " + String(warmupItem.note || "")).toLowerCase();
      const hit = Object.values(srs.chunks).find(rec => {
        const core = String(rec.chunk || "").split("/")[0].replace(/\([^)]*\)/g, "").trim().toLowerCase();
        return core.length >= 4 && hay.includes(core);
      });
      if (!hit) return;

      const today = getTodayYmd();
      hit.lastReviewed = new Date().toISOString();
      hit.reviews = (hit.reviews || 0) + 1;
      if (rating === "forgot" || rating === "new") {
        hit.lastRating = "forgot";
        hit.stage = 1;
        hit.lapses = (hit.lapses || 0) + 1;
        hit.nextReview = addDaysYmd(today, 1);
      } else if (rating === "shaky") {
        hit.lastRating = "shaky";
        hit.stage = Math.max(1, Math.min(hit.stage || 1, 2));
        hit.nextReview = addDaysYmd(today, hit.stage === 1 ? 1 : 2);
      } else if (rating === "got") {
        hit.lastRating = "got";
        hit.stage = Math.min(5, (hit.stage || 1) + 1);
        hit.nextReview = addDaysYmd(today, STAGE_INTERVALS[hit.stage] || 14);
      }
      saveJson(SRS_KEY, srs);
    }

    // Sync initial module count on page open so dashboard picks up existing progress immediately
    syncDashboardProgress();

    return {
      lessonDate,
      storageKey,
      state,
      save,
      isCompleted,
      setCompleted,
      syncChunkBookmark,
      syncChunkFlashcard,
      syncWarmupRating,
      onSave(fn) { listeners.push(fn); }
    };
  }

  // Reusable Microphone Recorder Controller
  function createMicController(noticeId) {
    const active = {};
    async function toggle(key, btnEl, onAudioReady, opts) {
      const notice = document.getElementById(noticeId || "micNotice");
      const idleLabel = (opts && opts.idleLabel) || btnEl.dataset.idleLabel || "● Record Yourself";
      const stopLabel = (opts && opts.stopLabel) || "■ Stop";
      if (!btnEl.dataset.idleLabel) btnEl.dataset.idleLabel = btnEl.textContent || idleLabel;

      if (active[key]) {
        active[key].stop();
        delete active[key];
        btnEl.classList.remove("recording");
        btnEl.textContent = btnEl.dataset.idleLabel || idleLabel;
        return;
      }
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        if (notice) {
          notice.textContent = "Microphone unavailable in this browser context. You can still practice aloud with the studio audio.";
          notice.style.display = "block";
        }
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (notice) notice.style.display = "none";
        const rec = new MediaRecorder(stream);
        const chunks = [];
        rec.ondataavailable = e => { if (e.data.size > 0) chunks.push(e.data); };
        rec.onstop = () => {
          stream.getTracks().forEach(t => t.stop());
          const url = URL.createObjectURL(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
          if (typeof onAudioReady === "function") onAudioReady(url);
        };
        rec.start();
        active[key] = rec;
        btnEl.classList.add("recording");
        btnEl.textContent = stopLabel;
      } catch (err) {
        if (notice) {
          notice.textContent = "Mic permission blocked (" + err.message + "). Practice aloud without recording or allow mic access.";
          notice.style.display = "block";
        }
      }
    }

    return { toggle };
  }

  // Navigation Controller
  function mountNav(store, opts) {
    const cfg = opts || {};
    function activateTab(tabId) {
      if (typeof cfg.canActivate === "function" && !cfg.canActivate(tabId)) return false;
      document.querySelectorAll(".nav-tab").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.tab === tabId);
        btn.classList.toggle("done", Boolean(store.state.doneModules[btn.dataset.tab]));
      });
      document.querySelectorAll(".module-panel").forEach(p => {
        p.classList.toggle("active", p.id === tabId);
      });
      if (typeof cfg.onTabChange === "function") cfg.onTabChange(tabId);
      window.scrollTo({ top: 0, behavior: "smooth" });
      return true;
    }

    document.querySelectorAll(".nav-tab").forEach(btn => {
      btn.addEventListener("click", () => activateTab(btn.dataset.tab));
    });
    if (!cfg.skipNextHandlers) {
      document.querySelectorAll("[data-next]").forEach(btn => {
        btn.addEventListener("click", () => {
          const panel = btn.closest(".module-panel");
          if (panel) store.state.doneModules[panel.id] = true;
          store.save();
          activateTab(btn.dataset.next);
        });
      });
    }
    document.querySelectorAll("[data-goto]").forEach(btn => {
      btn.addEventListener("click", () => activateTab(btn.dataset.goto));
    });

    return { activateTab };
  }

  // Module 1: Warm-Ups / SRS Flash Recall
  function mountWarmups(store, warmups, opts) {
    const cfg = opts || {};
    const container = document.getElementById(cfg.containerId || "warmupContainer");
    if (!container || !Array.isArray(warmups)) return { render() {} };

    const badgePrefix = cfg.badgePrefix || "SRS Recall";
    const badgeClass = cfg.badgeClass || "green";
    const flatLabel = cfg.flatLabel || "Flat:";
    const revealLabel = cfg.revealLabel || "Reveal Native Upgrade";
    const ratings = cfg.ratings || [
      { key: "got", label: "Got it" },
      { key: "shaky", label: "Shaky" },
      { key: "forgot", label: "Forgot" }
    ];

    function render() {
      container.innerHTML = "";
      warmups.forEach((w, idx) => {
        const rating = store.state.warmupRatings[w.id] || "";
        const card = document.createElement("div");
        card.className = "card";
        card.innerHTML = `
          <div class="card-row">
            <span class="badge ${badgeClass}">${badgePrefix} ${idx + 1}</span>
            ${rating ? `<span class="badge ${rating === "got" ? "green" : "amber"}">${rating}</span>` : ""}
          </div>
          <p style="margin-top:10px; font-weight:600;">${sanitizeInlineHtml(w.zh)}</p>
          ${w.chinglish ? `<div class="chinglish-box"><strong>${flatLabel}</strong> ${sanitizeInlineHtml(w.chinglish)}</div>` : ""}
          <button class="btn" type="button" data-reveal="${w.id}">${revealLabel}</button>
          <div class="hidden-answer ${rating ? "revealed" : ""}" id="ans_${w.id}">
            <div class="native-box">
              <strong>Native:</strong> ${sanitizeInlineHtml(w.native)}
              <div style="margin-top:8px;">
                <button class="btn" type="button" data-speak="${escAttr(w.native)}">&#128266; Listen</button>
              </div>
            </div>
            ${w.note ? `<p class="muted">${sanitizeInlineHtml(w.note)}</p>` : ""}
            <div class="rating-row">
              ${ratings.map(r => `<button class="btn ${rating === r.key ? "active" : ""}" data-rate="${w.id}:${r.key}" type="button">${r.label}</button>`).join("")}
            </div>
          </div>`;
        container.appendChild(card);
      });

      container.querySelectorAll("[data-reveal]").forEach(btn => {
        btn.addEventListener("click", () => {
          const el = document.getElementById("ans_" + btn.dataset.reveal);
          if (el) el.classList.toggle("revealed");
        });
      });
      container.querySelectorAll("[data-speak]").forEach(btn => {
        btn.addEventListener("click", () => speakText(btn.dataset.speak));
      });
      container.querySelectorAll("[data-rate]").forEach(btn => {
        btn.addEventListener("click", () => {
          const [id, val] = btn.dataset.rate.split(":");
          const prev = store.state.warmupRatings[id];
          store.state.warmupRatings[id] = val;
          const item = warmups.find(x => x.id === id);
          store.syncWarmupRating(item, val);
          store.save();
          if (typeof cfg.onRate === "function") cfg.onRate(item, val, prev);
          render();
        });
      });
      if (typeof cfg.afterRender === "function") cfg.afterRender();
    }

    render();
    return { render };
  }

  // Module 2: Blind Listening Dialogue
  function mountDialogue(dialogue, opts) {
    const cfg = opts || {};
    const container = document.getElementById(cfg.containerId || "dialogueContainer");
    if (!container || !Array.isArray(dialogue)) return { render() {} };

    let revealed = false;

    function render() {
      container.innerHTML = "";
      dialogue.forEach((line, idx) => {
        const row = document.createElement("div");
        row.className = "dialogue-line";
        row.id = "dline_" + idx;
        row.innerHTML = `
          <div class="speaker-tag">${line.speaker}<br><span style="font-weight:400; font-size:0.7rem; color:var(--muted);">${accentShort(line.accent)}</span></div>
          <div class="dialogue-text ${revealed ? "" : "blurred"}" title="Click to toggle blur">${sanitizeInlineHtml(line.html || line.text)}</div>
          <button class="btn" type="button" data-play-line="${idx}" style="padding:5px 9px;">&#128266;</button>`;
        row.querySelector(".dialogue-text").addEventListener("click", e => {
          const wasBlurred = e.currentTarget.classList.contains("blurred");
          e.currentTarget.classList.toggle("blurred");
          if (wasBlurred && typeof cfg.onLinePeek === "function") cfg.onLinePeek(idx);
        });
        row.querySelector("[data-play-line]").addEventListener("click", () => {
          stopAudio();
          row.classList.add("speaking");
          window.OralAudio.speak({
            clipId: "dlg_" + idx,
            text: line.text,
            lang: line.accent,
            gender: line.gender,
            onEnd: () => row.classList.remove("speaking")
          });
        });
        container.appendChild(row);
      });
    }

    const toggleBtn = document.getElementById(cfg.toggleBtnId || "toggleTranscriptBtn");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", () => {
        revealed = !revealed;
        toggleBtn.textContent = revealed ? "Hide Transcript (Blind Mode)" : "Reveal Full Transcript";
        container.querySelectorAll(".dialogue-text").forEach(el => el.classList.toggle("blurred", !revealed));
        if (revealed && typeof cfg.onTranscriptReveal === "function") cfg.onTranscriptReveal();
      });
    }

    const stopBtn = document.getElementById(cfg.stopBtnId || "stopAudioBtn");
    if (stopBtn) stopBtn.addEventListener("click", stopAudio);

    const playBtn = document.getElementById(cfg.playBtnId || "playDialogueBtn");
    if (playBtn) {
      playBtn.addEventListener("click", () => {
        window.OralAudio.playSequence(
          dialogue.map((d, idx) => ({ clipId: "dlg_" + idx, text: d.text, lang: d.accent, gender: d.gender })),
          320,
          idx => { const r = document.getElementById("dline_" + idx); if (r) r.classList.add("speaking"); },
          idx => { const r = document.getElementById("dline_" + idx); if (r) r.classList.remove("speaking"); }
        );
      });
    }

    render();
    return { render, isRevealed: () => revealed };
  }

  // Listening Comprehension Quiz
  function mountQuiz(quiz, opts) {
    const cfg = opts || {};
    const container = document.getElementById(cfg.containerId || "quizContainer");
    if (!container || !Array.isArray(quiz)) return { render() {} };

    function render() {
      container.innerHTML = "";
      quiz.forEach((item, qi) => {
        const d = document.createElement("div");
        d.className = "quiz-q";
        d.innerHTML = `
          <p style="font-weight:600; font-size:0.93rem;">${item.q}</p>
          <div class="quiz-options">${item.opts.map((o, oi) => `<button class="quiz-opt" type="button" data-q="${qi}" data-o="${oi}">${o}</button>`).join("")}</div>
          <p class="muted" id="qexp_${qi}" style="margin-top:8px; display:none;"></p>`;
        container.appendChild(d);
      });
      container.querySelectorAll(".quiz-opt").forEach(btn => {
        btn.addEventListener("click", () => {
          const qi = Number(btn.dataset.q);
          const oi = Number(btn.dataset.o);
          const item = quiz[qi];
          const isCorrect = oi === item.ans;
          container.querySelectorAll(`.quiz-opt[data-q="${qi}"]`).forEach((s, idx) => {
            s.classList.remove("correct", "wrong");
            if (idx === item.ans) s.classList.add("correct");
            else if (idx === oi) s.classList.add("wrong");
          });
          const exp = document.getElementById("qexp_" + qi);
          if (exp) {
            exp.textContent = (isCorrect ? "Correct! " : "Not quite. ") + item.exp;
            exp.style.display = "block";
          }
          if (typeof cfg.onAnswer === "function") cfg.onAnswer(qi, oi, isCorrect);
        });
      });
    }

    render();
    return { render };
  }

  // Module 3: Native Chunk Lab (with Live Bookmark -> Global SRS Sync)
  function mountChunks(store, chunks, opts) {
    const cfg = opts || {};
    const grid = document.getElementById(cfg.containerId || "chunkGrid");
    if (!grid || !Array.isArray(chunks)) return { render() {} };

    let recallMode = false;

    function render() {
      grid.innerHTML = "";
      chunks.forEach(c => {
        const starred = Boolean(store.state.bookmarks[c.id]);
        const card = document.createElement("article");
        card.className = "chunk-card" + (recallMode ? " recall-mode" : "");
        card.innerHTML = `
          <div class="card-row">
            <span class="badge">${c.register || "Conversational"}</span>
            <button class="btn ${starred ? "active" : ""}" type="button" data-star="${c.id}" style="padding:4px 9px; font-size:0.78rem;">${starred ? "★ Bookmarked" : "☆ Bookmark"}</button>
          </div>
          <div class="chunk-phrase chunk-secret">${c.phrase}</div>
          <p style="font-size:0.9rem;"><strong>Meaning:</strong> ${c.zh}</p>
          ${c.textbook ? `<p class="muted"><strong>Upgrade from:</strong> <s>${c.textbook}</s></p>` : ""}
          ${c.nuance ? `<p class="muted">${c.nuance}</p>` : ""}
          <div class="chunk-secret" style="display:flex; flex-direction:column; gap:6px; margin-top:4px;">
            ${(c.examples || []).map(ex => `<div class="example-item"><span>${ex}</span><button class="btn" type="button" data-ex="${escAttr(ex)}" style="padding:4px 8px;">&#128266;</button></div>`).join("")}
          </div>`;
        card.addEventListener("click", e => {
          if (recallMode && !e.target.closest("button")) card.classList.toggle("peeked");
        });
        card.querySelector("[data-star]").addEventListener("click", () => {
          const next = !store.state.bookmarks[c.id];
          store.state.bookmarks[c.id] = next;
          store.syncChunkBookmark(c.id, c.phrase, next);
          store.save();
          render();
        });
        card.querySelectorAll("[data-ex]").forEach(btn => {
          btn.addEventListener("click", () => speakText(btn.dataset.ex));
        });
        grid.appendChild(card);
      });
    }

    const recallBtn = document.getElementById(cfg.recallBtnId || "recallToggleBtn");
    if (recallBtn) {
      recallBtn.addEventListener("click", () => {
        recallMode = !recallMode;
        recallBtn.classList.toggle("active", recallMode);
        recallBtn.textContent = "Active Recall Mode: " + (recallMode ? "ON (Click card to peek)" : "OFF");
        render();
      });
    }

    render();
    return { render };
  }

  // Module 4: Connected Speech & Shadowing Studio
  function mountShadowing(shadowing, mic, opts) {
    const cfg = opts || {};
    const container = document.getElementById(cfg.containerId || "shadowingContainer");
    if (!container || !Array.isArray(shadowing)) return { render() {} };

    function render() {
      container.innerHTML = "";
      shadowing.forEach((item, idx) => {
        const card = document.createElement("div");
        card.className = "card";
        const badgeExtra = typeof cfg.badgeForItem === "function" ? cfg.badgeForItem(item, idx) : "";
        card.innerHTML = `
          <div class="card-row">
            <strong>Sentence ${idx + 1} ${badgeExtra}</strong>
            <span class="muted"><span class="stress">STRESS</span> &middot; <span class="link-arc">‿</span> link &middot; <span class="reduced">reduced</span> &middot; <span class="pitch">↗↘</span> pitch</span>
          </div>
          <div class="prosody-sentence">${sanitizeInlineHtml(item.markup)}</div>
          <p class="muted"><strong>Coach Note:</strong> ${sanitizeInlineHtml(item.tip)}</p>
          <div class="recorder-row">
            <button class="btn primary" type="button" data-splay="${idx}">&#128266; Play Model</button>
            <button class="btn" type="button" data-sloop="${idx}">&#128257; Loop 3x</button>
            <button class="btn" type="button" id="recbtn_${item.id}">● Record Yourself</button>
            <audio id="recaudio_${item.id}" controls style="display:none;"></audio>
          </div>`;
        card.querySelector("[data-splay]").addEventListener("click", () => {
          speakText(item.plain);
          if (typeof cfg.onPractice === "function") cfg.onPractice(item, "play");
        });
        card.querySelector("[data-sloop]").addEventListener("click", () => {
          window.OralAudio.loopPhrase({ text: item.plain }, 3, 650);
          if (typeof cfg.onPractice === "function") cfg.onPractice(item, "loop");
        });
        const rb = card.querySelector("#recbtn_" + item.id);
        const ae = card.querySelector("#recaudio_" + item.id);
        rb.addEventListener("click", () => {
          mic.toggle(item.id, rb, url => {
            ae.src = url;
            ae.style.display = "inline-block";
            if (typeof cfg.onPractice === "function") cfg.onPractice(item, "record");
          });
        });
        container.appendChild(card);
      });
    }

    render();
    return { render };
  }

  // Module 5: 3-Tier Progressive Role-Play
  function mountRolePlay(roleplay, mic, opts) {
    const cfg = opts || {};
    const stage = document.getElementById(cfg.stageId || "roleplayStage");
    if (!stage || !Array.isArray(roleplay) || !roleplay.length) return { render() {} };

    const timerSec = cfg.timerSeconds || 10;
    let tier = 1;
    let step = 0;
    let timer = null;
    let sampleRevealed = false;
    let activeCoach = null;

    function clearTimer() {
      if (timer) { clearInterval(timer); timer = null; }
      if (activeCoach) { activeCoach.stop(); activeCoach = null; }
    }

    function render() {
      clearTimer();
      const turn = roleplay[step];
      sampleRevealed = tier === 1;
      const partnerLabel = `${turn.partnerName} (${accentShort(turn.partnerAccent || turn.accent)})`;

      stage.innerHTML = `
        <div class="card-row" style="margin-bottom:12px;">
          <span class="badge">Turn ${step + 1} of ${roleplay.length}</span>
          <span class="muted">${tier === 1 ? "Tier 1: Guided Model" : tier === 2 ? "Tier 2: Build from target chunks" : `Tier 3: ${timerSec}s blind response!`}</span>
        </div>
        <div class="rp-bubble partner">
          <div class="card-row" style="margin-bottom:6px;">
            <strong>${partnerLabel}</strong>
            <button class="btn" id="rpPlayPartner" type="button" style="padding:4px 9px;">&#128266; Hear ${turn.partnerName}</button>
          </div>
          <p>${turn.partner}</p>
        </div>
        <div class="rp-bubble user">
          <div class="card-row" style="margin-bottom:6px;">
            <strong>Your Turn</strong>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
              ${tier === 3 ? `<button class="btn primary" id="rpStartTimer" type="button" style="padding:4px 10px;">Start ${timerSec}s Timer</button>` : ""}
              <button class="btn" id="rpLiveBtn" type="button" style="padding:4px 10px;" title="Live speech-to-text chunk hit detector + WPM/pause tracker">&#127908; Live Check</button>
              <button class="btn" id="rpMicBtn" type="button" style="padding:4px 10px;">● Record</button>
            </div>
          </div>
          <p class="muted" style="margin-bottom:8px;"><strong>Intent:</strong> ${turn.intent}</p>
          ${tier <= 2 ? `<div style="margin-bottom:8px;">${(turn.cues || []).map(c => `<span class="badge" style="margin-right:6px;">${c}</span>`).join("")}</div>` : ""}
          ${tier === 3 ? '<div class="timer-bar-wrap"><div class="timer-bar-fill" id="rpBar"></div></div><div class="muted" id="rpCountdown">Click Start and respond immediately!</div>' : ""}
          <div id="rpSpeechCoachMount" style="display:none;"></div>
          <div id="rpModelBox" style="margin-top:10px; ${sampleRevealed ? "" : "display:none;"}">
            <p style="font-weight:500;">${turn.model}</p>
            <button class="btn" id="rpPlayModel" type="button" style="margin-top:8px; padding:4px 9px;">&#128266; Listen to Sample</button>
          </div>
          ${tier > 1 ? '<button class="btn" id="rpToggleSample" type="button" style="margin-top:10px;">Show Sample Answer</button>' : ""}
          <div style="margin-top:8px;"><audio id="rpAudio" controls style="display:none;"></audio></div>
        </div>
        <div class="card-row" style="margin-top:14px;">
          <button class="btn" id="rpPrev" type="button" ${step === 0 ? "disabled" : ""}>&larr; Previous</button>
          <button class="btn primary" id="rpNext" type="button">${step === roleplay.length - 1 ? "Restart" : "Next Turn &rarr;"}</button>
        </div>`;

      document.getElementById("rpPlayPartner").addEventListener("click", () => {
        window.OralAudio.speak({
          clipId: "rp_p_" + step,
          text: turn.partner,
          lang: turn.partnerAccent || turn.accent,
          gender: turn.partnerGender
        });
      });
      const pm = document.getElementById("rpPlayModel");
      if (pm) pm.addEventListener("click", () => speakText(turn.model));

      const liveBtn = document.getElementById("rpLiveBtn");
      const liveMount = document.getElementById("rpSpeechCoachMount");
      if (liveBtn && liveMount) {
        liveBtn.addEventListener("click", () => {
          liveMount.style.display = "block";
          if (!activeCoach) {
            activeCoach = mountSpeechCoachBox(liveMount, {
              targetChunks: turn.cues || [],
              showAllChips: tier <= 2
            });
          }
          activeCoach.toggle(liveBtn);
        });
      }

      const ts = document.getElementById("rpToggleSample");
      if (ts) {
        ts.addEventListener("click", () => {
          sampleRevealed = !sampleRevealed;
          document.getElementById("rpModelBox").style.display = sampleRevealed ? "block" : "none";
          ts.textContent = sampleRevealed ? "Hide Sample Answer" : "Show Sample Answer";
        });
      }

      const st = document.getElementById("rpStartTimer");
      if (st) {
        st.addEventListener("click", () => {
          clearTimer();
          const totalMs = timerSec * 1000;
          let ms = totalMs;
          const bar = document.getElementById("rpBar");
          const lbl = document.getElementById("rpCountdown");
          bar.style.width = "100%";
          lbl.textContent = `Speak now! ${timerSec}.0s remaining...`;
          timer = setInterval(() => {
            ms -= 200;
            bar.style.width = Math.max(0, (ms / totalMs) * 100) + "%";
            if (ms <= 0) {
              clearTimer();
              lbl.textContent = "Time's up! Compare with the sample.";
            } else {
              lbl.textContent = "Speak now! " + (ms / 1000).toFixed(1) + "s remaining...";
            }
          }, 200);
        });
      }

      const mb = document.getElementById("rpMicBtn");
      const ae = document.getElementById("rpAudio");
      mb.addEventListener("click", () => {
        mic.toggle("rp_" + step, mb, url => {
          ae.src = url;
          ae.style.display = "inline-block";
        }, { idleLabel: "● Record" });
      });

      document.getElementById("rpPrev").addEventListener("click", () => {
        if (step > 0) { step--; render(); }
      });
      document.getElementById("rpNext").addEventListener("click", () => {
        step = (step + 1) % roleplay.length;
        render();
      });
    }

    document.querySelectorAll("[data-tier]").forEach(btn => {
      btn.addEventListener("click", () => {
        tier = Number(btn.dataset.tier);
        document.querySelectorAll("[data-tier]").forEach(b => b.classList.toggle("active", b === btn));
        render();
      });
    });

    render();
    return { render, clearTimer };
  }

  // Module 6: IELTS Prep/Speak Timers, Arc Highlighting, Live Fluency Coach, Prep Notes & 4-Pillar Self-Audit
  function mountIelts(store, auditItems, opts) {
    const cfg = opts || {};
    let interval = null;
    let recorder = null;
    let ieltsCoach = null;

    const phaseEl = document.getElementById("ieltsPhaseLabel");
    const clockEl = document.getElementById("ieltsClock");
    const prepBtn = document.getElementById("startPrepBtn");
    const speakBtn = document.getElementById("startSpeakBtn");
    const stopBtn = document.getElementById("stopIeltsBtn");
    const prepNotes = document.getElementById("prepNotes");
    const auditWrap = document.getElementById("auditChecklist");
    const audioEl = document.getElementById("ieltsAudio");
    const playbackWrap = document.getElementById("ieltsPlaybackWrap");

    // Auto-mount Live Fluency & Chunk Tracker inside the IELTS timer card
    const targetPhrases = Array.isArray(cfg.targetChunks)
      ? cfg.targetChunks.map(c => typeof c === "string" ? c : c.phrase).filter(Boolean)
      : [];
    let liveBtn = document.getElementById("ieltsLiveCoachBtn");
    if (stopBtn && stopBtn.parentElement && !liveBtn) {
      liveBtn = document.createElement("button");
      liveBtn.id = "ieltsLiveCoachBtn";
      liveBtn.type = "button";
      liveBtn.className = "btn";
      liveBtn.textContent = "🎙 Live Transcript";
      liveBtn.title = "Auto-detect lesson chunks, speaking pace (WPM), and pauses (>2.5s)";
      stopBtn.parentElement.insertBefore(liveBtn, stopBtn);
    }

    let coachMount = document.getElementById("ieltsSpeechCoachMount");
    if (prepNotes && !coachMount) {
      coachMount = document.createElement("div");
      coachMount.id = "ieltsSpeechCoachMount";
      coachMount.style.display = "none";
      prepNotes.insertAdjacentElement("afterend", coachMount);
    }

    function ensureIeltsCoach() {
      if (!coachMount) return null;
      coachMount.style.display = "block";
      if (!ieltsCoach) {
        ieltsCoach = mountSpeechCoachBox(coachMount, {
          targetChunks: targetPhrases,
          showAllChips: false,
          placeholder: "Live monologue transcript appears here (auto-detects WPM, pauses >2.5s, and lesson chunks). Offline? Use macOS Dictation (Fn Fn) or paste your transcript to check chunk hits.",
          onSnapshot(snap) {
            if (snap.stats && snap.stats.words >= 6) {
              store.state.ieltsMetrics = {
                wpm: snap.stats.wpm,
                words: snap.stats.words,
                pauses: snap.stats.longPauses,
                chunksHit: snap.hits || [],
                totalTargets: targetPhrases.length,
                updatedAt: new Date().toISOString()
              };
            }
          }
        });
      }
      return ieltsCoach;
    }

    if (liveBtn) {
      liveBtn.addEventListener("click", () => {
        const c = ensureIeltsCoach();
        if (c) c.toggle(liveBtn);
      });
    }

    function stopAll() {
      if (interval) { clearInterval(interval); interval = null; }
      if (recorder && recorder.state === "recording") {
        recorder.stop();
        recorder = null;
      }
      if (ieltsCoach) {
        ieltsCoach.stop(liveBtn);
        store.save();
      }
      document.querySelectorAll(".arc-step").forEach(el => el.classList.remove("active-step"));
    }

    function highlightArc(elapsed) {
      const idx = elapsed < 25 ? 0 : elapsed < 60 ? 1 : elapsed < 95 ? 2 : 3;
      document.querySelectorAll(".arc-step").forEach(el => {
        el.classList.toggle("active-step", Number(el.dataset.arc) === idx);
      });
    }

    if (prepBtn && clockEl && phaseEl) {
      prepBtn.addEventListener("click", () => {
        stopAll();
        let sec = 60;
        phaseEl.textContent = "1-Minute Prep — Keywords only!";
        clockEl.textContent = fmtClock(sec);
        interval = setInterval(() => {
          sec--;
          clockEl.textContent = fmtClock(Math.max(0, sec));
          if (sec <= 0) {
            clearInterval(interval);
            interval = null;
            phaseEl.textContent = "Prep complete! Start speaking.";
          }
        }, 1000);
      });
    }

    if (speakBtn && clockEl && phaseEl) {
      speakBtn.addEventListener("click", async () => {
        stopAll();
        let elapsed = 0;
        const total = 120;
        phaseEl.textContent = cfg.speakingLabel || "Speaking Live (2-Minute Story)";
        clockEl.textContent = fmtClock(total);
        if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
          try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            const rec = new MediaRecorder(stream);
            const chunks = [];
            rec.ondataavailable = e => { if (e.data.size > 0) chunks.push(e.data); };
            rec.onstop = () => {
              stream.getTracks().forEach(t => t.stop());
              if (audioEl) audioEl.src = URL.createObjectURL(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
              if (playbackWrap) playbackWrap.style.display = "block";
            };
            rec.start();
            recorder = rec;
          } catch {}
        }
        highlightArc(0);
        // Also start Live Speech Coach automatically if supported (silent fallback if offline)
        if (getSpeechRecognitionCtor() && coachMount) {
          const c = ensureIeltsCoach();
          if (c && !c.coach.isListening()) c.toggle(liveBtn);
        }
        if (typeof cfg.onSpeakStart === "function") cfg.onSpeakStart();
        interval = setInterval(() => {
          elapsed++;
          const rem = Math.max(0, total - elapsed);
          clockEl.textContent = fmtClock(rem);
          highlightArc(elapsed);
          if (rem <= 0) {
            stopAll();
            phaseEl.textContent = "2 minutes done! Listen back & self-audit.";
            if (typeof cfg.onSpeakComplete === "function") cfg.onSpeakComplete();
          }
        }, 1000);
      });
    }

    if (stopBtn && phaseEl) {
      stopBtn.addEventListener("click", () => {
        stopAll();
        phaseEl.textContent = "Stopped.";
      });
    }

    if (prepNotes) {
      prepNotes.value = store.state.prepNotes || "";
      prepNotes.addEventListener("input", () => {
        store.state.prepNotes = prepNotes.value;
        store.save();
      });
    }

    function renderAudit() {
      if (!auditWrap || !Array.isArray(auditItems)) return;
      auditWrap.innerHTML = "";
      auditItems.forEach(item => {
        const l = document.createElement("label");
        l.className = "check-item";
        l.innerHTML = `<input type="checkbox" ${store.state.audit[item.id] ? "checked" : ""} /><span>${item.label}</span>`;
        l.querySelector("input").addEventListener("change", e => {
          store.state.audit[item.id] = e.target.checked;
          store.save();
          if (typeof cfg.onAuditChange === "function") cfg.onAuditChange(item, e.target.checked);
        });
        auditWrap.appendChild(l);
      });
    }

    renderAudit();
    return { stopAll, renderAudit };
  }

  // Part B: Active Flashcard Sprint (with Live Global SRS Sync)
  function mountFlashcards(store, items, opts) {
    const cfg = opts || {};
    const box = document.getElementById(cfg.boxId || "flashcardBox");
    if (!box || !Array.isArray(items) || !items.length) return { render() {} };

    let deckOrder = [...items];
    let focusOnly = false;
    let idx = 0;
    let flipped = false;

    function getDeck() {
      if (!focusOnly) return deckOrder;
      const focused = deckOrder.filter(c => store.state.bookmarks[c.id] || store.state.fcStatus[c.id] === "again");
      return focused.length ? focused : deckOrder;
    }

    function render() {
      const deck = getDeck();
      if (idx >= deck.length) idx = 0;
      const item = deck[idx];
      const st = store.state.fcStatus[item.id] || "";
      const example = item.ex || (Array.isArray(item.examples) ? item.examples[0] : "");
      const speakTarget = item.ex ? `${item.phrase}. ${item.ex}` : example || item.phrase;

      box.innerHTML = `
        <div class="card-row" style="margin-bottom:14px;">
          <span class="badge">Card ${idx + 1} / ${deck.length}</span>
          ${st ? `<span class="badge ${st === "mastered" ? "green" : "amber"}">${st === "mastered" ? "Mastered" : "Review Again"}</span>` : '<span class="muted">Say it aloud naturally before flipping</span>'}
        </div>
        <div class="flashcard-prompt">${item.zh}</div>
        ${item.textbook ? `<p class="muted">Upgrade from: <s>${item.textbook}</s></p>` : ""}
        ${!flipped ? `
          <div style="margin-top:16px;">
            <button class="btn primary" id="fcFlipBtn" type="button">Flip &amp; Check Answer</button>
          </div>` : `
          <div class="flashcard-answer">
            <div style="font-size:1.3rem; font-weight:750; color:var(--accent); margin-bottom:6px;">${item.phrase}</div>
            ${example ? `<p style="font-size:0.93rem; margin-bottom:12px;">"${example}"</p>` : ""}
            <div style="display:flex; justify-content:center; gap:8px; flex-wrap:wrap;">
              <button class="btn" id="fcListenBtn" type="button">&#128266; Listen</button>
              <button class="btn" id="fcAgainBtn" type="button">Review Again</button>
              <button class="btn primary" id="fcMasterBtn" type="button">Mastered &rarr; Next</button>
            </div>
          </div>`}`;

      const f = document.getElementById("fcFlipBtn");
      if (f) f.addEventListener("click", () => { flipped = true; render(); });
      const l = document.getElementById("fcListenBtn");
      if (l) l.addEventListener("click", () => speakText(speakTarget));
      const a = document.getElementById("fcAgainBtn");
      if (a) {
        a.addEventListener("click", () => {
          store.state.fcStatus[item.id] = "again";
          store.syncChunkFlashcard(item.id, item.phrase, "again");
          store.save();
          flipped = false;
          idx = (idx + 1) % deck.length;
          render();
        });
      }
      const m = document.getElementById("fcMasterBtn");
      if (m) {
        m.addEventListener("click", () => {
          store.state.fcStatus[item.id] = "mastered";
          store.syncChunkFlashcard(item.id, item.phrase, "mastered");
          store.save();
          flipped = false;
          idx = (idx + 1) % deck.length;
          render();
        });
      }
    }

    const allBtn = document.getElementById("fcFilterAll");
    const focusBtn = document.getElementById("fcFilterFocus");
    if (allBtn && focusBtn) {
      allBtn.addEventListener("click", () => {
        focusOnly = false; idx = 0; flipped = false;
        allBtn.classList.add("active"); focusBtn.classList.remove("active");
        render();
      });
      focusBtn.addEventListener("click", () => {
        focusOnly = true; idx = 0; flipped = false;
        focusBtn.classList.add("active"); allBtn.classList.remove("active");
        render();
      });
    }

    const shuffleBtn = document.getElementById("fcShuffleBtn");
    if (shuffleBtn) {
      shuffleBtn.addEventListener("click", () => {
        deckOrder.sort(() => Math.random() - 0.5);
        idx = 0; flipped = false;
        render();
      });
    }
    const revOnlyBtn = document.getElementById("fcReviewOnlyBtn");
    if (revOnlyBtn) {
      revOnlyBtn.addEventListener("click", () => {
        focusOnly = !focusOnly;
        revOnlyBtn.classList.toggle("active", focusOnly);
        idx = 0; flipped = false;
        render();
      });
    }

    render();
    return { render };
  }

  // Part B: Personal Journal + Markdown Export + Unified Complete Toggle
  function mountJournalAndMarkdown(store, opts) {
    const cfg = opts || {};
    ["j1", "j2", "j3"].forEach(id => {
      const el = document.getElementById(id);
      if (!el) return;
      el.value = (store.state.journal && store.state.journal[id]) || "";
      el.addEventListener("input", () => {
        if (!store.state.journal) store.state.journal = {};
        store.state.journal[id] = el.value;
        store.save();
      });
    });

    function buildDefaultMarkdown() {
      const chunks = cfg.chunks || [];
      const audit = cfg.auditItems || [];
      const mastered = chunks.filter(c => store.state.fcStatus[c.id] === "mastered").map(c => c.phrase);
      const reviewList = chunks.filter(c => store.state.bookmarks[c.id] || store.state.fcStatus[c.id] === "again").map(c => `${c.phrase} (${c.zh})`);
      const auditCount = audit.filter(a => store.state.audit[a.id]).length;
      const lines = [
        `# Oral English Study Note — ${store.lessonDate}`,
        `**Topic:** ${cfg.topic || document.title}`,
        `**IELTS 4-Pillar Self-Audit:** ${auditCount} / ${audit.length}`
      ];
      const m = store.state.ieltsMetrics;
      if (m && m.words > 0) {
        const hitPreview = (m.chunksHit || []).length ? ` (${m.chunksHit.join(", ")})` : "";
        const wpmPart = m.wpm > 0 ? `${m.wpm} WPM · ` : "";
        lines.push(`**Live Speaking Telemetry:** ${wpmPart}${m.words} words · ${m.pauses} pause(s) >2.5s · ${(m.chunksHit || []).length}/${m.totalTargets || chunks.length} chunks hit${hitPreview}`);
      }
      lines.push("");
      if (typeof cfg.extraMarkdownLines === "function") {
        lines.push(...cfg.extraMarkdownLines(store.state));
      }
      lines.push(
        `## Priority Chunks to Reuse Tomorrow`,
        ...(reviewList.length ? reviewList.map(r => `- ${r}`) : ["- (Bookmark or mark chunks during review)"]),
        "",
        `## Mastered Chunks (${mastered.length}/${chunks.length})`,
        mastered.length ? mastered.map(m => `- ${m}`).join("\n") : "- (Complete the Flashcard Sprint)",
        "",
        `## ${cfg.journalHeading || "My 3 Personal Output Sentences"}`,
        `1. ${(store.state.journal && store.state.journal.j1) || "(not written yet)"}`,
        `2. ${(store.state.journal && store.state.journal.j2) || "(not written yet)"}`,
        `3. ${(store.state.journal && store.state.journal.j3) || "(not written yet)"}`
      );
      return lines.join("\n");
    }

    function getMarkdown() {
      return typeof cfg.buildMarkdown === "function" ? cfg.buildMarkdown(store.state) : buildDefaultMarkdown();
    }

    function updatePreview() {
      const pre = document.getElementById("mdPreview");
      if (pre) pre.textContent = getMarkdown();
    }

    store.onSave(updatePreview);

    const copyBtn = document.getElementById("copyMdBtn");
    if (copyBtn) {
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(getMarkdown());
          copyBtn.textContent = "Copied!";
          setTimeout(() => { copyBtn.textContent = "Copy Markdown"; }, 1800);
        } catch {
          copyBtn.textContent = "Select manually";
        }
      });
    }

    const dlBtn = document.getElementById("downloadMdBtn");
    if (dlBtn) {
      dlBtn.addEventListener("click", () => {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([getMarkdown()], { type: "text/markdown;charset=utf-8" }));
        a.download = `${store.lessonDate}_Oral-English-Study-Note.md`;
        a.click();
      });
    }

    // Mount unified "Mark Lesson Complete" toggle in Part B footer so Dashboard syncs live
    const panels = document.querySelectorAll(".module-panel");
    const lastPanel = panels[panels.length - 1];
    const lastFooter = lastPanel && lastPanel.querySelector(".module-footer");
    if (lastFooter && !document.getElementById("lessonCompleteToggleBtn")) {
      const doneBtn = document.createElement("button");
      doneBtn.id = "lessonCompleteToggleBtn";
      doneBtn.type = "button";
      doneBtn.className = "btn";
      function refreshDoneBtn() {
        const done = store.isCompleted();
        doneBtn.className = "btn " + (done ? "good" : "primary");
        doneBtn.textContent = done ? "✓ Completed (Synced to Dashboard)" : "Mark Lesson Complete";
      }
      doneBtn.addEventListener("click", () => {
        const next = !store.isCompleted();
        if (next && lastPanel) store.state.doneModules[lastPanel.id] = true;
        store.setCompleted(next);
        document.querySelectorAll(".nav-tab").forEach(btn => {
          btn.classList.toggle("done", Boolean(store.state.doneModules[btn.dataset.tab]));
        });
        refreshDoneBtn();
      });
      store.onSave(refreshDoneBtn);
      refreshDoneBtn();
      lastFooter.appendChild(doneBtn);
    }

    updatePreview();
    return { updatePreview, getMarkdown };
  }

  // 1-Call Orchestrator for Standard Daily Lessons
  function initStandard(config) {
    initTheme();
    initSessionTimer();
    const store = createStore(config.lessonDate, config.stateDefaults);
    const mic = createMicController();
    const warmups = mountWarmups(store, config.warmups, config.warmupOpts);
    const dialogue = mountDialogue(config.dialogue, config.dialogueOpts);
    const quiz = mountQuiz(config.quiz, config.quizOpts);
    const chunks = mountChunks(store, config.chunks, config.chunkOpts);
    const shadowing = mountShadowing(config.shadowing, mic, config.shadowingOpts);
    const roleplay = mountRolePlay(config.roleplay, mic, config.roleplayOpts);
    const ielts = mountIelts(store, config.auditItems, Object.assign({ targetChunks: config.chunks }, config.ieltsOpts));
    const flashcards = mountFlashcards(store, config.flashcards || config.chunks, config.flashcardOpts);
    const journal = mountJournalAndMarkdown(store, {
      topic: config.topic,
      chunks: config.chunks,
      auditItems: config.auditItems,
      journalHeading: config.journalHeading,
      extraMarkdownLines: config.extraMarkdownLines,
      buildMarkdown: config.buildMarkdown
    });

    const reviewTabId = config.reviewTabId || "m7";
    const nav = mountNav(store, {
      onTabChange(tabId) {
        if (tabId === reviewTabId) {
          flashcards.render();
          journal.updatePreview();
        }
        if (typeof config.onTabChange === "function") config.onTabChange(tabId);
      }
    });
    nav.activateTab(config.initialTab || "m1");

    return { store, mic, nav, warmups, dialogue, quiz, chunks, shadowing, roleplay, ielts, flashcards, journal };
  }

  window.LessonCore = {
    getProfile,
    storagePrefix,
    sanitizeInlineHtml,
    fmtClock,
    stopAudio,
    speakText,
    matchChunksInText,
    analyzeSpeech,
    createSpeechCoach,
    mountSpeechCoachBox,
    initTheme,
    initSessionTimer,
    createStore,
    createMicController,
    mountNav,
    mountWarmups,
    mountDialogue,
    mountQuiz,
    mountChunks,
    mountShadowing,
    mountRolePlay,
    mountIelts,
    mountFlashcards,
    mountJournalAndMarkdown,
    initStandard
  };
})();
