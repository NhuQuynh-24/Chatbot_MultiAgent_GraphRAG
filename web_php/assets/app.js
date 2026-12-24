/* ==================== STATE ==================== */
const state = {
  view: "home",
  token: localStorage.getItem("tthc_auth_token") || "",
  user: null,
  googleClientId: (window.APP_CONFIG && window.APP_CONFIG.googleClientId) || "",
  sessionId: "guest_" + Math.random().toString(36).slice(2, 10),
  conversationId: null,
  conversations: [],
  procedures: [],
  activeDomain: "",
  isBusy: false,
  autoSpeak: localStorage.getItem("tthc_auto_speak") === "1",
  lastInputWasVoice: false,
};

/* ==================== DOM REFS ==================== */
const navItems = document.querySelectorAll(".nav-item");
const navSidebarEl = document.getElementById("nav-sidebar");
const sidebarBackdropEl = document.getElementById("sidebar-backdrop");
const mobileMenuBtn = document.getElementById("mobile-menu-btn");
const mobileCloseMenuBtn = document.getElementById("mobile-close-menu-btn");
const mobileHomeBtn = document.getElementById("mobile-home-btn");
const views = {
  home: document.getElementById("view-home"),
  chat: document.getElementById("view-chat"),
  docs: document.getElementById("view-docs"),
  history: document.getElementById("view-history"),
  faq: document.getElementById("view-faq"),
  guide: document.getElementById("view-guide"),
};

const homeSearchForm = document.getElementById("home-search-form");
const homeSearchInput = document.getElementById("home-search-input");
const homeMicBtn = document.getElementById("home-mic-btn");
const homeVoiceStatusEl = document.getElementById("home-voice-status");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatMicBtn = document.getElementById("chat-mic-btn");
const chatVoiceStatusEl = document.getElementById("chat-voice-status");
const autoSpeakBtn = document.getElementById("auto-speak-btn");
const autoSpeakLabelEl = document.getElementById("auto-speak-label");
const sendBtn = document.getElementById("send-btn");
const backHomeBtn = document.getElementById("back-home-btn");
const newChatBtn = document.getElementById("new-chat-btn");
const historyNewChatBtn = document.getElementById("history-new-chat-btn");
const modeSelect = document.getElementById("mode-select");
const messagesEl = document.getElementById("messages-container");
const chatEmptyEl = document.getElementById("chat-empty-state");
const chatConvTitleEl = document.getElementById("chat-conv-title");
const chatSaveBadgeEl = document.getElementById("chat-save-badge");

const authBoxEl = document.getElementById("auth-box");
const navAdminLinkEl = document.getElementById("nav-admin-link");
const historyBadgeEl = document.getElementById("history-badge");
const historyContentEl = document.getElementById("history-content");
const procGridEl = document.getElementById("proc-grid");
const procSearchEl = document.getElementById("proc-search");
const filterTabs = document.querySelectorAll(".filter-tab");
const healthEl = document.getElementById("health-status");

const themeToggleBtn = document.getElementById("theme-toggle-btn");
const themeIconEl = document.getElementById("theme-icon");
const themeLabelEl = document.getElementById("theme-label");

const loginModal = document.getElementById("login-modal");
const closeLoginModalBtn = document.getElementById("close-login-modal");
const authTabs = document.querySelectorAll(".auth-tab");
const localLoginForm = document.getElementById("local-login-form");
const localRegisterForm = document.getElementById("local-register-form");
const loginEmailInput = document.getElementById("login-email");
const loginPasswordInput = document.getElementById("login-password");
const loginErrorEl = document.getElementById("login-error");
const regNameInput = document.getElementById("reg-name");
const regEmailInput = document.getElementById("reg-email");
const regPasswordInput = document.getElementById("reg-password");
const regPassword2Input = document.getElementById("reg-password2");
const registerErrorEl = document.getElementById("register-error");
const realGsiWrap = document.getElementById("real-google-signin-wrap");
const oauthHintEl = document.getElementById("oauth-hint");

/* ==================== HELPERS ==================== */
function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function authHeaders() {
  const h = { "Content-Type": "application/json" };
  if (state.token) h["Authorization"] = "Bearer " + state.token;
  return h;
}

