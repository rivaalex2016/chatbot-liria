const chatEl = document.getElementById("chat");
const form = document.getElementById("form");
const input = document.getElementById("input");
const newChatBtn = document.getElementById("newChatBtn");
const sessionIdView = document.getElementById("sessionIdView");
const voiceWriteBtn = document.getElementById("voiceWriteBtn");
const voiceChatBtn = document.getElementById("voiceChatBtn");
const actionsDefault = document.getElementById("actionsDefault"); 
const cancelBtn = document.getElementById("cancelBtn");          
const overlay = document.getElementById("overlay");
const dictationModal = document.getElementById("dictationModal");
const dictationBackdrop = document.getElementById("dictationBackdrop");
const closeDictationBtn = document.getElementById("closeDictationBtn");
const acceptDictationBtn = document.getElementById("acceptDictationBtn");
const rejectDictationBtn = document.getElementById("rejectDictationBtn");
const dictationTextEl = document.getElementById("dictationText");
const dictationStatusEl = document.getElementById("dictationStatus");
const THEME_KEY = "liris_theme";
const MODEL_PREF_KEY = "liris_model_pref";
const TTFT_STORE_KEY = "liris_ttft_stats_v1";
const TTFT_DEFAULTS = {
  openai: 6,
  deepseek: 10,
  gemini: 5
};

function _ttftKey(provider, model){
  return `${(provider||"openai").toLowerCase()}|${(model||"").toLowerCase()}`;
}

function loadTTFTStats(){
  try { return JSON.parse(localStorage.getItem(TTFT_STORE_KEY) || "{}") || {}; }
  catch { return {}; }
}

function saveTTFTStats(stats){
  try { localStorage.setItem(TTFT_STORE_KEY, JSON.stringify(stats || {})); } catch {}
}

function updateTTFT(provider, model, measuredSeconds){
  const stats = loadTTFTStats();
  const key = _ttftKey(provider, model);
  const prev = stats[key]?.ema;

  const alpha = 0.25; 
  const ema = (typeof prev === "number")
    ? (prev * (1 - alpha) + measuredSeconds * alpha)
    : measuredSeconds;

  stats[key] = { ema, last: measuredSeconds, n: (stats[key]?.n || 0) + 1 };
  saveTTFTStats(stats);
  return ema;
}

function predictTTFT(provider, model){
  const stats = loadTTFTStats();
  const key = _ttftKey(provider, model);
  const ema = stats[key]?.ema;

  if (typeof ema === "number" && isFinite(ema) && ema > 0) return ema;

  const p = (provider || "openai").toLowerCase();
  return TTFT_DEFAULTS[p] ?? 8;
}

function startEstimatedCountdown(assistantObj, predictedSeconds){
  if (!assistantObj?.timeEl) return null;

  let remaining = Math.max(1, Math.min(60, Math.round(predictedSeconds)));

  assistantObj.timeEl.hidden = false;
  assistantObj.timeEl.textContent = `Tiempo de respuesta estimado: ${remaining}s`;

  const id = setInterval(() => {
    remaining -= 1;
    if (remaining <= 0) remaining = 0;
    assistantObj.timeEl.textContent = `Tiempo de respuesta estimado: ${remaining}s`;
  }, 1000);

  return id;
}

function stopEstimatedCountdown(assistantObj, id){
  try { clearInterval(id); } catch {}
  if (assistantObj?.timeEl) assistantObj.timeEl.hidden = true;
}

function setVars(vars){
  const root = document.documentElement;
  for (const [k,v] of Object.entries(vars)) {
    root.style.setProperty(k, v);
  }
}

function applyTheme(mode){
  const light = {
    "--bg": "#ffffff",
    "--panel": "#f6f7fb",
    "--panel2": "#ffffff",
    "--border": "#e6e8ef",
    "--text": "#0b1220",
    "--muted": "#55657e",
    "--bubble": "#ffffff",
    "--shadow": "0 10px 30px rgba(0,0,0,.10)"
  };

  const dark = {
    "--bg": "#0b0f17",
    "--panel": "#0f1623",
    "--panel2": "#0c1220",
    "--border": "#1f2a3d",
    "--text": "#e8eefc",
    "--muted": "#9fb0d0",
    "--bubble": "#121b2b",
    "--shadow": "0 10px 30px rgba(0,0,0,.35)"
  };

  setVars(mode === "dark" ? dark : light);
  localStorage.setItem(THEME_KEY, mode);

  document.body.classList.toggle("theme-dark", mode === "dark");
  updateThemeControls(mode);
}

