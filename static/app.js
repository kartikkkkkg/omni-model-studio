/* Omni Model Studio — vanilla JS frontend.
   API keys live ONLY in localStorage (key: oms_settings).
   They are sent only to the backend for the provider the user chose,
   and the backend forwards them only to that provider. */
"use strict";

const $ = (id) => document.getElementById(id);
const SETTINGS_KEY = "oms_settings";
const IMG_HISTORY_KEY = "oms_image_history";
const VID_HISTORY_KEY = "oms_video_history";
const TEXT_HISTORY_KEY = "oms_text_history";

let catalog = { text: [], image: [], video: [] };
let textMessages = []; // [{role, content}] — current conversation sent to the model

// ---------- Settings ----------
function loadSettings() {
  try { return JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}"); }
  catch { return {}; }
}
function saveSettings(s) { localStorage.setItem(SETTINGS_KEY, JSON.stringify(s)); }
function getSettings() { return loadSettings(); }

function providerKey(provider) {
  const s = getSettings();
  switch (provider) {
    case "openrouter": return s.openrouter_key || "";
    case "groq": return s.groq_key || "";
    case "together": return s.together_key || "";
    case "huggingface": return s.hf_key || "";
    case "replicate": return s.replicate_key || "";
    case "openai-compatible": return s.custom_key || "";
    default: return "";
  }
}
function providerBaseUrl(provider) {
  const s = getSettings();
  switch (provider) {
    case "ollama": return s.ollama_url || "http://localhost:11434";
    case "lmstudio": return s.lmstudio_url || "http://localhost:1234/v1";
    case "a1111": return s.a1111_url || "http://localhost:7860";
    case "openrouter": return "https://openrouter.ai/api/v1";
    case "groq": return "https://api.groq.com/openai/v1";
    case "together": return "https://api.together.xyz/v1";
    case "openai-compatible": return s.custom_base || "";
    default: return "";
  }
}

// ---------- Helpers ----------
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}
// Markdown-lite: **bold**, `code`, line breaks. No raw HTML allowed (escaped first).
function mdLite(s) {
  let out = esc(s);
  out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  return out;
}
function setStatus(el, msg, kind) {
  el.textContent = msg;
  el.className = "status-line" + (kind ? " " + kind : "");
}
async function api(path, body) {
  const resp = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.detail || `Request failed (${resp.status})`);
  return data;
}
function downloadDataUrl(dataUrl, filename) {
  const a = document.createElement("a");
  a.href = dataUrl; a.download = filename;
  document.body.appendChild(a); a.click(); a.remove();
}
function loadHistory(key) {
  try { return JSON.parse(localStorage.getItem(key) || "[]"); }
  catch { return []; }
}
function saveHistory(key, items) {
  // Data URLs are large; keep only the last 8 and tolerate quota errors.
  try { localStorage.setItem(key, JSON.stringify(items.slice(0, 8))); }
  catch { try { localStorage.setItem(key, JSON.stringify(items.slice(0, 2))); } catch {} }
}

// ---------- Health ----------
async function refreshHealth() {
  const dot = $("ollamaDot"), txt = $("ollamaText");
  dot.className = "dot checking"; txt.textContent = "Checking Ollama…";
  try {
    const r = await fetch("/api/health");
    const d = await r.json();
    if (d.ollama_ok) {
      dot.className = "dot ok"; txt.textContent = "Ollama ● online";
    } else {
      dot.className = "dot bad";
      txt.textContent = "Ollama ○ offline — start it to use local models";
    }
  } catch {
    dot.className = "dot bad"; txt.textContent = "Server unreachable";
  }
}