function formatDate(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString("vi-VN", {
      hour: "2-digit",
      minute: "2-digit",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  } catch {
    return iso;
  }
}

function renderMarkdown(md) {
  const escaped = escapeHtml(md);
  const lines = escaped.split("\n");
  let html = "";
  let listType = null; // "ul" | "sub-ul" | "sub-ul-3" | "ol" | null
  let inColonGroupLevel = 0; // 0 | 1 | 2
  let lastColonIndent = -1;

  const closeList = () => {
    if (listType) {
      html += listType === "ol" ? "</ol>" : "</ul>";
      listType = null;
    }
  };

  const resetColonGroup = () => {
    inColonGroupLevel = 0;
    lastColonIndent = -1;
  };

  const openList = (nextType) => {
    if (listType === nextType) return;
    closeList();
    if (nextType === "ul") html += '<ul class="md-list">';
    else if (nextType === "sub-ul") html += '<ul class="md-sublist">';
    else if (nextType === "sub-ul-3") html += '<ul class="md-sublist-3">';
    else if (nextType === "ol") html += "<ol>";
    listType = nextType;
  };

  const inline = (line) =>
    line
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
      .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>')
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");

  for (const raw of lines) {
    const indent = (raw.match(/^\s*/)[0] || "").replace(/\t/g, "    ").length;
    const line = raw.trim();
    if (!line) {
      closeList();
      resetColonGroup();
      continue;
    }
    if (/^---+$/.test(line)) {
      closeList();
      resetColonGroup();
      continue;
    }
    if (line.startsWith("### ")) {
      closeList();
      resetColonGroup();
      html += `<h4>${inline(line.slice(4))}</h4>`;
      continue;
    }
    if (line.startsWith("## ")) {
      closeList();
      resetColonGroup();
      html += `<h3>${inline(line.slice(3))}</h3>`;
      continue;
    }
    const bulletMatch = line.match(/^([-*+•])\s+(.*)$/);
    if (bulletMatch) {
      const marker = bulletMatch[1];
      const content = bulletMatch[2].trim();
      const plain = content.replace(/\*\*/g, "").replace(/\*/g, "").trim();
      const endsWithColon = plain.endsWith(":");
      const startsNewField = /^\*\*[^*]+:\*\*/.test(content) || /^[^:]{2,36}:\s+\S/.test(plain);

      if (lastColonIndent >= 0 && indent < lastColonIndent) {
        resetColonGroup();
      }

      let level = 1;
      if (indent >= 4) {
        level = 3;
      } else if (indent >= 2) {
        level = inColonGroupLevel === 2 && !endsWithColon && !startsNewField ? 3 : 2;
      } else if (marker === "+") {
        level = inColonGroupLevel === 2 && !endsWithColon && !startsNewField ? 3 : 2;
      } else if (inColonGroupLevel === 2 && !endsWithColon && !startsNewField) {
        level = 3;
      } else if (inColonGroupLevel === 1 && !endsWithColon && !startsNewField) {
        level = 2;
      } else {
        level = 1;
      }

      if (level === 3) {
        openList("sub-ul-3");
      } else if (level === 2) {
        openList("sub-ul");
        if (endsWithColon) {
          inColonGroupLevel = 2;
          lastColonIndent = indent;
        } else if (inColonGroupLevel !== 1) {
          resetColonGroup();
        }
      } else {
        openList("ul");
        if (endsWithColon) {
          inColonGroupLevel = 1;
          lastColonIndent = indent;
        } else {
          resetColonGroup();
        }
      }
      html += `<li>${inline(content)}</li>`;
      continue;
    }
    if (/^\d+\.\s+/.test(line)) {
      const content = line.replace(/^\d+\.\s+/, "").trim();
      const plain = content.replace(/\*\*/g, "").replace(/\*/g, "").trim();
      openList("ol");
      if (plain.endsWith(":")) {
        inColonGroupLevel = 1;
        lastColonIndent = indent;
      } else {
        resetColonGroup();
      }
      html += `<li>${inline(content)}</li>`;
      continue;
    }
    closeList();
    resetColonGroup();
    html += `<p>${inline(line)}</p>`;
  }
  closeList();
  return html;
}

const ICON_MOON = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3a7 7 0 0 0 9.79 9.79z"/></svg>`;
const ICON_SUN  = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="M4.93 4.93l1.41 1.41"/><path d="M17.66 17.66l1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="M6.34 17.66l-1.41 1.41"/><path d="M19.07 4.93l-1.41 1.41"/></svg>`;
const ICON_BOT = `<img src="assets/bot-avatar.png" alt="Trợ lý AI" class="bot-avatar-img" />`;
const ICON_USER = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 20c1.6-3.5 4.4-5 8-5s6.4 1.5 8 5"/></svg>`;
const ICON_DOC  = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>`;
const ICON_LAW  = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v18"/><path d="M5 7h14"/><path d="M5 7l-2 6h4z"/><path d="M19 7l-2 6h4z"/><path d="M8 21h8"/></svg>`;
const ICON_SPEAK = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>`;
const ICON_STOP  = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>`;

/* ==================== VOICE: SPEECH-TO-TEXT (MICRO) & TEXT-TO-SPEECH (LOA) ==================== */
const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition || null;
let activeRecognition = null;
let activeMicTarget = null; // "home" | "chat" | null
let activeSpeakBtn = null;
let speakSessionCounter = 0;

function showVoiceStatus(target, text, mode = "") {
  const el = target === "home" ? homeVoiceStatusEl : chatVoiceStatusEl;
  if (!el) return;
  if (!text) {
    el.hidden = true;
    el.textContent = "";
    el.classList.remove("recording", "error");
    return;
  }
  el.textContent = text;
  el.classList.remove("recording", "error");
  if (mode) el.classList.add(mode);
  el.hidden = false;
}

function setMicButtonState(target, isRecording) {
  const btn = target === "home" ? homeMicBtn : chatMicBtn;
  if (!btn) return;
  btn.classList.toggle("recording", isRecording);
  btn.setAttribute("aria-pressed", isRecording ? "true" : "false");
  btn.title = isRecording
    ? "Đang nghe... Bấm lần nữa để dừng"
    : "Bấm để nói câu hỏi bằng giọng nói tiếng Việt";
}

function stopVoiceInput() {
  if (activeRecognition) {
    try {
      activeRecognition.stop();
    } catch {}
    activeRecognition = null;
  }
  if (activeMicTarget) {
    setMicButtonState(activeMicTarget, false);
    activeMicTarget = null;
  }
}

function startVoiceInput(target) {
  if (state.isBusy) return;
  // Đang ghi âm ở nút này → bấm lại để dừng
  if (activeRecognition && activeMicTarget === target) {
    stopVoiceInput();
    showVoiceStatus(target, "", "");
    return;
  }

  stopSpeaking();
  stopVoiceInput();

  if (!SpeechRecognitionAPI) {
    showVoiceStatus(
      target,
      "Trình duyệt này chưa hỗ trợ nhận diện giọng nói. Hãy mở bằng Google Chrome hoặc Microsoft Edge.",
      "error"
    );
    return;
  }

  const inputEl = target === "home" ? homeSearchInput : chatInput;
  const recognition = new SpeechRecognitionAPI();
  recognition.lang = "vi-VN";
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;

  let finalTranscript = "";
  let latestInterim = "";

  recognition.onstart = () => {
    activeRecognition = recognition;
    activeMicTarget = target;
    setMicButtonState(target, true);
    showVoiceStatus(target, "Đang nghe tiếng Việt... Hãy nói câu hỏi của bạn (bấm lại Micro để dừng).", "recording");
  };

  recognition.onresult = (event) => {
    finalTranscript = "";
    latestInterim = "";
    for (let i = 0; i < event.results.length; i++) {
      const piece = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalTranscript += piece + " ";
      } else {
        latestInterim += piece;
      }
    }
    const combined = (finalTranscript + latestInterim).trim();
    if (combined && inputEl) {
      inputEl.value = combined;
      showVoiceStatus(target, `Đang nghe: "${combined}"`, "recording");
    }
  };

  recognition.onerror = (event) => {
    let msg = "Không nhận được giọng nói, bạn vui lòng thử bấm Micro nói lại nhé.";
    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      msg = "Trình duyệt chưa được cấp quyền Micro. Hãy bấm biểu tượng ổ khóa trên thanh địa chỉ và cho phép Micro.";
    } else if (event.error === "no-speech") {
      msg = "Chưa nghe thấy giọng nói. Hãy bấm Micro và nói gần máy hơn một chút.";
    } else if (event.error === "audio-capture") {
      msg = "Không tìm thấy thiết bị Micro trên máy tính của bạn.";
    } else if (event.error === "aborted") {
      msg = "";
    }
    setMicButtonState(target, false);
    activeRecognition = null;
    activeMicTarget = null;
    showVoiceStatus(target, msg, msg ? "error" : "");
  };

  recognition.onend = () => {
    const spoken = (finalTranscript || latestInterim || (inputEl ? inputEl.value : "")).trim();
    const wasTarget = target;
    setMicButtonState(wasTarget, false);
    activeRecognition = null;
    activeMicTarget = null;

    if (spoken) {
      showVoiceStatus(wasTarget, "", "");
      if (inputEl) inputEl.value = "";
      state.lastInputWasVoice = true;
      sendQuestion(spoken, wasTarget === "home");
    } else {
      setTimeout(() => showVoiceStatus(wasTarget, "", ""), 2500);
    }
  };

  try {
    recognition.start();
  } catch (err) {
    showVoiceStatus(target, "Không khởi động được Micro: " + err.message, "error");
  }
}