function getModelPref(){
  try {
    const raw = localStorage.getItem(MODEL_PREF_KEY);
    if (!raw) return null;
    const obj = JSON.parse(raw);
    if (!obj || typeof obj !== "object") return null;
    if (!obj.provider || !obj.model) return null;
    return obj;
  } catch {
    return null;
  }
}

function setModelPref(provider, model){
  const pref = { provider, model };
  localStorage.setItem(MODEL_PREF_KEY, JSON.stringify(pref));
  updateModelUI(pref);
}

function ensureDefaultModelPref(){
  const current = getModelPref();
  if (current) return current;
  const def = { provider: "openai", model: "gpt-5.2-thinking" };
  localStorage.setItem(MODEL_PREF_KEY, JSON.stringify(def));
  return def;
}

function providerFromButton(btn){
  const submenu = btn.closest(".settings-submenu");
  if (!submenu) return null;

  if (submenu.id === "geminiMenu") return "gemini";
  if (submenu.id === "deepseekMenu") return "deepseek";
  if (submenu.id === "chatgptMenu") return "openai";
  return null;
}

function updateModelUI(pref){
  const sub = document.querySelector(".settings-sub");
  if (sub && pref?.model) {
    sub.textContent = `Tema y modelo • ${pref.model}`;
  }

  document.querySelectorAll(".settings-subitem").forEach((b) => {
    const isActive = (b.textContent || "").trim() === pref?.model;
    b.setAttribute("aria-current", isActive ? "true" : "false");
  });
}

const __prefInit = ensureDefaultModelPref();
updateModelUI(__prefInit);

function uuid() {
  return "sess-" + Math.random().toString(16).slice(2) + "-" + Date.now().toString(16);
}
let sessionId = localStorage.getItem("liris_session_id") || uuid();
localStorage.setItem("liris_session_id", sessionId);
if (sessionIdView) sessionIdView.textContent = sessionId;

function scrollToBottom() {
  if (!chatEl) return;
  chatEl.scrollTop = chatEl.scrollHeight;
}

function setComposerBusy(isBusy) {
  if (actionsDefault) actionsDefault.style.display = isBusy ? "none" : "flex";
  if (cancelBtn) cancelBtn.hidden = !isBusy;
  if (input) input.disabled = isBusy;
}


let currentUtterance = null;     
let currentSpeakingMsgId = null;  

/* Copiar */
function createActionsBar(text, msgId) {
  const bar = document.createElement("div");
  bar.className = "msg-actions";

  const copyBtn = document.createElement("button");
  copyBtn.className = "icon-btn";
  copyBtn.type = "button";
  copyBtn.textContent = "Copiar";
  copyBtn.onclick = async () => {
    try {
      await navigator.clipboard.writeText(text);
      copyBtn.textContent = "✓";
      setTimeout(() => (copyBtn.textContent = "Copiar"), 900);
    } catch {
      copyBtn.textContent = "Error";
      setTimeout(() => (copyBtn.textContent = "Copiar"), 900);
    }
  };

  const voiceBtn = document.createElement("button");
  voiceBtn.className = "icon-btn";
  voiceBtn.type = "button";
  voiceBtn.title = "Silenciar / Reproducir esta respuesta";
  voiceBtn.textContent = "🔊";
  voiceBtn.dataset.muted = "0";

  voiceBtn.onclick = () => {
    const isMuted = voiceBtn.dataset.muted === "1";

    if (!isMuted) {
      if (currentSpeakingMsgId === msgId) {
        try { window.speechSynthesis.cancel(); } catch {}
      }
      voiceBtn.dataset.muted = "1";
      voiceBtn.textContent = "🔇";
      return;
    }

    voiceBtn.dataset.muted = "0";
    voiceBtn.textContent = "🔊";
    speak(text, msgId);
  };

  bar.appendChild(copyBtn);
  bar.appendChild(voiceBtn);
  return bar;
}