// ---------- Model pickers ----------
function fillSelect(selectEl, models, query) {
  const q = (query || "").toLowerCase();
  const filtered = models.filter((m) =>
    !q || m.id.toLowerCase().includes(q) || m.label.toLowerCase().includes(q) ||
    (m.tags || []).join(" ").includes(q));
  selectEl.innerHTML = "";
  if (!filtered.length) {
    const o = document.createElement("option");
    o.textContent = "No match — type a custom model ID below"; o.disabled = true;
    selectEl.appendChild(o); return;
  }
  for (const m of filtered) {
    const o = document.createElement("option");
    o.value = m.id;
    o.textContent = `${m.label}  [${m.provider}]${(m.tags || []).includes("uncensored") ? " 🔓" : ""}`;
    selectEl.appendChild(o);
  }
}
function modelsFor(type, provider) {
  return (catalog[type] || []).filter((m) => !provider || m.provider === provider);
}
function refreshPickers() {
  fillSelect($("textModel"), modelsFor("text", $("textProvider").value), $("textModelSearch").value);
  fillSelect($("imageModel"), modelsFor("image", $("imageProvider").value), $("imageModelSearch").value);
  fillSelect($("videoModel"), modelsFor("video", $("videoProvider").value), $("videoModelSearch").value);
}
function chosenModel(type) {
  const custom = $(`${type}CustomModel`).value.trim();
  if (custom) return custom;
  const sel = $(`${type}Model`);
  return sel.value || "";
}

// ---------- Tabs ----------
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

// ---------- Text ----------
function renderTextHistory() {
  const box = $("textHistory");
  box.innerHTML = "";
  if (!textMessages.length) {
    box.innerHTML = '<div class="empty-state">No messages yet. Pick a model on the left and ask something.<br><br><strong>Local uncensored:</strong> pull a model first — <code>ollama pull dolphin-mistral</code> — then select it here.</div>';
    return;
  }
  for (const m of textMessages) {
    const div = document.createElement("div");
    div.className = `chat-msg ${m.role === "user" ? "user" : "assistant"}`;
    div.innerHTML = `<div class="role">${m.role === "user" ? "You" : "Assistant"}</div><div class="body">${mdLite(m.content)}</div>`;
    if (m.role === "assistant") {
      const actions = document.createElement("div");
      actions.className = "msg-actions";
      const copy = document.createElement("button");
      copy.className = "btn btn-ghost"; copy.type = "button"; copy.textContent = "📋 Copy";
      copy.addEventListener("click", async () => {
        await navigator.clipboard.writeText(m.content).catch(() => {});
        copy.textContent = "✓ Copied"; setTimeout(() => (copy.textContent = "📋 Copy"), 1500);
      });
      actions.appendChild(copy); div.appendChild(actions);
    }
    box.appendChild(div);
  }
  box.scrollTop = box.scrollHeight;
  try { localStorage.setItem(TEXT_HISTORY_KEY, JSON.stringify(textMessages.slice(-30))); } catch {}
}

$("textGenerate").addEventListener("click", async () => {
  const prompt = $("textPrompt").value.trim();
  const model = chosenModel("text");
  const provider = $("textProvider").value;
  if (!prompt) { setStatus($("textStatus"), "Type a prompt first.", "error"); return; }
  if (!model) { setStatus($("textStatus"), "Pick or type a model ID first.", "error"); return; }
  const btn = $("textGenerate"); btn.disabled = true;
  setStatus($("textStatus"), `Asking ${model} via ${provider}…`);
  textMessages.push({ role: "user", content: prompt });
  renderTextHistory(); $("textPrompt").value = "";
  try {
    const data = await api("/api/text", {
      provider, model, messages: textMessages,
      temperature: parseFloat($("textTemp").value),
      max_tokens: parseInt($("textMaxTokens").value, 10) || 1024,
      base_url: providerBaseUrl(provider) || undefined,
      api_key: providerKey(provider) || undefined,
    });
    textMessages.push({ role: "assistant", content: data.text || "(empty response)" });
    $("textMeta").textContent = `${data.model} · ${data.provider}`;
    setStatus($("textStatus"), "Done.", "ok");
  } catch (e) {
    textMessages.pop(); // remove the user message echo on failure so retry is clean
    setStatus($("textStatus"), `Error: ${e.message}`, "error");
  } finally { btn.disabled = false; renderTextHistory(); }
});
$("textClear").addEventListener("click", () => {
  textMessages = []; $("textMeta").textContent = "";
  try { localStorage.removeItem(TEXT_HISTORY_KEY); } catch {}
  renderTextHistory(); setStatus($("textStatus"), "Chat cleared.");
});

