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
};

/* ==================== DOM REFS ==================== */
const navItems = document.querySelectorAll(".nav-item");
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
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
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
  let listType = null;

  const closeList = () => {
    if (listType) {
      html += `</${listType}>`;
      listType = null;
    }
  };

  const inline = (line) =>
    line
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
      .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>')
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");

  for (const raw of lines) {
    const line = raw.trim();
    if (!line) {
      closeList();
      continue;
    }
    if (/^---+$/.test(line)) {
      closeList();
      continue;
    }
    if (line.startsWith("### ")) {
      closeList();
      html += `<h4>${inline(line.slice(4))}</h4>`;
      continue;
    }
    if (line.startsWith("## ")) {
      closeList();
      html += `<h3>${inline(line.slice(3))}</h3>`;
      continue;
    }
    if (/^[-*+•]\s+/.test(line)) {
      if (listType !== "ul") {
        closeList();
        html += "<ul>";
        listType = "ul";
      }
      html += `<li>${inline(line.replace(/^[-*+•]\s+/, ""))}</li>`;
      continue;
    }
    if (/^\d+\.\s+/.test(line)) {
      if (listType !== "ol") {
        closeList();
        html += "<ol>";
        listType = "ol";
      }
      html += `<li>${inline(line.replace(/^\d+\.\s+/, ""))}</li>`;
      continue;
    }
    closeList();
    html += `<p>${inline(line)}</p>`;
  }
  closeList();
  return html;
}

const ICON_MOON = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3a7 7 0 0 0 9.79 9.79z"/></svg>`;
const ICON_SUN  = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="M4.93 4.93l1.41 1.41"/><path d="M17.66 17.66l1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="M6.34 17.66l-1.41 1.41"/><path d="M19.07 4.93l-1.41 1.41"/></svg>`;
const ICON_BOT  = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 8V4"/><circle cx="9" cy="14" r="1" fill="currentColor"/><circle cx="15" cy="14" r="1" fill="currentColor"/></svg>`;
const ICON_USER = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 20c1.6-3.5 4.4-5 8-5s6.4 1.5 8 5"/></svg>`;
const ICON_DOC  = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>`;
const ICON_LAW  = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v18"/><path d="M5 7h14"/><path d="M5 7l-2 6h4z"/><path d="M19 7l-2 6h4z"/><path d="M8 21h8"/></svg>`;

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
function switchView(viewName) {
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
    const avatarInner = state.user.picture
      ? `<img src="${escapeHtml(state.user.picture)}" alt="avatar" referrerpolicy="no-referrer" />`
      : escapeHtml(initial);

    authBoxEl.innerHTML = `
      <div class="user-profile">
        <div class="user-avatar">${avatarInner}</div>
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
function clearChatMessages(title = "Cuộc trò chuyện mới") {
  state.conversationId = null;
  chatConvTitleEl.textContent = title;
  messagesEl.querySelectorAll(".msg-row").forEach((el) => el.remove());
  if (chatEmptyEl) chatEmptyEl.style.display = "block";
}

function appendUserMessage(text) {
  if (chatEmptyEl) chatEmptyEl.style.display = "none";
  const row = document.createElement("div");
  row.className = "msg-row user";
  const avatarInner = state.user ? escapeHtml((state.user.name || "U").charAt(0).toUpperCase()) : ICON_USER;
  row.innerHTML = `
    <div class="user-bubble">${escapeHtml(text).replace(/\n/g, "<br/>")}</div>
    <div class="msg-avatar">${avatarInner}</div>
  `;
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function appendLoadingBubble() {
  const row = document.createElement("div");
  row.className = "msg-row bot";
  row.innerHTML = `
    <div class="msg-avatar">${ICON_BOT}</div>
    <div class="bot-bubble">
      <div class="bot-body"><p style="color:var(--text-muted);">Đang tra cứu đồ thị tri thức và tổng hợp câu trả lời...</p></div>
    </div>
  `;
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

function buildBotBubbleHtml(answer, meta = {}) {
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

  return `
    <div class="msg-avatar">${ICON_BOT}</div>
    <div class="bot-bubble">
      <div class="bot-body">${renderMarkdown(answer || "")}</div>
      ${citeHtml}
    </div>
  `;
}

async function sendQuestion(text, startFresh = false) {
  const q = text.trim();
  if (!q || state.isBusy) return;

  if (state.view !== "chat") switchView("chat");
  if (startFresh) clearChatMessages(q.slice(0, 55));
  if (!state.conversationId && chatConvTitleEl.textContent === "Cuộc trò chuyện mới") {
    chatConvTitleEl.textContent = q.slice(0, 55) + (q.length > 55 ? "..." : "");
  }

  state.isBusy = true;
  sendBtn.disabled = true;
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
    loadingRow.innerHTML = buildBotBubbleHtml(data.answer, data);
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