function addSingleDotTyping() {
  const wrap = document.createElement("div");
  wrap.className = "msg assistant";
  wrap.dataset.typing = "1";

  const role = document.createElement("span");
  role.className = "role";
  role.textContent = "Liris";

  const textEl = document.createElement("div");
  textEl.className = "text";

  const dot = document.createElement("span");
  dot.className = "typing-dot";
  dot.textContent = "•";

  textEl.appendChild(dot);
  wrap.appendChild(role);
  wrap.appendChild(textEl);

  chatEl.appendChild(wrap);
  scrollToBottom();

  return {
    remove() {
      wrap.remove();
    }
  };
}

function parseSources(text) {
  const regex = /\[([^\]|]+)\s*\|\s*([^\]]+)\]/g;
  const found = [];
  let match;
  while ((match = regex.exec(text))) {
    found.push({ file: match[1].trim(), page: match[2].trim() });
  }
  return found;
}

function createSourcesDisclosure(sources) {
  const details = document.createElement("details");
  details.className = "sources-disclosure";

  const summary = document.createElement("summary");
  summary.className = "sources-summary";
  summary.textContent = `Fuentes (${sources.length})`;
  details.appendChild(summary);

  const list = document.createElement("div");
  list.className = "sources-list";

  sources.forEach((s) => {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "sources-row";
    row.innerHTML = `
      <span class="sources-file">${s.file}</span>
      <span class="sources-page">${s.page}</span>
    `;
    row.addEventListener("click", async () => {
  const pageNum = String(s.page || "").match(/\d+/)?.[0] || "";
  const url = `/api/source?file=${encodeURIComponent(s.file)}&page=${encodeURIComponent(pageNum)}`;

  try {
    window.open(url, "_blank", "noopener,noreferrer");
  } catch {}

  try {
    await navigator.clipboard.writeText(`[${s.file} | ${s.page}]`);
    row.classList.add("copied");
    setTimeout(() => row.classList.remove("copied"), 700);
  } catch {}
});

    list.appendChild(row);
  });

  details.appendChild(list);
  return details;
}

function addAssistantMessageStreaming() {
  const wrap = document.createElement("div");
  wrap.className = "msg assistant";
  wrap.dataset.msgId = "m-" + Math.random().toString(16).slice(2) + "-" + Date.now().toString(16);
  const role = document.createElement("span");
  role.className = "role";
  role.textContent = "Liris";
  const textEl = document.createElement("div");
  textEl.className = "text";
  const dot = document.createElement("span");
  dot.className = "typing-dot";
  dot.textContent = "•";
  textEl.appendChild(dot);
  wrap.appendChild(role);
  const timeEl = document.createElement("div");
  timeEl.className = "response-time";
  timeEl.hidden = true;
  wrap.appendChild(timeEl);
  wrap.appendChild(textEl);
  chatEl.appendChild(wrap);
  scrollToBottom();
  let hasFirstChunk = false;

  return {
    msgId: wrap.dataset.msgId,
    timeEl,
    update(rawText) {
      if (!hasFirstChunk) {
        textEl.innerHTML = "";
        hasFirstChunk = true;
      }
      const html = DOMPurify.sanitize(marked.parse(rawText));
      textEl.innerHTML = html;
      scrollToBottom();
    },
    finalize(fullText) {
      if (!hasFirstChunk) {
        textEl.textContent = "—";
      }
      wrap.appendChild(createActionsBar(fullText, wrap.dataset.msgId));

      const sources = parseSources(fullText);
      if (sources.length) {
        wrap.appendChild(createSourcesDisclosure(sources));
      }
    }
  };
}

function addUserMessage(text) {
  const wrap = document.createElement("div");
  wrap.className = "msg user";

  const role = document.createElement("span");
  role.className = "role";
  role.textContent = "Tú";

  const textEl = document.createElement("div");
  textEl.className = "text";
  textEl.textContent = text;

  wrap.appendChild(role);
  wrap.appendChild(textEl);
  chatEl.appendChild(wrap);

  scrollToBottom();
}

let currentAbortController = null;
let isStreaming = false;