// ---------- Image ----------
function renderImageGallery() {
  const items = loadHistory(IMG_HISTORY_KEY);
  const gal = $("imageGallery"); gal.innerHTML = "";
  if (!items.length) {
    gal.innerHTML = '<div class="empty-state">No images yet. Describe something on the left and generate.<br><br><strong>Needs a key:</strong> Hugging Face and Replicate need a token in Settings. Automatic1111 runs locally with no key.</div>';
    return;
  }
  for (const item of items) {
    const card = document.createElement("div"); card.className = "gallery-item";
    const img = document.createElement("img"); img.src = item.image; img.alt = item.prompt || "Generated image";
    img.addEventListener("click", () => {
      $("lightboxImg").src = item.image;
      $("lightboxDownload").href = item.image;
      $("lightboxDownload").download = `omni-image-${Date.now()}.png`;
      $("lightbox").classList.remove("hidden");
    });
    const cap = document.createElement("div"); cap.className = "caption";
    const p = document.createElement("p"); p.textContent = item.prompt || "";
    const meta = document.createElement("div"); meta.textContent = `${item.model} · ${item.provider}`;
    const actions = document.createElement("div"); actions.className = "actions";
    const dl = document.createElement("button"); dl.className = "btn btn-ghost"; dl.type = "button"; dl.textContent = "⬇ Download";
    dl.addEventListener("click", () => downloadDataUrl(item.image, `omni-image-${Date.now()}.png`));
    actions.appendChild(dl); cap.append(p, meta, actions); card.append(img, cap); gal.appendChild(card);
  }
}
$("imageGenerate").addEventListener("click", async () => {
  const prompt = $("imagePrompt").value.trim();
  const model = chosenModel("image");
  const provider = $("imageProvider").value;
  if (!prompt) { setStatus($("imageStatus"), "Type an image prompt first.", "error"); return; }
  if (!model) { setStatus($("imageStatus"), "Pick or type a model ID first.", "error"); return; }
  const btn = $("imageGenerate"); btn.disabled = true;
  setStatus($("imageStatus"), `Generating with ${model} via ${provider}… (can take 30–120s)`);
  try {
    const data = await api("/api/image", {
      provider, model, prompt,
      negative_prompt: $("imageNegative").value.trim(),
      width: parseInt($("imageWidth").value, 10),
      height: parseInt($("imageHeight").value, 10),
      steps: parseInt($("imageSteps").value, 10) || 20,
      guidance: parseFloat($("imageGuidance").value),
      base_url: providerBaseUrl(provider) || undefined,
      api_key: providerKey(provider) || undefined,
    });
    const items = loadHistory(IMG_HISTORY_KEY);
    items.unshift({ image: data.image, prompt, model: data.model, provider: data.provider, ts: Date.now() });
    saveHistory(IMG_HISTORY_KEY, items);
    renderImageGallery();
    setStatus($("imageStatus"), "Image generated.", "ok");
  } catch (e) {
    setStatus($("imageStatus"), `Error: ${e.message}`, "error");
  } finally { btn.disabled = false; }
});
$("imageClear").addEventListener("click", () => {
  try { localStorage.removeItem(IMG_HISTORY_KEY); } catch {}
  renderImageGallery(); setStatus($("imageStatus"), "Gallery cleared (browser history only).");
});