function cleanTextForSpeech(md) {
  let text = String(md || "");
  text = text
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/[`*_~#>]/g, "")
    .replace(/^\s*[-•+]\s+/gm, "")
    .replace(/\bUBND\b/g, "Ủy ban nhân dân")
    .replace(/\bCCCD\b/g, "căn cước công dân")
    .replace(/\bCMND\b/g, "chứng minh nhân dân")
    .replace(/\bBHYT\b/g, "bảo hiểm y tế")
    .replace(/\bBHXH\b/g, "bảo hiểm xã hội")
    .replace(/\bTTHC\b/g, "thủ tục hành chính")
    .replace(/\bDVCQG\b/g, "Dịch vụ công Quốc gia")
    .replace(/\bĐKTT\b/g, "đăng ký thường trú")
    .replace(/\bGXN\b/g, "giấy xác nhận")
    .replace(/\bTTHN\b/g, "tình trạng hôn nhân")
    .replace(/\bNĐ-CP\b/g, "Nghị định Chính phủ")
    .replace(/\bTT-BCA\b/g, "Thông tư Bộ Công an")
    .replace(/\bTT-BTP\b/g, "Thông tư Bộ Tư pháp")
    .replace(/\bQĐ-BCA-C06\b/g, "Quyết định Bộ Công an")
    .replace(/\s+/g, " ")
    .trim();
  return text;
}

function splitSpeechChunks(text, maxLen = 180) {
  const sentences = text.split(/(?<=[.!?;:\n])\s+/).filter(Boolean);
  const chunks = [];
  let buf = "";
  for (const s of sentences) {
    if ((buf + " " + s).trim().length <= maxLen) {
      buf = (buf + " " + s).trim();
    } else {
      if (buf) chunks.push(buf);
      if (s.length <= maxLen) {
        buf = s;
      } else {
        const parts = s.split(/,\s+/);
        let sub = "";
        for (const p of parts) {
          if ((sub + ", " + p).length <= maxLen) {
            sub = sub ? sub + ", " + p : p;
          } else {
            if (sub) chunks.push(sub);
            sub = p;
          }
        }
        buf = sub;
      }
    }
  }
  if (buf) chunks.push(buf);
  return chunks;
}

function pickVietnameseVoice() {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  const viVoices = voices.filter((v) => (v.lang || "").toLowerCase().startsWith("vi"));
  if (!viVoices.length) return null;
  return (
    viVoices.find((v) => /hoaimy|namminh|google|natural|online/i.test(v.name)) ||
    viVoices[0]
  );
}

function resetSpeakButton(btn) {
  if (!btn) return;
  btn.classList.remove("speaking");
  btn.innerHTML = `${ICON_SPEAK}<span>Nghe đọc</span>`;
  btn.setAttribute("aria-pressed", "false");
}

function stopSpeaking() {
  speakSessionCounter++;
  if ("speechSynthesis" in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {}
  }
  if (activeSpeakBtn) {
    resetSpeakButton(activeSpeakBtn);
    activeSpeakBtn = null;
  }
}

function speakAnswer(rawText, triggerBtn = null) {
  if (!("speechSynthesis" in window)) {
    showVoiceStatus("chat", "Trình duyệt không hỗ trợ đọc giọng nói (SpeechSynthesis).", "error");
    return;
  }

  // Nếu đang đọc đúng tin nhắn này → dừng lại
  if (triggerBtn && activeSpeakBtn === triggerBtn && window.speechSynthesis.speaking) {
    stopSpeaking();
    return;
  }

  stopSpeaking();
  const cleaned = cleanTextForSpeech(rawText);
  if (!cleaned) return;

  const chunks = splitSpeechChunks(cleaned, 180);
  if (!chunks.length) return;

  const mySession = ++speakSessionCounter;
  const voice = pickVietnameseVoice();

  if (triggerBtn) {
    activeSpeakBtn = triggerBtn;
    triggerBtn.classList.add("speaking");
    triggerBtn.innerHTML = `${ICON_STOP}<span>Dừng đọc</span>`;
    triggerBtn.setAttribute("aria-pressed", "true");
  }

  let idx = 0;
  const speakNext = () => {
    if (mySession !== speakSessionCounter) return;
    if (idx >= chunks.length) {
      if (activeSpeakBtn === triggerBtn) {
        resetSpeakButton(triggerBtn);
        activeSpeakBtn = null;
      }
      return;
    }
    const utter = new SpeechSynthesisUtterance(chunks[idx++]);
    utter.lang = "vi-VN";
    utter.rate = 1.0;
    utter.pitch = 1.0;
    if (voice) utter.voice = voice;
    utter.onend = speakNext;
    utter.onerror = () => {
      if (mySession === speakSessionCounter && activeSpeakBtn === triggerBtn) {
        resetSpeakButton(triggerBtn);
        activeSpeakBtn = null;
      }
    };
    window.speechSynthesis.speak(utter);
  };

  speakNext();
}

function syncAutoSpeakUI() {
  if (!autoSpeakBtn || !autoSpeakLabelEl) return;
  autoSpeakBtn.classList.toggle("active", state.autoSpeak);
  autoSpeakBtn.setAttribute("aria-pressed", state.autoSpeak ? "true" : "false");
  autoSpeakLabelEl.textContent = state.autoSpeak ? "Tự đọc: Bật" : "Tự đọc: Tắt";
}

if ("speechSynthesis" in window) {
  window.speechSynthesis.onvoiceschanged = () => pickVietnameseVoice();
}
syncAutoSpeakUI();

/* ==================== THEME (SÁNG / TỐI) ==================== */
function syncThemeUI() {
  const t = document.documentElement.getAttribute("data-theme") || "light";
  themeIconEl.innerHTML = t === "dark" ? ICON_SUN : ICON_MOON;
  themeLabelEl.textContent = t === "dark" ? "Giao diện sáng" : "Giao diện tối";
}

themeToggleBtn.addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme") || "light";
  const next = cur === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("tthc_theme", next);
  syncThemeUI();
});
syncThemeUI();

/* ==================== NAVIGATION ==================== */
function closeMobileDrawer() {
  if (navSidebarEl) navSidebarEl.classList.remove("open");
  if (sidebarBackdropEl) sidebarBackdropEl.hidden = true;
}

function openMobileDrawer() {
  if (navSidebarEl) navSidebarEl.classList.add("open");
  if (sidebarBackdropEl) sidebarBackdropEl.hidden = false;
}

if (mobileMenuBtn) mobileMenuBtn.addEventListener("click", openMobileDrawer);
if (mobileCloseMenuBtn) mobileCloseMenuBtn.addEventListener("click", closeMobileDrawer);
if (sidebarBackdropEl) sidebarBackdropEl.addEventListener("click", closeMobileDrawer);
if (mobileHomeBtn) mobileHomeBtn.addEventListener("click", () => switchView("home"));

function switchView(viewName) {
  closeMobileDrawer();
  state.view = viewName;
  Object.entries(views).forEach(([k, el]) => {
    if (el) el.classList.toggle("active", k === viewName);
  });
  navItems.forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-view") === viewName);
  });
  if (viewName === "history") loadConversations();
  if (viewName === "docs" && state.procedures.length === 0) loadProcedures();
  if (viewName === "guide") loadHealth();
  if (viewName === "chat") setTimeout(() => chatInput.focus(), 50);
}

navItems.forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.getAttribute("data-view")));
});

document.getElementById("goto-all-docs-btn").addEventListener("click", () => switchView("docs"));
backHomeBtn.addEventListener("click", () => switchView("home"));

/* ==================== AUTH (GOOGLE SIGN-IN) ==================== */
function updateSaveBadge() {
  if (state.user) {
    chatSaveBadgeEl.textContent = "Đã đồng bộ Google";
    chatSaveBadgeEl.classList.add("saved");
  } else {
    chatSaveBadgeEl.textContent = "Khách (chưa lưu)";
    chatSaveBadgeEl.classList.remove("saved");
  }
}

let gsiInitialized = false;

function initGoogleIdentityServices() {
  if (!state.googleClientId || !(window.google && window.google.accounts && window.google.accounts.id)) {
    return false;
  }
  if (!gsiInitialized) {
    window.google.accounts.id.initialize({
      client_id: state.googleClientId,
      callback: handleRealGoogleCredential,
      auto_select: false,
      cancel_on_tap_outside: true,
    });
    gsiInitialized = true;
  }
  return true;
}

function mountGoogleButtonInto(slotEl, widthPx = 220) {
  if (!slotEl || !state.googleClientId) return;
  const tryRender = (retriesLeft = 25) => {
    if (initGoogleIdentityServices()) {
      slotEl.innerHTML = "";
      window.google.accounts.id.renderButton(slotEl, {
        type: "standard",
        theme: "outline",
        size: "large",
        shape: "rectangular",
        text: "signin_with",
        locale: "vi",
        width: widthPx,
      });
    } else if (retriesLeft > 0) {
      setTimeout(() => tryRender(retriesLeft - 1), 200);
    }
  };
  tryRender();
}

function renderAuthSidebar() {
  if (state.user) {
    const initial = (state.user.name || state.user.email || "U").charAt(0).toUpperCase();
    const hasPhoto = Boolean(state.user.picture);
    const avatarInner = hasPhoto
      ? `<img src="${escapeHtml(state.user.picture)}" alt="avatar" referrerpolicy="no-referrer" />`
      : escapeHtml(initial);

    authBoxEl.innerHTML = `
      <div class="user-profile">
        <div class="user-avatar${hasPhoto ? " has-photo" : ""}">${avatarInner}</div>
        <div class="user-meta">
          <strong>${escapeHtml(state.user.name)}</strong>
          <span>${escapeHtml(state.user.email)}</span>
        </div>
        <button type="button" id="logout-btn" class="logout-btn" title="Đăng xuất">Thoát</button>
      </div>
    `;
    document.getElementById("logout-btn").addEventListener("click", logout);
  } else {
    authBoxEl.innerHTML = `
      <button type="button" id="open-login-btn" class="google-login-btn">
        <svg width="16" height="16" viewBox="0 0 48 48" aria-hidden="true">
          <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
          <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
          <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>
          <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
        </svg>
        <span>Đăng nhập bằng Google</span>
      </button>
      <p class="auth-note">Đăng nhập để tự động lưu lịch sử hỏi đáp cũ</p>
    `;
    document.getElementById("open-login-btn").addEventListener("click", openLoginModal);
  }
  if (navAdminLinkEl) {
    navAdminLinkEl.hidden = !(state.user && state.user.is_admin);
  }
  updateSaveBadge();
}

function switchAuthTab(tabName) {
  authTabs.forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-auth-tab") === tabName);
  });
  localLoginForm.hidden = tabName !== "login";
  localRegisterForm.hidden = tabName !== "register";
  loginErrorEl.hidden = true;
  registerErrorEl.hidden = true;
}

authTabs.forEach((btn) => {
  btn.addEventListener("click", () => switchAuthTab(btn.getAttribute("data-auth-tab")));
});

function openLoginModal() {
  closeMobileDrawer();
  switchAuthTab("login");
  loginModal.hidden = false;

  if (state.googleClientId) {
    realGsiWrap.hidden = false;
    oauthHintEl.textContent =
      "Đăng nhập Google xác thực trực tiếp qua Google OAuth 2.0. Tài khoản Email/Mật khẩu được mã hóa PBKDF2-SHA256.";
    mountGoogleButtonInto(document.getElementById("google-signin-btn-slot"), 360);
  } else {
    realGsiWrap.hidden = true;
    oauthHintEl.textContent = "Mật khẩu được băm bảo mật PBKDF2-SHA256 trong cơ sở dữ liệu SQLite.";
  }
  setTimeout(() => loginEmailInput.focus(), 50);
}

function closeLoginModal() {
  loginModal.hidden = true;
}

closeLoginModalBtn.addEventListener("click", closeLoginModal);
loginModal.addEventListener("click", (e) => {
  if (e.target === loginModal) closeLoginModal();
});

async function handleRealGoogleCredential(response) {
  try {
    const resp = await fetch("api_proxy.php?action=auth_google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ credential: response.credential }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "Lỗi xác thực Google");
    onLoginSuccess(data.token, data.user);
  } catch (err) {
    loginErrorEl.textContent = "Đăng nhập Google thất bại: " + err.message;
    loginErrorEl.hidden = false;
  }
}

localLoginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  loginErrorEl.hidden = true;
  const email = loginEmailInput.value.trim();
  const password = loginPasswordInput.value;
  try {
    const resp = await fetch("api_proxy.php?action=auth_login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "Email hoặc mật khẩu không đúng.");
    loginPasswordInput.value = "";
    onLoginSuccess(data.token, data.user);
  } catch (err) {
    loginErrorEl.textContent = err.message;
    loginErrorEl.hidden = false;
  }
});

localRegisterForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  registerErrorEl.hidden = true;
  const name = regNameInput.value.trim();
  const email = regEmailInput.value.trim();
  const password = regPasswordInput.value;
  const password2 = regPassword2Input.value;
  if (password !== password2) {
    registerErrorEl.textContent = "Mật khẩu nhập lại không khớp.";
    registerErrorEl.hidden = false;
    return;
  }
  try {
    const resp = await fetch("api_proxy.php?action=auth_register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, password }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "Không thể đăng ký tài khoản.");
    regPasswordInput.value = "";
    regPassword2Input.value = "";
    onLoginSuccess(data.token, data.user);
  } catch (err) {
    registerErrorEl.textContent = err.message;
    registerErrorEl.hidden = false;
  }
});

function onLoginSuccess(token, user) {
  state.token = token;
  state.user = user;
  localStorage.setItem("tthc_auth_token", token);
  closeLoginModal();
  renderAuthSidebar();
  loadConversations();
}

function logout() {
  state.token = "";
  state.user = null;
  state.conversationId = null;
  state.conversations = [];
  localStorage.removeItem("tthc_auth_token");
  historyBadgeEl.hidden = true;
  renderAuthSidebar();
  if (state.view === "history") renderHistoryView();
}

async function restoreSession() {
  // Lấy cấu hình Google Client ID từ backend nếu PHP env chưa có
  try {
    const cfg = await (await fetch("api_proxy.php?action=auth_config")).json();
    if (cfg.google_client_id) state.googleClientId = cfg.google_client_id;
  } catch {}

  if (!state.token) {
    renderAuthSidebar();
    return;
  }
  try {
    const resp = await fetch("api_proxy.php?action=auth_me", { headers: authHeaders() });
    if (!resp.ok) throw new Error("expired");
    const data = await resp.json();
    state.user = data.user;
    renderAuthSidebar();
    loadConversations();
  } catch {
    state.token = "";
    localStorage.removeItem("tthc_auth_token");
    renderAuthSidebar();
  }
}

/* ==================== CHAT UI ==================== */
let activeTypingCancel = null;

function stopTypingAnimation() {
  if (typeof activeTypingCancel === "function") {
    activeTypingCancel();
    activeTypingCancel = null;
  }
}

function clearChatMessages(title = "Cuộc trò chuyện mới") {
  stopTypingAnimation();
  stopSpeaking();
  state.conversationId = null;
  chatConvTitleEl.textContent = title;
  messagesEl.querySelectorAll(".msg-row").forEach((el) => el.remove());
  if (chatEmptyEl) chatEmptyEl.style.display = "block";
}

function buildUserAvatarElHtml() {
  if (state.user && state.user.picture) {
    return `<div class="msg-avatar user-msg-avatar has-photo"><img src="${escapeHtml(state.user.picture)}" alt="${escapeHtml(state.user.name || "Avatar")}" referrerpolicy="no-referrer" /></div>`;
  }
  const inner = state.user
    ? escapeHtml((state.user.name || state.user.email || "U").charAt(0).toUpperCase())
    : ICON_USER;
  return `<div class="msg-avatar user-msg-avatar">${inner}</div>`;
}

function appendUserMessage(text) {
  if (chatEmptyEl) chatEmptyEl.style.display = "none";
  const row = document.createElement("div");
  row.className = "msg-row user";
  row.innerHTML = `
    <div class="user-bubble">${escapeHtml(text).replace(/\n/g, "<br/>")}</div>
    ${buildUserAvatarElHtml()}
  `;
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function appendLoadingBubble() {
  const row = document.createElement("div");
  row.className = "msg-row bot";
  row.innerHTML = `
    <div class="msg-avatar bot-avatar">${ICON_BOT}</div>
    <div class="bot-bubble">
      <div class="bot-body">
        <div class="typing-indicator">
          <span class="typing-dots" aria-hidden="true"><span></span><span></span><span></span></span>
          <span>Đang tra cứu đồ thị tri thức và tổng hợp câu trả lời...</span>
        </div>
      </div>
    </div>
  `;
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

function balancePartialMarkdown(slice) {
  let out = slice;
  // Tránh nháy dấu ** hoặc ` chưa đóng khi đang gõ dở một từ in đậm/mã văn bản
  const boldCount = (out.match(/\*\*/g) || []).length;
  if (boldCount % 2 === 1) {
    if (out.endsWith("**")) out = out.slice(0, -2);
    else out += "**";
  }
  const codeCount = (out.match(/`/g) || []).length;
  if (codeCount % 2 === 1) {
    if (out.endsWith("`")) out = out.slice(0, -1);
    else out += "`";
  }
  return out;
}

function buildBotFooterHtml(answer, meta = {}) {
  const sources = Array.isArray(meta.sources) ? meta.sources : [];
  const laws = Array.isArray(meta.legal_bases) ? meta.legal_bases : [];
  const steps = Array.isArray(meta.reasoning_steps) ? meta.reasoning_steps : [];
  const sec = meta.latency_ms ? `${(meta.latency_ms / 1000).toFixed(1)}s` : "";

  let citeHtml = "";
  if (sources.length || laws.length || steps.length) {
    const pills = [];
    sources.slice(0, 3).forEach((s) => {
      pills.push(
        `<a class="cite-pill" href="${escapeHtml(s.url)}" target="_blank" rel="noopener">${ICON_DOC} ${escapeHtml(s.ten_thu_tuc)} (${escapeHtml(s.ma_thu_tuc)})</a>`
      );
    });
    laws.slice(0, 4).forEach((code) => {
      pills.push(`<span class="cite-pill">${ICON_LAW} ${escapeHtml(code)}</span>`);
    });

    const traceHtml = steps.length
      ? `
        <details class="trace-inline">
          <summary>Xem luồng suy luận (${escapeHtml(meta.agent_used || meta.mode || "AI")}${sec ? ` · ${sec}` : ""})</summary>
          <ol>${steps.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ol>
        </details>
      `
      : "";

    citeHtml = `
      <div class="citation-section">
        ${pills.length ? `<div class="citation-header"><span class="citation-title">Nguồn trích dẫn:</span><span class="meta-mini">${escapeHtml(meta.agent_used || "")}${sec ? ` · ${sec}` : ""}</span></div><div class="citation-pills">${pills.join("")}</div>` : ""}
        ${traceHtml}
      </div>
    `;
  }

  const encodedAnswer = encodeURIComponent(answer || "");
  return `
    <div class="bot-actions">
      <button type="button" class="speak-btn" data-speak="${encodedAnswer}" aria-pressed="false" title="Nghe đọc câu trả lời bằng giọng nói tiếng Việt">
        ${ICON_SPEAK}<span>Nghe đọc</span>
      </button>
    </div>
    ${citeHtml}
  `;
}

function buildBotBubbleHtml(answer, meta = {}) {
  return `
    <div class="msg-avatar bot-avatar">${ICON_BOT}</div>
    <div class="bot-bubble">
      <div class="bot-body">${renderMarkdown(answer || "")}</div>
      ${buildBotFooterHtml(answer, meta)}
    </div>
  `;
}

function animateBotBubbleTypewriter(row, fullAnswer, meta = {}) {
  stopTypingAnimation();
  const text = String(fullAnswer || "");
  if (!text) {
    row.innerHTML = buildBotBubbleHtml(text, meta);
    return Promise.resolve();
  }

  row.innerHTML = `
    <div class="msg-avatar bot-avatar">${ICON_BOT}</div>
    <div class="bot-bubble">
      <div class="bot-body is-typing"></div>
      <div class="bot-footer-reveal" hidden>${buildBotFooterHtml(text, meta)}</div>
    </div>
  `;

  const bodyEl = row.querySelector(".bot-body");
  const footerEl = row.querySelector(".bot-footer-reveal");

  // Điều chỉnh tốc độ tự nhiên theo độ dài câu trả lời (luôn mượt ~1.8s–4.8s)
  const totalLen = text.length;
  const baseStep = totalLen > 1100 ? 6 : totalLen > 600 ? 4 : totalLen > 250 ? 3 : 2;
  const baseDelay = totalLen > 900 ? 15 : 19;

  return new Promise((resolve) => {
    let pos = 0;
    let timerId = null;
    let finished = false;

    const finish = (renderFull = true) => {
      if (finished) return;
      finished = true;
      if (timerId) clearTimeout(timerId);
      activeTypingCancel = null;
      if (renderFull && bodyEl) {
        bodyEl.classList.remove("is-typing");
        bodyEl.innerHTML = renderMarkdown(text);
        if (footerEl) {
          footerEl.hidden = false;
          footerEl.classList.add("revealed");
        }
        const nearBottom = messagesEl.scrollHeight - messagesEl.scrollTop - messagesEl.clientHeight < 140;
        if (nearBottom) messagesEl.scrollTop = messagesEl.scrollHeight;
      }
      resolve();
    };

    activeTypingCancel = () => finish(false);

    const tick = () => {
      if (finished) return;
      const nearBottom = messagesEl.scrollHeight - messagesEl.scrollTop - messagesEl.clientHeight < 120;

      // Nhích thêm 1 bước nhỏ, tránh cắt giữa cặp **
      let nextPos = Math.min(totalLen, pos + baseStep);
      if (nextPos < totalLen && text[nextPos - 1] === "*" && text[nextPos] === "*") {
        nextPos = Math.min(totalLen, nextPos + 1);
      }
      const chunk = text.slice(pos, nextPos);
      pos = nextPos;

      bodyEl.innerHTML = renderMarkdown(balancePartialMarkdown(text.slice(0, pos)));
      if (nearBottom) {
        messagesEl.scrollTop = messagesEl.scrollHeight;
      }

      if (pos >= totalLen) {
        finish(true);
        return;
      }

      let delay = baseDelay;
      if (chunk.includes("\n")) delay = baseDelay + 42;
      else if (/[.!?]\s*$/.test(chunk)) delay = baseDelay + 26;
      else if (/[:,;]\s*$/.test(chunk)) delay = baseDelay + 14;

      timerId = setTimeout(tick, delay);
    };

    tick();
  });
}

async function sendQuestion(text, startFresh = false) {
  const q = text.trim();
  if (!q || state.isBusy) return;

  stopSpeaking();
  stopVoiceInput();
  const shouldAutoSpeakThis = state.autoSpeak || state.lastInputWasVoice;
  state.lastInputWasVoice = false;

  if (state.view !== "chat") switchView("chat");
  if (startFresh) clearChatMessages(q.slice(0, 55));
  if (!state.conversationId && chatConvTitleEl.textContent === "Cuộc trò chuyện mới") {
    chatConvTitleEl.textContent = q.slice(0, 55) + (q.length > 55 ? "..." : "");
  }

  state.isBusy = true;
  sendBtn.disabled = true;
  if (chatMicBtn) chatMicBtn.disabled = true;
  if (homeMicBtn) homeMicBtn.disabled = true;
  appendUserMessage(q);
  const loadingRow = appendLoadingBubble();

  try {
    const resp = await fetch("api_proxy.php?action=chat", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({
        message: q,
        session_id: state.sessionId,
        conversation_id: state.conversationId,
        mode: modeSelect.value,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "Lỗi máy chủ AI");

    if (data.conversation_id) {
      state.conversationId = data.conversation_id;
      loadConversations();
    }
    const typingPromise = animateBotBubbleTypewriter(loadingRow, data.answer, data);
    if (shouldAutoSpeakThis && data.answer) {
      const btn = loadingRow.querySelector(".speak-btn");
      speakAnswer(data.answer, btn);
    }
    await typingPromise;
  } catch (err) {
    loadingRow.innerHTML = `
      <div class="msg-avatar">⚠️</div>
      <div class="bot-bubble">
        <div class="bot-body"><p>Không thể nhận phản hồi: <code>${escapeHtml(err.message)}</code></p></div>
      </div>
    `;
  } finally {
    state.isBusy = false;
    sendBtn.disabled = false;
    if (chatMicBtn) chatMicBtn.disabled = false;
    if (homeMicBtn) homeMicBtn.disabled = false;
    messagesEl.scrollTop = messagesEl.scrollHeight;
    chatInput.focus();
  }
}

/* ==================== LỊCH SỬ CUỘC TRÒ CHUYỆN ==================== */
async function loadConversations() {
  if (!state.user) {
    historyBadgeEl.hidden = true;
    renderHistoryView();
    return;
  }
  try {
    const resp = await fetch("api_proxy.php?action=conversations", { headers: authHeaders() });
    if (!resp.ok) return;
    const data = await resp.json();
    state.conversations = data.conversations || [];
    if (state.conversations.length > 0) {
      historyBadgeEl.textContent = state.conversations.length;
      historyBadgeEl.hidden = false;
    } else {
      historyBadgeEl.hidden = true;
    }
    if (state.view === "history") renderHistoryView();
  } catch {}
}

function renderHistoryView() {
  if (!state.user) {
    historyContentEl.innerHTML = `
      <div class="card" style="text-align:center;padding:34px 20px;">
        <h3 style="margin-bottom:8px;">Bạn chưa đăng nhập tài khoản</h3>
        <p class="muted-p" style="margin-bottom:16px;">Đăng nhập bằng tài khoản Google hoặc email để tự động lưu và mở lại các cuộc trò chuyện cũ.</p>
        <button type="button" id="history-login-btn" class="btn-blue">Đăng nhập ngay</button>
      </div>
    `;
    document.getElementById("history-login-btn").addEventListener("click", openLoginModal);
    return;
  }

  if (state.conversations.length === 0) {
    historyContentEl.innerHTML = `
      <div class="card" style="text-align:center;padding:30px 20px;">
        <p class="muted-p">Chưa có cuộc trò chuyện nào được lưu. Hãy đặt câu hỏi đầu tiên của bạn!</p>
      </div>
    `;
    return;
  }

  historyContentEl.innerHTML = state.conversations
    .map(
      (c) => `
      <div class="history-item">
        <div class="history-info" data-open="${escapeHtml(c.id)}">
          <strong>${escapeHtml(c.title)}</strong>
          <div class="history-meta">${c.message_count} tin nhắn · Chế độ: ${escapeHtml(c.mode)} · Cập nhật: ${formatDate(c.updated_at)}</div>
        </div>
        <div class="history-actions">
          <button type="button" class="btn-ghost" data-open="${escapeHtml(c.id)}">Mở lại</button>
          <button type="button" class="btn-del" data-del="${escapeHtml(c.id)}">Xóa</button>
        </div>
      </div>
    `
    )
    .join("");

  historyContentEl.querySelectorAll("[data-open]").forEach((el) => {
    el.addEventListener("click", () => openConversation(el.getAttribute("data-open")));
  });
  historyContentEl.querySelectorAll("[data-del]").forEach((el) => {
    el.addEventListener("click", () => deleteConversation(el.getAttribute("data-del")));
  });
}

async function openConversation(convId) {
  try {
    const resp = await fetch(`api_proxy.php?action=conversation_detail&id=${encodeURIComponent(convId)}`, {
      headers: authHeaders(),
    });
    if (!resp.ok) return;
    const detail = await resp.json();

    switchView("chat");
    clearChatMessages(detail.title);
    state.conversationId = detail.id;
    if (detail.mode) modeSelect.value = detail.mode;

    (detail.messages || []).forEach((m) => {
      if (m.role === "user") {
        appendUserMessage(m.content);
      } else {
        if (chatEmptyEl) chatEmptyEl.style.display = "none";
        const row = document.createElement("div");
        row.className = "msg-row bot";
        row.innerHTML = buildBotBubbleHtml(m.content, m.meta || {});
        messagesEl.appendChild(row);
      }
    });
    messagesEl.scrollTop = messagesEl.scrollHeight;
  } catch {}
}

async function deleteConversation(convId) {
  try {
    const resp = await fetch(`api_proxy.php?action=conversation_delete&id=${encodeURIComponent(convId)}`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    if (resp.ok) {
      if (state.conversationId === convId) clearChatMessages();
      loadConversations();
    }
  } catch {}
}

/* ==================== KHO 49 THỦ TỤC & HEALTH ==================== */
function renderProcedures() {
  const q = procSearchEl.value.trim().toLowerCase();
  const filtered = state.procedures.filter((p) => {
    const okD = !state.activeDomain || (p.linh_vuc || "").toLowerCase().includes(state.activeDomain.toLowerCase());
    const okQ =
      !q ||
      (p.ten_thu_tuc || "").toLowerCase().includes(q) ||
      (p.ma_thu_tuc || "").toLowerCase().includes(q);
    return okD && okQ;
  });

  if (!filtered.length) {
    procGridEl.innerHTML = `<div class="card">Không tìm thấy thủ tục phù hợp.</div>`;
    return;
  }

  procGridEl.innerHTML = filtered
    .map(
      (p) => `
      <div class="proc-card" data-code="${escapeHtml(p.ma_thu_tuc)}" data-name="${escapeHtml(p.ten_thu_tuc)}">
        <div class="proc-card-top">
          <span class="proc-code">Mã ${escapeHtml(p.ma_thu_tuc)}</span>
          <span class="proc-domain">${escapeHtml(p.linh_vuc)}</span>
        </div>
        <div class="proc-title">${escapeHtml(p.ten_thu_tuc)}</div>
        <div class="proc-agency">Cơ quan: ${escapeHtml((p.co_quan_thuc_hien || []).join(", "))}</div>
      </div>
    `
    )
    .join("");

  procGridEl.querySelectorAll(".proc-card").forEach((card) => {
    card.addEventListener("click", () => {
      const code = card.getAttribute("data-code");
      const name = card.getAttribute("data-name");
      sendQuestion(`Tóm tắt điều kiện, hồ sơ, thời hạn và lệ phí của thủ tục "${name}" (mã ${code}).`, true);
    });
  });
}

async function loadProcedures() {
  try {
    const data = await (await fetch("api_proxy.php?action=procedures")).json();
    state.procedures = data.procedures || [];
    renderProcedures();
  } catch {
    procGridEl.innerHTML = `<div class="card">Không kết nối được máy chủ dữ liệu thủ tục.</div>`;
  }
}

async function loadHealth() {
  try {
    const data = await (await fetch("api_proxy.php?action=health")).json();
    const neo = data.neo4j || {};
    const vec = data.vector_index || {};
    const nodes = neo.nodes ? Object.values(neo.nodes).reduce((a, b) => a + b, 0) : 0;
    const rels = neo.relationships ? Object.values(neo.relationships).reduce((a, b) => a + b, 0) : 0;
    healthEl.innerHTML = `
      <div>✅ <strong>API FastAPI:</strong> Đang hoạt động</div>
      <div>${neo.status === "ok" ? "✅" : "❌"} <strong>Neo4j Knowledge Graph:</strong> ${nodes} nút · ${rels} quan hệ</div>
      <div>${vec.status === "ok" ? "✅" : "❌"} <strong>Vector Index:</strong> ${vec.chunks || 0} chunks (${vec.embedding_dim || 0} chiều)</div>
      <div>🔐 <strong>Google OAuth 2.0:</strong> ${data.google_oauth_enabled ? "Đã cấu hình Client ID" : "Chế độ Gmail cục bộ (SQLite)"}</div>
    `;
  } catch {
    healthEl.textContent = "❌ Không kết nối được FastAPI Backend.";
  }
}

/* ==================== EVENT LISTENERS ==================== */
homeSearchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = homeSearchInput.value.trim();
  if (!q) return;
  homeSearchInput.value = "";
  sendQuestion(q, true);
});

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = chatInput.value.trim();
  if (!q) return;
  chatInput.value = "";
  sendQuestion(q, false);
});

if (homeMicBtn) {
  homeMicBtn.addEventListener("click", () => startVoiceInput("home"));
}
if (chatMicBtn) {
  chatMicBtn.addEventListener("click", () => startVoiceInput("chat"));
}
if (autoSpeakBtn) {
  autoSpeakBtn.addEventListener("click", () => {
    state.autoSpeak = !state.autoSpeak;
    localStorage.setItem("tthc_auto_speak", state.autoSpeak ? "1" : "0");
    if (!state.autoSpeak) stopSpeaking();
    syncAutoSpeakUI();
  });
}

messagesEl.addEventListener("click", (e) => {
  const btn = e.target.closest(".speak-btn");
  if (!btn) return;
  const raw = decodeURIComponent(btn.getAttribute("data-speak") || "");
  speakAnswer(raw, btn);
});

document.querySelectorAll(".suggest-btn, .featured-btn, .ask-faq-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const q = btn.getAttribute("data-q");
    if (q) sendQuestion(q, true);
  });
});

newChatBtn.addEventListener("click", () => {
  fetch("api_proxy.php?action=reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: state.sessionId }),
  }).catch(() => {});
  state.sessionId = "guest_" + Math.random().toString(36).slice(2, 10);
  clearChatMessages();
  chatInput.focus();
});

historyNewChatBtn.addEventListener("click", () => {
  clearChatMessages();
  switchView("chat");
});

procSearchEl.addEventListener("input", renderProcedures);
filterTabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    filterTabs.forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    state.activeDomain = tab.getAttribute("data-domain") || "";
    renderProcedures();
  });
});

restoreSession();