async function sendMessageStream(message) {
  if (isStreaming) return;

  isStreaming = true;
  setComposerBusy(true);

  const assistant = addAssistantMessageStreaming();
  currentAbortController = new AbortController();
  const pref = ensureDefaultModelPref();
  const t0 = performance.now();
  const predicted = predictTTFT(pref.provider, pref.model);
  let countdownId = startEstimatedCountdown(assistant, predicted);
  let gotFirstChunk = false;

  let res;
  try {
    res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        message,
        provider: pref.provider,
        model: pref.model
      }),
      signal: currentAbortController.signal
    });
  } catch (err) {
    stopEstimatedCountdown(assistant, countdownId);

    isStreaming = false;
    currentAbortController = null;
    setComposerBusy(false);

    if (err?.name === "AbortError") {
      assistant.update("⛔ Respuesta cancelada.");
      assistant.finalize("⛔ Respuesta cancelada.");
      return;
    }
    assistant.update("⚠️ No se pudo conectar al servidor.");
    return;
  }

  if (!res.ok || !res.body) {
    stopEstimatedCountdown(assistant, countdownId);

    isStreaming = false;
    currentAbortController = null;
    setComposerBusy(false);
    assistant.update("⚠️ Error al responder.");
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let fullText = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      if (!gotFirstChunk) {
        gotFirstChunk = true;
        stopEstimatedCountdown(assistant, countdownId);

        const ttftSeconds = (performance.now() - t0) / 1000;
        updateTTFT(pref.provider, pref.model, ttftSeconds);
      }

      const chunk = decoder.decode(value, { stream: true });
      fullText += chunk;
      assistant.update(fullText);
    }
  } catch (err) {
    stopEstimatedCountdown(assistant, countdownId);

    if (err?.name === "AbortError") {
      assistant.update("⛔ Respuesta cancelada.");
    } else {
      assistant.update("⚠️ Se interrumpió la respuesta.");
    }
  }

  stopEstimatedCountdown(assistant, countdownId);
  assistant.finalize(fullText || "⛔ Respuesta cancelada.");
  if (fullText && fullText.trim()) speak(fullText, assistant.msgId);

  isStreaming = false;
  currentAbortController = null;
  setComposerBusy(false);
}

if (cancelBtn) {
  cancelBtn.addEventListener("click", () => {
    if (currentAbortController) {
      try { currentAbortController.abort(); } catch {}
    }
  });
}

if (form) {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const message = input.value.trim();
    if (!message) return;

    addUserMessage(message);
    input.value = "";
    input.style.height = "auto";

    await sendMessageStream(message);
  });
}

if (input) {
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      form?.requestSubmit();
    }
  });

  input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 180) + "px";
  });
}

if (newChatBtn) {
  newChatBtn.addEventListener("click", () => {
    sessionId = uuid();
    localStorage.setItem("liris_session_id", sessionId);
    if (sessionIdView) sessionIdView.textContent = sessionId;
    if (chatEl) chatEl.innerHTML = "";
  });
}

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

if (SpeechRecognition) {
  recognition = new SpeechRecognition();
  recognition.lang = "es-ES";
  recognition.interimResults = true; 
  recognition.continuous = true;
}

let isDictating = false;
let dictationFinal = "";
let dictationInterim = "";

function openDictationModal() {
  if (!dictationModal) return;
  dictationModal.hidden = false;
  if (overlay) overlay.hidden = false;
}
function closeDictationModal() {
  if (!dictationModal) return;
  dictationModal.hidden = true;
  if (overlay) overlay.hidden = true;
}
function setDictationUI(statusText, transcriptText) {
  if (dictationStatusEl) dictationStatusEl.textContent = statusText || "";
  if (dictationTextEl) dictationTextEl.textContent = transcriptText || "—";
}

function ensureRecognition() {
  if (!recognition) {
    alert("Tu navegador no soporta dictado. Usa Chrome o Edge.");
    return false;
  }
  return true;
}

function stopDictation() {
  isDictating = false;
  try { recognition.stop(); } catch {}
}

function resetDictationBuffers() {
  dictationFinal = "";
  dictationInterim = "";
}

function currentDictationText() {
  return (dictationFinal + " " + dictationInterim).replace(/\s+/g, " ").trim();
}