// ---------- Video ----------
function renderVideoGallery() {
  const items = loadHistory(VID_HISTORY_KEY);
  const gal = $("videoGallery"); gal.innerHTML = "";
  if (!items.length) {
    gal.innerHTML = '<div class="empty-state">No videos yet. Video generation needs a Replicate or Hugging Face key in Settings.</div>';
    return;
  }
  for (const item of items) {
    const card = document.createElement("div"); card.className = "gallery-item";
    const v = document.createElement("video"); v.src = item.video; v.controls = true; v.loop = true;
    const cap = document.createElement("div"); cap.className = "caption";
    const p = document.createElement("p"); p.textContent = item.prompt || "";
    const meta = document.createElement("div"); meta.textContent = `${item.model} · ${item.provider}`;
    const actions = document.createElement("div"); actions.className = "actions";
    const dl = document.createElement("button"); dl.className = "btn btn-ghost"; dl.type = "button"; dl.textContent = "⬇ Download";
    dl.addEventListener("click", () => downloadDataUrl(item.video, `omni-video-${Date.now()}.mp4`));
    actions.appendChild(dl); cap.append(p, meta, actions); card.append(v, cap); gal.appendChild(card);
  }
}
$("videoGenerate").addEventListener("click", async () => {
  const prompt = $("videoPrompt").value.trim();
  const model = chosenModel("video");
  const provider = $("videoProvider").value;
  if (!prompt) { setStatus($("videoStatus"), "Type a video prompt first.", "error"); return; }
  if (!model) { setStatus($("videoStatus"), "Pick or type a model ID first.", "error"); return; }
  const btn = $("videoGenerate"); btn.disabled = true;
  setStatus($("videoStatus"), `Generating video with ${model} via ${provider}… this can take several minutes. Keep the tab open.`);
  try {
    const data = await api("/api/video", {
      provider, model, prompt,
      duration: parseInt($("videoDuration").value, 10) || 5,
      aspect_ratio: $("videoAspect").value,
      base_url: providerBaseUrl(provider) || undefined,
      api_key: providerKey(provider) || undefined,
    });
    const items = loadHistory(VID_HISTORY_KEY);
    items.unshift({ video: data.video, prompt, model: data.model, provider: data.provider, ts: Date.now() });
    saveHistory(VID_HISTORY_KEY, items);
    renderVideoGallery();
    setStatus($("videoStatus"), "Video generated.", "ok");
  } catch (e) {
    setStatus($("videoStatus"), `Error: ${e.message}`, "error");
  } finally { btn.disabled = false; }
});
$("videoClear").addEventListener("click", () => {
  try { localStorage.removeItem(VID_HISTORY_KEY); } catch {}
  renderVideoGallery(); setStatus($("videoStatus"), "Gallery cleared (browser history only).");
});

// ---------- Model Library ----------
let libraryFilter = "all";
function renderLibrary() {
  const q = ($("librarySearch").value || "").toLowerCase();
  const grid = $("libraryGrid"); grid.innerHTML = "";
  const all = [];
  for (const [type, list] of Object.entries(catalog))
    for (const m of list) all.push({ ...m, type });
  const filtered = all.filter((m) => {
    if (libraryFilter === "uncensored" && !(m.tags || []).includes("uncensored")) return false;
    if (libraryFilter === "local" && !(m.tags || []).includes("local")) return false;
    if (libraryFilter === "cloud" && !(m.tags || []).includes("cloud")) return false;
    if (["text", "image", "video"].includes(libraryFilter) && m.type !== libraryFilter) return false;
    if (q && !(m.id + " " + m.label + " " + m.description).toLowerCase().includes(q)) return false;
    return true;
  });
  if (!filtered.length) { grid.innerHTML = '<div class="empty-state">No models match that search.</div>'; return; }
  for (const m of filtered) {
    const card = document.createElement("div"); card.className = "lib-card";
    const tags = [m.type, m.provider, ...(m.tags || [])]
      .map((t) => `<span class="tag ${t === "uncensored" ? "uncensored" : t === "local" ? "local" : ""}">${esc(t)}</span>`).join("");
    card.innerHTML = `<h3>${esc(m.label)}</h3><div>${tags}</div><p>${esc(m.description || "")}</p><p><code>${esc(m.id)}</code></p>`;
    const use = document.createElement("button");
    use.className = "btn btn-primary"; use.type = "button"; use.textContent = "Use this model →";
    use.addEventListener("click", () => {
      const tabBtn = document.querySelector(`.tab[data-tab="${m.type}"]`);
      tabBtn.click();
      $(`${m.type}Provider`).value = m.provider === "openai" ? "openrouter" : m.provider;
      refreshPickers();
      $(`${m.type}CustomModel`).value = m.id;
      $(`${m.type}Model`).value = m.id;
      $("librarySection").classList.add("hidden");
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
    card.appendChild(use); grid.appendChild(card);
  }
}
$("libraryBtn").addEventListener("click", () => {
  $("librarySection").classList.toggle("hidden");
  renderLibrary();
  if (!$("librarySection").classList.contains("hidden"))
    $("librarySection").scrollIntoView({ behavior: "smooth" });
});
$("libraryClose").addEventListener("click", () => $("librarySection").classList.add("hidden"));
$("librarySearch").addEventListener("input", renderLibrary);
document.querySelectorAll(".library-filters .chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.querySelectorAll(".library-filters .chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active"); libraryFilter = chip.dataset.filter; renderLibrary();
  });
});

