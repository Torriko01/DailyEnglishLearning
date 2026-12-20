/**
 * Oral English Studio — Shared Audio Engine v2
 * Priority:
 *   1. Pre-rendered Studio Neural MP3 (via window.LESSON_AUDIO_MANIFEST, works offline over file://)
 *   2. Ranked Neural Browser Voices (Edge Online Natural > macOS Premium/Enhanced/Siri > Google Cloud > clean fallback)
 *   3. Interactive Voice Picker + Upgrade Guide popover
 */
(function () {
  const PREF_KEY = "oral_english_voice_prefs_v2";
  const BLACKLIST_RE = /\b(albert|bad news|bahh|bells|boing|bubbles|cellos|eddy|flo|fred|good news|grandma|grandpa|jester|junior|kathy|organ|ralph|reed|rocko|sandy|shelley|superstar|trinoids|whisper|wobble|zarvox)\b/i;

  function loadPrefs() {
    try { return JSON.parse(localStorage.getItem(PREF_KEY) || "{}"); } catch { return {}; }
  }
  function savePrefs(p) {
    try { localStorage.setItem(PREF_KEY, JSON.stringify(p)); } catch {}
  }

  let voices = [];
  let currentHtmlAudio = null;
  let activeAbort = false;
  const prefs = loadPrefs();

  const FEMALE_VOICE_RE = /\b(ava|zoe|allison|samantha|sonia|jenny|aria|karen|serena|moira|tessa|kate|libby|maisie|natasha|stephanie|emma|heart|nicole|sarah|female)\b/i;
  const MALE_VOICE_RE = /\b(andrew|guy|ryan|daniel|alex|jamie|oliver|evan|tom|william|george|lewis|michael|liam|chris|eric|roger|male)\b/i;

  function scoreVoice(v, targetLang, gender) {
    if (!v || !v.lang) return -999;
    const langNorm = v.lang.replace("_", "-").toLowerCase();
    const tgtNorm = (targetLang || "en-US").replace("_", "-").toLowerCase();
    if (!langNorm.startsWith("en")) return -500;
    if (BLACKLIST_RE.test(v.name)) return -200;

    let score = 0;
    if (langNorm === tgtNorm) score += 40;
    else if (langNorm.startsWith(tgtNorm.slice(0, 2))) score += 10;

    const n = v.name;
    if (/online\s*\(natural\)/i.test(n) || /neural/i.test(n)) score += 120;
    else if (/\(premium\)/i.test(n)) score += 105;
    else if (/\(enhanced\)/i.test(n) || /\bsiri\b/i.test(n)) score += 95;
    else if (/google\s+(us|uk)/i.test(n)) score += 80;
    else if (/natural/i.test(n)) score += 75;
    else if (/(ava|zoe|allison|tom|evan|jamie|serena|oliver|stephanie|karen|moira|tessa)/i.test(n)) score += 35;
    else if (/(samantha|daniel|alex)/i.test(n)) score += 20;

    // Prefer non-local cloud neural voices in Chrome/Edge when available
    if (v.localService === false && /microsoft|google/i.test(n)) score += 15;

    if (gender === "female") {
      if (FEMALE_VOICE_RE.test(n)) score += 60;
      else if (MALE_VOICE_RE.test(n)) score -= 60;
    } else if (gender === "male") {
      if (MALE_VOICE_RE.test(n)) score += 60;
      else if (FEMALE_VOICE_RE.test(n)) score -= 60;
    }
    return score;
  }

  function loadVoices() {
    if (!("speechSynthesis" in window)) return [];
    voices = (window.speechSynthesis.getVoices() || []).filter(v => v.lang && v.lang.toLowerCase().startsWith("en"));
    return voices;
  }

  function refreshVoices() {
    loadVoices();
    updateQualityBadge();
    return voices;
  }

  function getBestVoice(targetLang, speakerVariant, gender) {
    if (!voices.length) loadVoices();
    const lang = targetLang || getSelectedAccent();

    // User manual override for this accent (only when no explicit gender mismatch)
    const manualName = prefs["voice_" + lang];
    if (manualName && !speakerVariant && !gender) {
      const found = voices.find(v => v.name === manualName);
      if (found) return found;
    }

    const ranked = voices
      .map(v => ({ v, s: scoreVoice(v, lang, gender) }))
      .filter(x => x.s > -100)
      .sort((a, b) => b.s - a.s);

    if (!ranked.length) return voices[0] || null;
    if (speakerVariant && ranked.length > 1 && ranked[1].s >= ranked[0].s - 25) {
      return ranked[1].v;
    }
    return ranked[0].v;
  }

  function getVoiceTier(v) {
    if (!v) return { label: "No Voice", tier: "low" };
    const n = v.name;
    if (/online\s*\(natural\)|neural/i.test(n)) return { label: "Neural Online", tier: "high" };
    if (/\(premium\)/i.test(n)) return { label: "Apple Premium", tier: "high" };
    if (/\(enhanced\)|\bsiri\b/i.test(n)) return { label: "Apple Enhanced", tier: "high" };
    if (/google/i.test(n)) return { label: "Google Cloud", tier: "mid" };
    return { label: "Compact TTS", tier: "low" };
  }

  function getSelectedAccent() {
    const el = document.getElementById("accentSelect");
    return (el && el.value) || "en-US";
  }

  function getSelectedSpeed() {
    const el = document.getElementById("speedSelect");
    return parseFloat((el && el.value) || "1.0") || 1.0;
  }

  function hasStudioManifest() {
    const m = window.LESSON_AUDIO_MANIFEST;
    return Boolean(m && typeof m === "object" && Object.keys(m).length > 0);
  }

  function stop() {
    activeAbort = true;
    if (currentHtmlAudio) {
      try {
        currentHtmlAudio.pause();
        currentHtmlAudio.currentTime = 0;
      } catch {}
      currentHtmlAudio = null;
    }
    if ("speechSynthesis" in window) {
      try { window.speechSynthesis.cancel(); } catch {}
    }
    document.querySelectorAll(".dialogue-line.speaking").forEach(el => el.classList.remove("speaking"));
  }

  function normalizeForProsody(text) {
    return String(text || "")
      .replace(/\s*—\s*/g, ", ")
      .replace(/\s*–\s*/g, ", ")
      .replace(/\.{3}/g, ", ");
  }

  function playMp3(src, rate, onEnd, onFail) {
    const audio = new Audio(src);
    audio.preservesPitch = true;
    audio.mozPreservesPitch = true;
    audio.webkitPreservesPitch = true;
    audio.playbackRate = rate;
    currentHtmlAudio = audio;

    let settled = false;
    const finish = (ok) => {
      if (settled) return;
      settled = true;
      if (currentHtmlAudio === audio) currentHtmlAudio = null;
      if (ok) { if (onEnd) onEnd(); }
      else { if (onFail) onFail(); }
    };

    audio.addEventListener("ended", () => finish(true), { once: true });
    audio.addEventListener("error", () => finish(false), { once: true });
    const p = audio.play();
    if (p && typeof p.catch === "function") {
      p.catch(() => finish(false));
    }
  }

  function speakWebSpeech(text, opts, onEnd) {
    if (!("speechSynthesis" in window)) {
      if (onEnd) onEnd();
      return;
    }
    window.speechSynthesis.cancel();
    const lang = (opts && opts.lang) || getSelectedAccent();
    const speed = (opts && opts.rate) || getSelectedSpeed();
    const voice = getBestVoice(lang, opts && opts.speakerVariant, opts && opts.gender);
    const tier = getVoiceTier(voice).tier;

    const u = new SpeechSynthesisUtterance(normalizeForProsody(text));
    u.lang = lang;
    // Compact macOS voices sound frantic at 1.0; slight tempering makes them clearer
    u.rate = tier === "low" ? Math.max(0.75, speed * 0.94) : speed;
    u.pitch = (opts && typeof opts.pitch === "number") ? opts.pitch : 1.0;
    if (voice) u.voice = voice;
    if (onEnd) {
      u.onend = onEnd;
      u.onerror = onEnd;
    }
    window.speechSynthesis.speak(u);
  }

  function isStudioModeActive() {
    return hasStudioManifest() && prefs.mode !== "browser";
  }

  function syncTopbarAccentControl() {
    const sel = document.getElementById("accentSelect");
    if (!sel) return;
    // Drop any legacy AU option if present
    Array.from(sel.options).forEach(opt => {
      if (String(opt.value).toLowerCase() === "en-au") opt.remove();
    });
    const studioLocked = isStudioModeActive();
    sel.style.display = studioLocked ? "none" : "";
    sel.disabled = studioLocked;
    sel.title = studioLocked
      ? "Studio Neural Cast (US + UK) active — switch to Browser TTS in Voice Studio to override accent"
      : "Choose browser TTS accent (US or UK)";
  }

  function lookupMp3(clipId, text) {
    if (!isStudioModeActive()) return null;
    const manifest = window.LESSON_AUDIO_MANIFEST || null;
    if (clipId && manifest && manifest[clipId]) return manifest[clipId];
    const byText = window.LESSON_AUDIO_BY_TEXT || null;
    if (text && byText) {
      const key = String(text).trim().replace(/\s+/g, " ");
      if (byText[key]) return byText[key];
    }
    return null;
  }

  /**
   * Play speech by clipId or exact text (prefers Studio Neural MP3 if available),
   * otherwise falls back to ranked Neural Web Speech.
   * Backward compatible with speakText(text, overrideLang, onEnd) AND speak({ text, clipId, lang, speakerVariant, onEnd })
   */
  function speak(arg1, overrideLang, onEnd) {
    stop();
    activeAbort = false;

    let opts = {};
    if (typeof arg1 === "string") {
      opts = { text: arg1, lang: overrideLang, onEnd };
    } else if (arg1 && typeof arg1 === "object") {
      opts = arg1;
    }

    const done = () => {
      if (typeof opts.onEnd === "function") opts.onEnd();
    };

    const rate = opts.rate || getSelectedSpeed();
    const mp3Path = lookupMp3(opts.clipId, opts.text);

    if (mp3Path) {
      playMp3(mp3Path, rate, done, () => {
        if (!activeAbort) speakWebSpeech(opts.text, opts, done);
      });
      return;
    }

    speakWebSpeech(opts.text, opts, done);
  }

  function playSequence(items, gapMs, onLineStart, onLineEnd, onComplete) {
    stop();
    activeAbort = false;
    let i = 0;

    function next() {
      if (activeAbort || i >= items.length) {
        if (!activeAbort && onComplete) onComplete();
        return;
      }
      const idx = i;
      const item = items[idx];
      if (onLineStart) onLineStart(idx, item);

      const finishLine = () => {
        if (onLineEnd) onLineEnd(idx, item);
        i++;
        if (!activeAbort && i < items.length) {
          setTimeout(next, gapMs != null ? gapMs : 320);
        } else if (!activeAbort && onComplete) {
          onComplete();
        }
      };

      const rate = getSelectedSpeed();
      const mp3Path = lookupMp3(item.clipId, item.text);
      if (mp3Path) {
        playMp3(mp3Path, rate, finishLine, () => {
          if (!activeAbort) speakWebSpeech(item.text, item, finishLine);
        });
      } else {
        speakWebSpeech(item.text, item, finishLine);
      }
    }
    next();
  }

  function loopPhrase(opts, times, gapMs) {
    const n = times || 3;
    const seq = Array.from({ length: n }, () => Object.assign({}, opts));
    playSequence(seq, gapMs != null ? gapMs : 650);
  }

  // Voice Studio UI Popover injected cleanly into .topbar-controls
  let modalEl = null;

  function updateQualityBadge() {
    syncTopbarAccentControl();
    const btn = document.getElementById("voiceStudioBtn");
    if (!btn) return;
    if (isStudioModeActive()) {
      btn.textContent = "Audio: Studio Neural (US+UK)";
      btn.title = "Pre-rendered Kokoro-82M US + UK character cast active. Click to inspect or switch to Browser TTS.";
      btn.classList.add("active");
      btn.style.borderColor = "var(--green)";
      btn.style.color = "var(--green)";
      return;
    }
    const v = getBestVoice(getSelectedAccent());
    const info = getVoiceTier(v);
    btn.classList.remove("active");
    btn.textContent = hasStudioManifest() ? "Browser TTS: " + info.label : "Voice: " + info.label;
    btn.title = "Browser TTS active (follows topbar US/UK accent picker). Click to switch back to Studio Neural.";
    if (info.tier === "high") {
      btn.style.borderColor = "var(--green)";
      btn.style.color = "var(--green)";
    } else if (info.tier === "mid") {
      btn.style.borderColor = "var(--accent)";
      btn.style.color = "var(--accent)";
    } else {
      btn.style.borderColor = "var(--amber)";
      btn.style.color = "var(--amber)";
    }
  }

  function openVoiceStudio() {
    refreshVoices();
    if (!modalEl) {
      modalEl = document.createElement("div");
      modalEl.id = "voiceStudioModal";
      modalEl.style.cssText = [
        "position:fixed", "inset:0", "z-index:999", "background:rgba(6,10,16,0.72)",
        "display:flex", "align-items:center", "justify-content:center", "padding:16px"
      ].join(";");
      modalEl.addEventListener("click", (e) => {
        if (e.target === modalEl) modalEl.style.display = "none";
      });
      document.body.appendChild(modalEl);
    }

    const studioAvailable = hasStudioManifest();
    const studioActive = isStudioModeActive();
    const accents = [
      { code: "en-US", label: "US English (Primary)" },
      { code: "en-GB", label: "UK English (Mix)" }
    ];

    const bestUs = getBestVoice("en-US");
    const usTier = getVoiceTier(bestUs);

    const rowsHtml = accents.map(a => {
      const candidates = voices
        .map(v => ({ v, s: scoreVoice(v, a.code) }))
        .filter(x => x.s > -100)
        .sort((x, y) => y.s - x.s);
      const selected = prefs["voice_" + a.code] || (candidates[0] ? candidates[0].v.name : "");
      return `
        <div style="margin-bottom:12px;">
          <label style="display:block; font-size:0.82rem; color:var(--muted); margin-bottom:4px;">${a.label}</label>
          <div style="display:flex; gap:8px; align-items:center;">
            <select class="select" data-vpick="${a.code}" style="flex:1; max-width:100%;">
              ${candidates.length ? candidates.map(x => `<option value="${x.v.name.replace(/"/g, "&quot;")}" ${x.v.name === selected ? "selected" : ""}>${x.v.name} (${x.v.lang}) — ${getVoiceTier(x.v).label}</option>`).join("") : "<option>No browser English voices found</option>"}
            </select>
            <button class="btn" type="button" data-vtest="${a.code}">Test</button>
          </div>
        </div>
      `;
    }).join("");

    modalEl.innerHTML = `
      <div style="background:var(--surface); border:1px solid var(--border); border-radius:16px; max-width:560px; width:100%; padding:22px; box-shadow:0 20px 50px rgba(0,0,0,0.45);">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
          <h3 style="font-size:1.1rem;">Voice &amp; Audio Studio (US + UK)</h3>
          <button class="btn" id="closeVoiceModal" type="button" style="padding:4px 10px;">Close</button>
        </div>
        ${studioAvailable ? `
          <div style="display:flex; gap:8px; margin-bottom:12px; flex-wrap:wrap;">
            <button class="btn ${studioActive ? "primary" : ""}" id="modeStudioBtn" type="button">Studio Neural Cast (US + UK)</button>
            <button class="btn ${!studioActive ? "primary" : ""}" id="modeBrowserBtn" type="button">Browser TTS (Accent Override)</button>
          </div>
        ` : ""}
        ${studioActive
          ? `<div style="background:var(--green-soft); color:var(--green); padding:10px 12px; border-radius:10px; font-size:0.86rem; margin-bottom:14px;">
               <strong>Studio Neural Audio Locked:</strong> Playing locally synthesized Kokoro-82M human-grade clips tailored to each speaker's US/UK accent &amp; gender. Speed control stays active; switch to <em>Browser TTS</em> above only if you want to override accents manually.
             </div>`
          : `<div style="background:${usTier.tier === 'low' ? 'var(--amber-soft)' : 'var(--accent-soft)'}; color:${usTier.tier === 'low' ? 'var(--amber)' : 'var(--accent)'}; padding:10px 12px; border-radius:10px; font-size:0.85rem; margin-bottom:14px;">
               <strong>Browser TTS Active (${usTier.label}):</strong> Topbar US / UK accent selector is now unlocked. ${usTier.tier === "low"
                 ? "For higher-quality local speech, switch back to Studio Neural Cast above or install macOS Premium voices."
                 : "You can fine-tune or test specific US / UK voices below."}
             </div>`
        }
        ${rowsHtml}
        <div style="display:flex; justify-content:space-between; align-items:center; margin-top:14px; padding-top:12px; border-top:1px solid var(--border);">
          <button class="btn" id="resetVoicePrefs" type="button">Reset Auto-Best</button>
          <span style="font-size:0.78rem; color:var(--muted);">Preferences sync across all lessons.</span>
        </div>
      </div>
    `;
    modalEl.style.display = "flex";

    modalEl.querySelector("#closeVoiceModal").addEventListener("click", () => { modalEl.style.display = "none"; });
    const msBtn = modalEl.querySelector("#modeStudioBtn");
    if (msBtn) msBtn.addEventListener("click", () => {
      prefs.mode = "studio";
      savePrefs(prefs);
      updateQualityBadge();
      openVoiceStudio();
    });
    const mbBtn = modalEl.querySelector("#modeBrowserBtn");
    if (mbBtn) mbBtn.addEventListener("click", () => {
      prefs.mode = "browser";
      savePrefs(prefs);
      updateQualityBadge();
      openVoiceStudio();
    });
    modalEl.querySelector("#resetVoicePrefs").addEventListener("click", () => {
      delete prefs["voice_en-US"];
      delete prefs["voice_en-GB"];
      delete prefs["voice_en-AU"];
      prefs.mode = "studio";
      savePrefs(prefs);
      updateQualityBadge();
      openVoiceStudio();
    });
    modalEl.querySelectorAll("[data-vpick]").forEach(sel => {
      sel.addEventListener("change", () => {
        prefs["voice_" + sel.dataset.vpick] = sel.value;
        savePrefs(prefs);
        updateQualityBadge();
      });
    });
    modalEl.querySelectorAll("[data-vtest]").forEach(btn => {
      btn.addEventListener("click", () => {
        const code = btn.dataset.vtest;
        speakWebSpeech(
          "Honestly, taking time to soak in the neighborhood rhythm makes the whole trip stick with you.",
          { lang: code }
        );
      });
    });
  }

  function mountControls() {
    const controls = document.querySelector(".topbar-controls");
    if (!controls || document.getElementById("voiceStudioBtn")) return;
    const btn = document.createElement("button");
    btn.id = "voiceStudioBtn";
    btn.type = "button";
    btn.className = "btn";
    btn.title = "Inspect active neural audio or select browser voice";
    btn.textContent = "Voice Studio";
    btn.addEventListener("click", openVoiceStudio);
    const themeBtn = document.getElementById("themeBtn");
    if (themeBtn) controls.insertBefore(btn, themeBtn);
    else controls.appendChild(btn);
    updateQualityBadge();
  }

  if ("speechSynthesis" in window) {
    window.speechSynthesis.onvoiceschanged = refreshVoices;
  }

  window.OralAudio = {
    speak,
    stop,
    playSequence,
    loopPhrase,
    openVoiceStudio,
    refreshVoices,
    hasStudioManifest
  };

  // Expose drop-in global helpers
  window.speakText = function (text, overrideLang, onEnd) {
    speak(text, overrideLang, onEnd);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => { refreshVoices(); mountControls(); });
  } else {
    refreshVoices();
    mountControls();
  }
})();