/* Eventos modal */
if (dictationBackdrop) dictationBackdrop.addEventListener("click", () => {
  // cerrar = rechazar
  stopDictation();
  resetDictationBuffers();
  closeDictationModal();
});
if (closeDictationBtn) closeDictationBtn.addEventListener("click", () => {
  stopDictation();
  resetDictationBuffers();
  closeDictationModal();
});
if (rejectDictationBtn) rejectDictationBtn.addEventListener("click", () => {
  stopDictation();
  resetDictationBuffers();
  closeDictationModal();
});
if (acceptDictationBtn) acceptDictationBtn.addEventListener("click", async () => {
  const msg = currentDictationText();
  stopDictation();
  closeDictationModal();

  if (!msg) return;
  addUserMessage(msg);
  input.value = "";
  input.style.height = "auto";
  await sendMessageStream(msg);

  resetDictationBuffers();
});

if (voiceWriteBtn) {
  voiceWriteBtn.addEventListener("click", () => {
    if (!ensureRecognition()) return;
    if (isStreaming) return;

    isDictating = !isDictating;
    if (voiceChatBtn) voiceChatBtn.classList.remove("active");

    voiceWriteBtn.classList.toggle("active", isDictating);

    if (!isDictating) {
      stopDictation();
      resetDictationBuffers();
      closeDictationModal();
      return;
    }

    resetDictationBuffers();
    setDictationUI("Escuchando…", "—");
    openDictationModal();

    recognition.onresult = (e) => {
      let finals = "";
      let interim = "";

      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) finals += t + " ";
        else interim += t;
      }

      if (finals.trim()) dictationFinal += finals.trim() + " ";
      dictationInterim = interim.trim();
      const speaking = !!dictationInterim;
      if (dictationModal) {
        dictationModal.classList.toggle("speaking", speaking);
      }

      setDictationUI(speaking ? "Detectando voz…" : "Escuchando…", currentDictationText() || "—");
    };

    recognition.onerror = (err) => {
      setDictationUI(`Error: ${err.error}`, currentDictationText() || "—");
      stopDictation();
      voiceWriteBtn.classList.remove("active");
      isDictating = false;
    };

    recognition.onend = () => {
      if (isDictating) {
        try { recognition.start(); } catch {}
      }
    };

    try { recognition.start(); } catch {}
  });
}

let ttsEnabled = true;
let ttsVoice = null;

function initTTS() {
  if (!("speechSynthesis" in window)) return;

  const pickVoice = () => {
    const voices = speechSynthesis.getVoices();

    const femaleEs = voices.find(v =>
      (v.lang || "").toLowerCase().startsWith("es") &&
      /female|mujer|woman/i.test(v.name)
    );

    const anyEs = voices.find(v => (v.lang || "").toLowerCase().startsWith("es"));

    ttsVoice = femaleEs || anyEs || null;

    console.log("🎙️ TTS voice:", ttsVoice?.name || "none", "-", ttsVoice?.lang || "");
    if (!femaleEs) console.warn("⚠️ No female Spanish voice found on this device.");
  };

  pickVoice();
  speechSynthesis.onvoiceschanged = pickVoice;
}