// ---------- Settings modal ----------
function openSettings() {
  const s = getSettings();
  $("setOllamaUrl").value = s.ollama_url || "http://localhost:11434";
  $("setLmstudioUrl").value = s.lmstudio_url || "http://localhost:1234/v1";
  $("setA1111Url").value = s.a1111_url || "http://localhost:7860";
  $("setOpenrouterKey").value = s.openrouter_key || "";
  $("setGroqKey").value = s.groq_key || "";
  $("setTogetherKey").value = s.together_key || "";
  $("setHfKey").value = s.hf_key || "";
  $("setReplicateKey").value = s.replicate_key || "";
  $("setCustomBase").value = s.custom_base || "";
  $("setCustomKey").value = s.custom_key || "";
  setStatus($("settingsStatus"), "");
  $("settingsModal").classList.remove("hidden");
}
$("settingsBtn").addEventListener("click", openSettings);
$("settingsClose").addEventListener("click", () => $("settingsModal").classList.add("hidden"));
$("settingsModal").addEventListener("click", (e) => { if (e.target === $("settingsModal")) $("settingsModal").classList.add("hidden"); });
$("showKeys").addEventListener("change", (e) => {
  const type = e.target.checked ? "text" : "password";
  ["setOpenrouterKey", "setGroqKey", "setTogetherKey", "setHfKey", "setReplicateKey", "setCustomKey"]
    .forEach((id) => { $(id).type = type; });
});
$("settingsSave").addEventListener("click", () => {
  saveSettings({
    ollama_url: $("setOllamaUrl").value.trim(),
    lmstudio_url: $("setLmstudioUrl").value.trim(),
    a1111_url: $("setA1111Url").value.trim(),
    openrouter_key: $("setOpenrouterKey").value.trim(),
    groq_key: $("setGroqKey").value.trim(),
    together_key: $("setTogetherKey").value.trim(),
    hf_key: $("setHfKey").value.trim(),
    replicate_key: $("setReplicateKey").value.trim(),
    custom_base: $("setCustomBase").value.trim(),
    custom_key: $("setCustomKey").value.trim(),
  });
  setStatus($("settingsStatus"), "Saved in this browser only.", "ok");
  refreshHealth();
});
$("settingsClear").addEventListener("click", () => {
  try { localStorage.removeItem(SETTINGS_KEY); } catch {}
  openSettings();
  setStatus($("settingsStatus"), "All keys cleared from this browser.", "ok");
});

// ---------- Lightbox ----------
$("lightboxClose").addEventListener("click", () => $("lightbox").classList.add("hidden"));
$("lightbox").addEventListener("click", (e) => { if (e.target === $("lightbox")) $("lightbox").classList.add("hidden"); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { $("lightbox").classList.add("hidden"); $("settingsModal").classList.add("hidden"); }
});

// ---------- Picker wiring ----------
$("textProvider").addEventListener("change", refreshPickers);
$("imageProvider").addEventListener("change", refreshPickers);
$("videoProvider").addEventListener("change", refreshPickers);
$("textModelSearch").addEventListener("input", refreshPickers);
$("imageModelSearch").addEventListener("input", refreshPickers);
$("videoModelSearch").addEventListener("input", refreshPickers);
$("textTemp").addEventListener("input", (e) => { $("textTempVal").textContent = e.target.value; });
$("imageGuidance").addEventListener("input", (e) => { $("imageGuidanceVal").textContent = parseFloat(e.target.value).toFixed(1); });

// ---------- Init ----------
async function init() {
  try {
    textMessages = JSON.parse(localStorage.getItem(TEXT_HISTORY_KEY) || "[]");
    if (!Array.isArray(textMessages)) textMessages = [];
  } catch { textMessages = []; }
  renderTextHistory(); renderImageGallery(); renderVideoGallery();
  try {
    const r = await fetch("/api/models");
    catalog = await r.json();
  } catch { catalog = { text: [], image: [], video: [] }; }
  refreshPickers(); renderLibrary(); refreshHealth();
}
init();