function speak(text, msgId = null) {
  if (!ttsEnabled) return null;
  if (!("speechSynthesis" in window)) return null;

  const cleaned = text
    .replace(/\[([^\]|]+)\s*\|\s*([^\]]+)\]/g, "") // quita fuentes
    .replace(/[*_`>#-]/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  if (!cleaned) return null;

  const toSpeak = cleaned;

  window.speechSynthesis.cancel();

  const u = new SpeechSynthesisUtterance(toSpeak);
  u.lang = "es-ES";
  if (ttsVoice) u.voice = ttsVoice;

  u.rate = 0.95;
  u.pitch = 1.15;
  u.volume = 1.0;
  currentUtterance = u;
  currentSpeakingMsgId = msgId;

  u.onend = () => {
    if (currentUtterance === u) {
      currentUtterance = null;
      currentSpeakingMsgId = null;
    }
  };
  u.onerror = () => {
    if (currentUtterance === u) {
      currentUtterance = null;
      currentSpeakingMsgId = null;
    }
  };

  window.speechSynthesis.speak(u);
  return u;
}

if (chatEl) addAssistantMessageStreaming().update("Hola 👋 Soy **Liria**. ¿Qué necesitas hoy?");
input?.focus();
initTTS();

const settingsBtn = document.getElementById("settingsBtn");
const settingsMenu = document.getElementById("settingsMenu");
const themeLightBtn = document.getElementById("themeLightBtn");
const themeDarkBtn  = document.getElementById("themeDarkBtn");

const themeToggle = document.getElementById("themeToggle");
function updateThemeControls(mode){
  const toggle = document.getElementById("themeToggle");
  if (toggle) {
    toggle.setAttribute("aria-checked", mode === "dark" ? "true" : "false");
  }
}

if (themeToggle) {
  themeToggle.addEventListener("click", (e) => {
    e.stopPropagation();
    const isDark = document.body.classList.contains("theme-dark");
    applyTheme(isDark ? "light" : "dark");
  });
}

const deepseekBtn = document.getElementById("deepseekBtn");
const deepseekMenu = document.getElementById("deepseekMenu");

const geminiBtn = document.getElementById("geminiBtn");
const geminiMenu = document.getElementById("geminiMenu");

const chatgptBtn = document.getElementById("chatgptBtn");
const chatgptMenu = document.getElementById("chatgptMenu");

function closeSubmenus() {
  if (deepseekMenu) deepseekMenu.hidden = true;
  if (geminiMenu) geminiMenu.hidden = true;
  if (chatgptMenu) chatgptMenu.hidden = true;

  if (deepseekBtn) deepseekBtn.setAttribute("aria-expanded", "false");
  if (geminiBtn) geminiBtn.setAttribute("aria-expanded", "false");
  if (chatgptBtn) chatgptBtn.setAttribute("aria-expanded", "false");
}

function closeSettingsMenu() {
  if (!settingsMenu) return;
  settingsMenu.hidden = true;
  if (settingsBtn) settingsBtn.setAttribute("aria-expanded", "false");
  closeSubmenus();
}

function toggleSettingsMenu() {
  if (!settingsMenu) return;
  const willOpen = settingsMenu.hidden;

  settingsMenu.hidden = !willOpen;
  if (settingsBtn) settingsBtn.setAttribute(
    "aria-expanded",
    willOpen ? "true" : "false"
  );

  if (!willOpen) closeSubmenus();
}

function toggleSubmenu(btn, menu) {
  if (!btn || !menu) return;

  const willOpen = menu.hidden;
  closeSubmenus();

  menu.hidden = !willOpen;
  btn.setAttribute("aria-expanded", willOpen ? "true" : "false");
}

if (settingsMenu) {
  settingsMenu.addEventListener("click", (e) => {
    e.stopPropagation();
  });
}

if (settingsBtn) {
  settingsBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    toggleSettingsMenu();
  });
}

if (deepseekBtn) {
  deepseekBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (settingsMenu && settingsMenu.hidden) toggleSettingsMenu();
    toggleSubmenu(deepseekBtn, deepseekMenu);
  });
}

if (geminiBtn) {
  geminiBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (settingsMenu && settingsMenu.hidden) toggleSettingsMenu();
    toggleSubmenu(geminiBtn, geminiMenu);
  });
}

if (chatgptBtn) {
  chatgptBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (settingsMenu && settingsMenu.hidden) toggleSettingsMenu();
    toggleSubmenu(chatgptBtn, chatgptMenu);
  });
}

document.addEventListener("click", () => {
  closeSettingsMenu();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    closeSettingsMenu();
  }
});

document.querySelectorAll(".settings-subitem").forEach((btn) => {
  btn.addEventListener("click", (e) => {
    e.stopPropagation();

    const provider = providerFromButton(btn);
    const model = (btn.textContent || "").trim();

    if (!provider || !model) return;

    setModelPref(provider, model);

    closeSubmenus();
  });
});

applyTheme(localStorage.getItem(THEME_KEY) || "dark");

if (themeLightBtn) {
  themeLightBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    applyTheme("light");
  });
}
if (themeDarkBtn) {
  themeDarkBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    applyTheme("dark");
  });
}
