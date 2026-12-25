/* ==================== ADMIN PAGE: AUTO-SYNC DVCQG & HISTORY ==================== */
const adminState = {
  token: localStorage.getItem("tthc_auth_token") || "",
  user: null,
  googleClientId: (window.APP_CONFIG && window.APP_CONFIG.googleClientId) || "",
  pollTimer: null,
  isRunning: false,
  historyCache: [],
};

const gateEl = document.getElementById("admin-auth-gate");
const dashboardEl = document.getElementById("admin-dashboard");
const gateTitleEl = document.getElementById("gate-title");
const gateDescEl = document.getElementById("gate-desc");
const gateGoogleWrap = document.getElementById("gate-google-wrap");
const adminLoginForm = document.getElementById("admin-login-form");
const adminLoginEmail = document.getElementById("admin-login-email");
const adminLoginPassword = document.getElementById("admin-login-password");
const adminLoginError = document.getElementById("admin-login-error");
const gateForbiddenActions = document.getElementById("gate-forbidden-actions");
const switchAccountBtn = document.getElementById("admin-switch-account-btn");
const userChipEl = document.getElementById("admin-user-chip");

const themeBtn = document.getElementById("admin-theme-btn");
const themeIcon = document.getElementById("admin-theme-icon");
const themeLabel = document.getElementById("admin-theme-label");

const kpiNeo4j = document.getElementById("kpi-neo4j");
const kpiNeo4jSub = document.getElementById("kpi-neo4j-sub");
const kpiVector = document.getElementById("kpi-vector");
const kpiVectorSub = document.getElementById("kpi-vector-sub");
const kpiSchedule = document.getElementById("kpi-schedule");
const kpiScheduleSub = document.getElementById("kpi-schedule-sub");
const kpiLastRun = document.getElementById("kpi-last-run");
const kpiLastRunSub = document.getElementById("kpi-last-run-sub");

const settingsForm = document.getElementById("sync-settings-form");
const cfgEnabled = document.getElementById("cfg-enabled");
const cfgIntervalVal = document.getElementById("cfg-interval-value");
const cfgIntervalUnit = document.getElementById("cfg-interval-unit");
const cfgTime = document.getElementById("cfg-time");
const cfgVector = document.getElementById("cfg-vector");
const cfgNeo4j = document.getElementById("cfg-neo4j");
const cfgRelayUrl = document.getElementById("cfg-relay-url");
const cfgRelayToken = document.getElementById("cfg-relay-token");
const cfgRelayMode = document.getElementById("cfg-relay-mode");
const relayTokenBadge = document.getElementById("relay-token-badge");
const btnTestRelay = document.getElementById("btn-test-relay");
const relayTestResult = document.getElementById("relay-test-result");
const saveSettingsBtn = document.getElementById("save-settings-btn");
const settingsToast = document.getElementById("settings-toast");
const settingsMeta = document.getElementById("settings-meta");

const syncProgressBox = document.getElementById("sync-progress-box");
const collectorBox = document.getElementById("collector-status-box");
const collectorDot = document.getElementById("collector-dot");
const collectorStatusText = document.getElementById("collector-status-text");
const collectorSubMsg = document.getElementById("collector-sub-msg");
const btnCopyCollectorToken = document.getElementById("btn-copy-collector-token");
const syncStageLabel = document.getElementById("sync-stage-label");
const syncCounter = document.getElementById("sync-counter");
const syncBarFill = document.getElementById("sync-bar-fill");
const syncProgressMsg = document.getElementById("sync-progress-msg");
const optForceRebuild = document.getElementById("opt-force-rebuild");
const btnRunSync = document.getElementById("btn-run-sync");
const btnRunDry = document.getElementById("btn-run-dry");
const btnRefreshHistory = document.getElementById("btn-refresh-history");
const historyTbody = document.getElementById("sync-history-tbody");

const detailModal = document.getElementById("sync-detail-modal");
const detailModalBody = document.getElementById("detail-modal-body");
const closeDetailModalBtn = document.getElementById("close-detail-modal");

function esc(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function headers() {
  const h = { "Content-Type": "application/json" };
  if (adminState.token) h["Authorization"] = "Bearer " + adminState.token;
  return h;
}

function fmtVN(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("vi-VN", {
      timeZone: "Asia/Ho_Chi_Minh",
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

function fmtIntervalMinutes(totalMins) {
  const mins = Number(totalMins) || 10080;
  if (mins >= 1440 && mins % 1440 === 0) {
    const days = mins / 1440;
    if (days === 1) return "Hàng ngày";
    if (days === 7) return "Hàng tuần (7 ngày)";
    return `Mỗi ${days} ngày`;
  }
  if (mins >= 60 && mins % 60 === 0) {
    return `Mỗi ${mins / 60} giờ`;
  }
  return `Mỗi ${mins} phút`;
}

function splitIntervalMinutes(totalMins) {
  const mins = Math.max(5, Number(totalMins) || 10080);
  if (mins >= 1440 && mins % 1440 === 0) return { val: mins / 1440, unit: "day" };
  if (mins >= 60 && mins % 60 === 0) return { val: mins / 60, unit: "hour" };
  return { val: mins, unit: "minute" };
}

function updateIntervalBounds() {
  const unit = cfgIntervalUnit.value;
  if (unit === "minute") {
    cfgIntervalVal.min = "5";
    cfgIntervalVal.max = "1440";
    if (Number(cfgIntervalVal.value) < 5) cfgIntervalVal.value = "5";
  } else if (unit === "hour") {
    cfgIntervalVal.min = "1";
    cfgIntervalVal.max = "720";
  } else {
    cfgIntervalVal.min = "1";
    cfgIntervalVal.max = "30";
  }
}

cfgIntervalUnit.addEventListener("change", updateIntervalBounds);
document.querySelectorAll(".preset-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    cfgIntervalUnit.value = chip.getAttribute("data-unit") || "day";
    updateIntervalBounds();
    cfgIntervalVal.value = chip.getAttribute("data-val") || "7";
  });
});

function statusMeta(status) {
  const map = {
    updated: { label: "Đã cập nhật luật mới", cls: "badge-success" },
    no_change: { label: "Không có thay đổi", cls: "badge-neutral" },
    dry_run: { label: "Kiểm tra thử", cls: "badge-info" },
    running: { label: "Đang đồng bộ...", cls: "badge-running" },
    partial: { label: "Hoàn tất (có cảnh báo)", cls: "badge-warn" },
    failed: { label: "Thất bại", cls: "badge-error" },
  };
  return map[status] || { label: status || "Không rõ", cls: "badge-neutral" };
}

function triggerLabel(t) {
  if (t === "scheduled") return "Tự động theo lịch";
  if (t === "cli") return "Lệnh CLI";
  if (t === "manual_edit") return "Chỉnh sửa bằng tay";
  return "Thủ công (Admin)";
}

/* ==================== THEME ==================== */
function syncTheme() {
  const cur = document.documentElement.getAttribute("data-theme") || "light";
  themeIcon.textContent = cur === "dark" ? "☀️" : "🌙";
  themeLabel.textContent = cur === "dark" ? "Sáng" : "Tối";
}

themeBtn.addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme") || "light";
  const next = cur === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("tthc_theme", next);
  syncTheme();
});
syncTheme();

/* ==================== AUTH & GOOGLE SIGN-IN ==================== */
let gsiReady = false;
function mountAdminGoogleBtn() {
  if (!adminState.googleClientId) {
    gateGoogleWrap.hidden = true;
    return;
  }
  gateGoogleWrap.hidden = false;
  const slot = document.getElementById("admin-gsi-slot");
  const attempt = (tries = 25) => {
    if (window.google && window.google.accounts && window.google.accounts.id) {
      if (!gsiReady) {
        window.google.accounts.id.initialize({
          client_id: adminState.googleClientId,
          callback: handleGoogleLogin,
          auto_select: false,
        });
        gsiReady = true;
      }
      slot.innerHTML = "";
      window.google.accounts.id.renderButton(slot, {
        type: "standard",
        theme: "outline",
        size: "large",
        text: "signin_with",
        locale: "vi",
        width: 320,
      });
    } else if (tries > 0) {
      setTimeout(() => attempt(tries - 1), 200);
    }
  };
  attempt();
}

async function handleGoogleLogin(resp) {
  adminLoginError.hidden = true;
  try {
    const r = await fetch("api_proxy.php?action=auth_google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ credential: resp.credential }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Lỗi xác thực Google");
    adminState.token = data.token;
    localStorage.setItem("tthc_auth_token", data.token);
    await bootstrapAdmin();
  } catch (err) {
    adminLoginError.textContent = err.message;
    adminLoginError.hidden = false;
  }
}

adminLoginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  adminLoginError.hidden = true;
  try {
    const r = await fetch("api_proxy.php?action=auth_login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: adminLoginEmail.value.trim(),
        password: adminLoginPassword.value,
      }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Sai email hoặc mật khẩu.");
    adminLoginPassword.value = "";
    adminState.token = data.token;
    localStorage.setItem("tthc_auth_token", data.token);
    await bootstrapAdmin();
  } catch (err) {
    adminLoginError.textContent = err.message;
    adminLoginError.hidden = false;
  }
});

switchAccountBtn.addEventListener("click", () => {
  adminState.token = "";
  adminState.user = null;
  localStorage.removeItem("tthc_auth_token");
  showLoginGate();
});

function showLoginGate(forbiddenEmail = "") {
  dashboardEl.hidden = true;
  gateEl.hidden = false;
  userChipEl.hidden = true;
  stopPolling();

  if (forbiddenEmail) {
    gateTitleEl.textContent = "Không có quyền Quản trị viên";
    gateDescEl.textContent = `Tài khoản ${forbiddenEmail} hiện là người dùng thường. Vui lòng đăng nhập bằng tài khoản Quản trị viên để cấu hình đồng bộ Cổng DVCQG.`;
    gateGoogleWrap.hidden = true;
    adminLoginForm.hidden = true;
    gateForbiddenActions.hidden = false;
  } else {
    gateTitleEl.textContent = "Đăng nhập Quản trị viên";
    gateDescEl.textContent = "Đăng nhập bằng tài khoản Quản trị viên để cấu hình tự động kéo dữ liệu luật mới từ Cổng DVCQG và xem lịch sử cập nhật.";
    adminLoginForm.hidden = false;
    gateForbiddenActions.hidden = true;
    mountAdminGoogleBtn();
  }
}

function renderAdminChip(user) {
  const initial = (user.name || user.email || "A").charAt(0).toUpperCase();
  const avatar = user.picture
    ? `<img src="${esc(user.picture)}" alt="avatar" referrerpolicy="no-referrer" />`
    : `<span>${esc(initial)}</span>`;
  userChipEl.innerHTML = `
    <div class="admin-chip-avatar${user.picture ? " has-photo" : ""}">${avatar}</div>
    <div class="admin-chip-meta">
      <strong>${esc(user.name)}</strong>
      <span>Quản trị viên</span>
    </div>
  `;
  userChipEl.hidden = false;
}

/* ==================== RENDER DASHBOARD ==================== */
function renderStatusPayload(data) {
  const health = data.kb_health || {};
  const neo = health.neo4j || {};
  const vec = health.vector_index || {};
  const settings = data.settings || {};
  const progress = data.progress || {};
  const history = data.history || [];

  adminState.historyCache = history;

  const procs = (neo.nodes && neo.nodes.ThuTuc) || 0;
  const totalNodes = neo.nodes ? Object.values(neo.nodes).reduce((a, b) => a + b, 0) : 0;
  const totalRels = neo.relationships ? Object.values(neo.relationships).reduce((a, b) => a + b, 0) : 0;
  kpiNeo4j.textContent = `${procs} thủ tục`;
  kpiNeo4jSub.textContent = `${totalNodes.toLocaleString("vi-VN")} nút · ${totalRels.toLocaleString("vi-VN")} quan hệ`;

  kpiVector.textContent = `${vec.chunks || 0} chunks`;
  kpiVectorSub.textContent = vec.embedding_dim ? `Vector ${vec.embedding_dim.toLocaleString("vi-VN")} chiều · RRF + BM25` : "Chưa nạp chỉ mục";

  if (settings.enabled) {
    kpiSchedule.textContent = "Đang bật";
    kpiSchedule.className = "kpi-value kpi-on";
    const mins = settings.interval_minutes || (settings.interval_hours || 168) * 60;
    kpiScheduleSub.textContent = `${fmtIntervalMinutes(mins)} · Kế tiếp: ${fmtVN(settings.next_run_at)}`;
  } else {
    kpiSchedule.textContent = "Đang tắt";
    kpiSchedule.className = "kpi-value kpi-off";
    kpiScheduleSub.textContent = "Chỉ chạy khi bấm thủ công hoặc CLI";
  }

  if (collectorDot && collectorStatusText && collectorBox) {
    if (settings.collector_online) {
      collectorDot.className = "status-dot on";
      collectorBox.classList.add("is-online");
      const hostName = settings.collector_host ? ` · ${settings.collector_host}` : "";
      collectorStatusText.textContent = `Collector Việt Nam: Đang kết nối (Online${hostName})`;
      if (collectorSubMsg) {
        collectorSubMsg.innerHTML =
          `Sẵn sàng kéo trực tiếp 49 thủ tục từ <code>dichvucong.gov.vn</code> bằng IP Việt Nam (~15s). Lần báo tín hiệu gần nhất: ${esc(fmtVN(settings.collector_last_seen))}.`;
      }
    } else {
      collectorDot.className = "status-dot off";
      collectorBox.classList.remove("is-online");
      collectorStatusText.textContent = "Collector Việt Nam: Chưa bật (Offline)";
      if (collectorSubMsg) {
        collectorSubMsg.innerHTML =
          `Mở file <code>deploy\\start_vn_collector.bat</code> trên máy Windows ở Việt Nam (dán Mã kết nối lần đầu) để cả <strong>Lịch tự động</strong> và nút <strong>Kéo dữ liệu ngay</strong> chạy xanh 100% không bị Geo-blocking.`;
      }
    }
  }

  if (history.length > 0) {
    const latest = history[0];
    const sm = statusMeta(latest.status);
    kpiLastRun.textContent = sm.label;
    kpiLastRunSub.textContent = `${fmtVN(latest.started_at)} · Đổi ${latest.changed_count} thủ tục`;
  } else {
    kpiLastRun.textContent = "Chưa chạy";
    kpiLastRunSub.textContent = "Nhấn 'Kéo & Cập nhật' để kiểm tra ngay";
  }

  renderProgress(progress);
  renderHistoryTable(history);
}

function populateSettingsForm(settings) {
  cfgEnabled.checked = Boolean(settings.enabled);
  const mins = settings.interval_minutes || (settings.interval_hours || 168) * 60;
  const parts = splitIntervalMinutes(mins);
  cfgIntervalUnit.value = parts.unit;
  updateIntervalBounds();
  cfgIntervalVal.value = String(parts.val);

  const hh = String(settings.run_hour ?? 2).padStart(2, "0");
  const mm = String(settings.run_minute ?? 0).padStart(2, "0");
  cfgTime.value = `${hh}:${mm}`;
  cfgVector.checked = Boolean(settings.auto_rebuild_vector);
  cfgNeo4j.checked = Boolean(settings.auto_reload_neo4j);
  if (cfgRelayUrl) cfgRelayUrl.value = settings.relay_url || "";
  if (cfgRelayMode) cfgRelayMode.value = settings.relay_mode || "relay";
  if (cfgRelayToken) {
    cfgRelayToken.value = "";
    cfgRelayToken.placeholder = settings.relay_token_set
      ? "Đã lưu Token (để trống để giữ nguyên)"
      : "Nhập SYNC_API_TOKEN từ config.php...";
  }
  if (relayTokenBadge) relayTokenBadge.hidden = !settings.relay_token_set;

  const nextTxt = settings.enabled && settings.next_run_at
    ? `Lần chạy tự động tiếp theo: ${fmtVN(settings.next_run_at)} (giờ VN).`
    : "Tự động cập nhật đang tắt.";
  const relayTxt = settings.relay_url
    ? ` Đang kết nối qua Trạm Tenten VN (${settings.relay_mode === "export" ? "Export" : "Relay"}).`
    : "";
  const updTxt = settings.updated_at
    ? ` Cập nhật cấu hình lúc ${fmtVN(settings.updated_at)} bởi ${settings.updated_by || "system"}.`
    : "";
  settingsMeta.textContent = nextTxt + relayTxt + updTxt;
}

function renderProgress(progress) {
  const running = Boolean(progress.running);
  adminState.isRunning = running;
  btnRunSync.disabled = running;
  btnRunDry.disabled = running;

  const cur = Number(progress.current || 0);
  const tot = Number(progress.total || 0);
  const pct = tot > 0 ? Math.min(100, Math.round((cur / tot) * 100)) : (running ? 15 : (progress.stage === "done" ? 100 : 0));

  const stageNames = {
    idle: "Sẵn sàng",
    starting: "Đang khởi tạo...",
    fetching: "Đang kéo dữ liệu từ Cổng DVCQG...",
    diffing: "Đang so sánh thay đổi pháp lý...",
    saving: "Đang lưu dữ liệu chuẩn hóa...",
    vector: "Đang cập nhật Vector Index...",
    neo4j: "Đang đồng bộ Đồ thị Neo4j...",
    done: "Hoàn tất",
    error: "Có lỗi xảy ra",
  };

  syncStageLabel.textContent = stageNames[progress.stage] || "Sẵn sàng";
  syncCounter.textContent = tot > 0 ? `${cur}/${tot} (${pct}%)` : (running ? "Đang xử lý..." : "—");
  syncBarFill.style.width = `${pct}%`;
  syncProgressBox.classList.toggle("is-running", running);
  syncProgressBox.classList.toggle("is-error", progress.stage === "error");
  syncProgressMsg.textContent = progress.message || "Sẵn sàng kiểm tra và đồng bộ dữ liệu từ Cổng DVCQG.";

  if (running) {
    startPolling();
  } else {
    stopPolling();
  }
}

function renderHistoryTable(history) {
  if (!history || history.length === 0) {
    historyTbody.innerHTML = `<tr><td colspan="6" class="table-empty">Chưa có lịch sử cập nhật nào. Hãy bấm <strong>Kiểm tra thay đổi (Dry-run)</strong> hoặc <strong>Kéo &amp; Cập nhật luật mới ngay</strong> để chạy phiên đầu tiên!</td></tr>`;
    return;
  }

  historyTbody.innerHTML = history
    .map((item) => {
      const sm = statusMeta(item.status);
      const dur = item.duration_ms ? `${(item.duration_ms / 1000).toFixed(1)}s` : "—";
      const statsText = `${item.fetched_ok}/${item.total_checked} tải OK · <strong>${item.changed_count} đổi</strong>`;
      const extraTag = item.neo4j_reloaded ? ` <span class="mini-tag">Neo4j ✓</span>` : "";
      const vecTag = item.reembedded_chunks > 0 ? ` <span class="mini-tag">+${item.reembedded_chunks} vec</span>` : "";
      return `
        <tr>
          <td data-label="Thời gian">${esc(fmtVN(item.started_at))}</td>
          <td data-label="Nguồn">
            <div class="td-strong">${esc(triggerLabel(item.trigger_type))}</div>
            <div class="td-sub">${esc(item.triggered_by)}</div>
          </td>
          <td data-label="Trạng thái"><span class="status-badge ${sm.cls}">${esc(sm.label)}</span></td>
          <td data-label="Thống kê">${statsText}${extraTag}${vecTag}</td>
          <td data-label="Thời lượng">${esc(dur)}</td>
          <td data-label="Chi tiết">
            <div class="td-summary">${esc(item.summary)}</div>
            <button type="button" class="link-btn view-detail-btn" data-id="${esc(item.id)}">Xem chi tiết →</button>
          </td>
        </tr>
      `;
    })
    .join("");
}

/* ==================== API ACTIONS ==================== */
async function fetchStatus(alsoFillForm = false) {
  const r = await fetch("api_proxy.php?action=admin_sync_status", { headers: headers() });
  if (r.status === 401) {
    showLoginGate();
    return;
  }
  if (r.status === 403) {
    showLoginGate(adminState.user ? adminState.user.email : "");
    return;
  }
  const data = await r.json();
  if (!r.ok) throw new Error(data.detail || "Không tải được trạng thái đồng bộ.");
  renderStatusPayload(data);
  if (alsoFillForm && data.settings) {
    populateSettingsForm(data.settings);
  }
}

function startPolling() {
  if (adminState.pollTimer) return;
  adminState.pollTimer = setInterval(() => {
    fetchStatus(false).catch(() => {});
  }, 3000);
}

function stopPolling() {
  if (adminState.pollTimer) {
    clearInterval(adminState.pollTimer);
    adminState.pollTimer = null;
  }
}

settingsForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  saveSettingsBtn.disabled = true;
  settingsToast.hidden = true;
  try {
    const rawVal = Math.max(1, parseInt(cfgIntervalVal.value, 10) || 1);
    const unit = cfgIntervalUnit.value;
    let intervalMinutes = rawVal;
    if (unit === "hour") intervalMinutes = rawVal * 60;
    else if (unit === "day") intervalMinutes = rawVal * 1440;
    if (intervalMinutes < 5) intervalMinutes = 5;
    if (intervalMinutes > 43200) intervalMinutes = 43200;

    const [hhStr, mmStr] = String(cfgTime.value || "02:00").split(":");
    const runHour = Math.max(0, Math.min(23, parseInt(hhStr, 10) || 0));
    const runMinute = Math.max(0, Math.min(59, parseInt(mmStr, 10) || 0));

    const payload = {
      enabled: cfgEnabled.checked,
      interval_minutes: intervalMinutes,
      run_hour: runHour,
      run_minute: runMinute,
      auto_rebuild_vector: cfgVector.checked,
      auto_reload_neo4j: cfgNeo4j.checked,
      relay_url: cfgRelayUrl ? cfgRelayUrl.value.trim() : "",
      relay_mode: cfgRelayMode ? cfgRelayMode.value : "relay",
    };
    if (cfgRelayToken && cfgRelayToken.value.trim()) {
      payload.relay_token = cfgRelayToken.value.trim();
    }
    const r = await fetch("api_proxy.php?action=admin_sync_save", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify(payload),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Lưu cấu hình thất bại.");
    populateSettingsForm(data.settings);
    settingsToast.textContent = "✓ Đã lưu cấu hình thành công!";
    settingsToast.className = "admin-toast ok";
    settingsToast.hidden = false;
    await fetchStatus(false);
    setTimeout(() => { settingsToast.hidden = true; }, 4000);
  } catch (err) {
    settingsToast.textContent = "✕ " + err.message;
    settingsToast.className = "admin-toast err";
    settingsToast.hidden = false;
  } finally {
    saveSettingsBtn.disabled = false;
  }
});

async function triggerSync(dryRun) {
  btnRunSync.disabled = true;
  btnRunDry.disabled = true;
  try {
    const r = await fetch("api_proxy.php?action=admin_sync_run", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({
        dry_run: Boolean(dryRun),
        force_rebuild: dryRun ? false : Boolean(optForceRebuild.checked),
      }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Không thể khởi chạy đồng bộ.");
    renderProgress(data.progress || { running: true, stage: "starting", message: "Đang bắt đầu đồng bộ..." });
    startPolling();
    await fetchStatus(false);
  } catch (err) {
    syncProgressMsg.textContent = "Lỗi: " + err.message;
    syncProgressBox.classList.add("is-error");
    btnRunSync.disabled = false;
    btnRunDry.disabled = false;
  }
}

btnRunSync.addEventListener("click", () => triggerSync(false));
btnRunDry.addEventListener("click", () => triggerSync(true));
btnRefreshHistory.addEventListener("click", () => fetchStatus(false));

if (btnCopyCollectorToken) {
  btnCopyCollectorToken.addEventListener("click", async () => {
    const old = btnCopyCollectorToken.textContent;
    btnCopyCollectorToken.disabled = true;
    try {
      const r = await fetch("api_proxy.php?action=admin_collector_token", { headers: headers() });
      const data = await r.json();
      if (!r.ok || !data.collector_token) throw new Error(data.detail || "Không lấy được Mã kết nối.");
      await navigator.clipboard.writeText(data.collector_token);
      btnCopyCollectorToken.textContent = "Đã chép Mã ✓";
      setTimeout(() => { btnCopyCollectorToken.textContent = old; }, 2200);
    } catch (err) {
      btnCopyCollectorToken.textContent = "Lỗi sao chép";
      setTimeout(() => { btnCopyCollectorToken.textContent = old; }, 2000);
    } finally {
      btnCopyCollectorToken.disabled = false;
    }
  });
}

if (btnTestRelay) {
  btnTestRelay.addEventListener("click", async () => {
    btnTestRelay.disabled = true;
    relayTestResult.hidden = false;
    relayTestResult.className = "admin-toast";
    relayTestResult.textContent = "⏳ Đang kiểm tra AWS EC2 → Tenten → dichvucong.gov.vn...";
    try {
      const r = await fetch("api_proxy.php?action=admin_sync_test_relay", {
        method: "POST",
        headers: headers(),
        body: JSON.stringify({
          relay_url: cfgRelayUrl ? cfgRelayUrl.value.trim() : "",
          relay_token: cfgRelayToken ? cfgRelayToken.value.trim() : "",
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Lỗi kết nối Trạm Tenten.");

      const dvc = data.dvcqg_test || {};
      if (!data.token_ok) {
        relayTestResult.className = "admin-toast err";
        relayTestResult.textContent = `✕ Kết nối Tenten OK nhưng lỗi Token: ${data.token_error}`;
      } else if (dvc.reachable) {
        relayTestResult.className = "admin-toast ok";
        relayTestResult.textContent = `✓ Thành công 100%! Tenten (PHP ${data.php_version}) gọi dichvucong.gov.vn OK (${dvc.latency_ms}ms) · Token hợp lệ.`;
      } else {
        relayTestResult.className = "admin-toast err";
        relayTestResult.textContent = `✕ Tenten OK nhưng gọi dichvucong.gov.vn thất bại: ${dvc.error || "Timeout"}`;
      }
    } catch (err) {
      relayTestResult.className = "admin-toast err";
      relayTestResult.textContent = "✕ " + err.message;
    } finally {
      btnTestRelay.disabled = false;
    }
  });
}

/* Copy CLI buttons */
document.querySelectorAll(".cli-copy-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const text = btn.getAttribute("data-copy") || "";
    try {
      await navigator.clipboard.writeText(text);
      const old = btn.textContent;
      btn.textContent = "Đã chép ✓";
      setTimeout(() => { btn.textContent = old; }, 1600);
    } catch {}
  });
});

/* Detail Modal */
historyTbody.addEventListener("click", (e) => {
  const btn = e.target.closest(".view-detail-btn");
  if (!btn) return;
  const id = btn.getAttribute("data-id");
  const item = adminState.historyCache.find((x) => x.id === id);
  if (!item) return;

  const sm = statusMeta(item.status);
  const changedHtml = (item.changed_details && item.changed_details.length)
    ? `<ul class="detail-change-list">${item.changed_details
        .map(
          (c) => `<li><strong>${esc(c.ma_thu_tuc)}</strong> — ${esc(c.ten_thu_tuc)}<div class="change-fields">Thay đổi: ${esc((c.changed_fields || []).join(", "))}</div></li>`
        )
        .join("")}</ul>`
    : `<p class="muted-p">Không phát hiện thủ tục nào thay đổi trong phiên này.</p>`;

  const failedHtml = (item.failed_details && item.failed_details.length)
    ? `<h4 style="margin-top:14px;color:#dc2626;">Thủ tục lỗi kết nối (${item.failed_details.length}):</h4>
       <ul class="detail-change-list">${item.failed_details
         .map((f) => `<li><strong>${esc(f.ma_thu_tuc)}</strong>: ${esc(f.error)}</li>`)
         .join("")}</ul>`
    : "";

  const errHtml = item.error_message
    ? `<div class="form-error" style="margin-top:10px;">Chi tiết lỗi: ${esc(item.error_message)}</div>`
    : "";

  detailModalBody.innerHTML = `
    <div class="detail-meta-grid">
      <div><span>Mã phiên:</span> <code>${esc(item.id)}</code></div>
      <div><span>Trạng thái:</span> <span class="status-badge ${sm.cls}">${esc(sm.label)}</span></div>
      <div><span>Bắt đầu:</span> ${esc(fmtVN(item.started_at))}</div>
      <div><span>Kết thúc:</span> ${esc(fmtVN(item.finished_at))}</div>
      <div><span>Nguồn kích hoạt:</span> ${esc(triggerLabel(item.trigger_type))} (${esc(item.triggered_by)})</div>
      <div><span>Thống kê:</span> Tải ${item.fetched_ok}/${item.total_checked} · Đổi ${item.changed_count} · Embed mới ${item.reembedded_chunks} · Neo4j: ${item.neo4j_reloaded ? "Đã nạp" : "Không đổi"}</div>
    </div>
    <p style="margin:12px 0;font-size:13.8px;"><strong>Tóm tắt:</strong> ${esc(item.summary)}</p>
    <h4 style="margin-bottom:6px;">Danh sách thủ tục thay đổi (${(item.changed_details || []).length}):</h4>
    ${changedHtml}
    ${failedHtml}
    ${errHtml}
  `;
  detailModal.hidden = false;
});

closeDetailModalBtn.addEventListener("click", () => { detailModal.hidden = true; });
detailModal.addEventListener("click", (e) => {
  if (e.target === detailModal) detailModal.hidden = true;
});

/* ==================== BOOTSTRAP ==================== */
async function bootstrapAdmin() {
  try {
    const cfg = await (await fetch("api_proxy.php?action=auth_config")).json();
    if (cfg.google_client_id) adminState.googleClientId = cfg.google_client_id;
  } catch {}

  if (!adminState.token) {
    showLoginGate();
    return;
  }

  try {
    const r = await fetch("api_proxy.php?action=auth_me", { headers: headers() });
    if (!r.ok) throw new Error("unauthorized");
    const data = await r.json();
    adminState.user = data.user;
    if (!adminState.user.is_admin) {
      showLoginGate(adminState.user.email);
      return;
    }
    renderAdminChip(adminState.user);
    gateEl.hidden = true;
    dashboardEl.hidden = false;
    await fetchStatus(true);
    loadAdminProcedures().catch(() => {});
  } catch {
    adminState.token = "";
    localStorage.removeItem("tthc_auth_token");
    showLoginGate();
  }
}

/* ==================== TAB SWITCHER & MANUAL PROCEDURE EDITOR ==================== */
const adminTabBtns = document.querySelectorAll(".admin-nav-tab");
const tabSyncPane = document.getElementById("admin-tab-sync");
const tabEditorPane = document.getElementById("admin-tab-editor");
const editorProcCountEl = document.getElementById("editor-proc-count");

const edSearchEl = document.getElementById("ed-search");
const edDomainTabs = document.querySelectorAll(".ed-domain-tab");
const edProcListEl = document.getElementById("ed-proc-list");
const edEmptyStateEl = document.getElementById("ed-empty-state");
const edFormEl = document.getElementById("ed-form");
const edCodeBadgeEl = document.getElementById("ed-code-badge");
const edTitlePreviewEl = document.getElementById("ed-title-preview");
const edSaveBannerEl = document.getElementById("ed-save-banner");
const edReloadBtn = document.getElementById("ed-reload-btn");
const edSaveTopBtn = document.getElementById("ed-save-top-btn");
const edSaveBottomBtn = document.getElementById("ed-save-bottom-btn");

const edTenEl = document.getElementById("ed-ten");
const edLinhVucEl = document.getElementById("ed-linh-vuc");
const edThoiHanEl = document.getElementById("ed-thoi-han");
const edLePhiEl = document.getElementById("ed-le-phi");
const edCoQuanEl = document.getElementById("ed-co-quan");
const edHinhThucEl = document.getElementById("ed-hinh-thuc");
const edKetQuaEl = document.getElementById("ed-ket-qua");
const edNoteEl = document.getElementById("ed-note");

const edDocsListEl = document.getElementById("ed-docs-list");
const edStepsListEl = document.getElementById("ed-steps-list");
const edCondsListEl = document.getElementById("ed-conds-list");
const edLawsListEl = document.getElementById("ed-laws-list");
const edDocsCountEl = document.getElementById("ed-docs-count");
const edStepsCountEl = document.getElementById("ed-steps-count");
const edCondsCountEl = document.getElementById("ed-conds-count");
const edLawsCountEl = document.getElementById("ed-laws-count");

const editorState = {
  procedures: [],
  activeDomain: "",
  selectedCode: "",
  currentProc: null,
};

adminTabBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.getAttribute("data-admin-tab");
    adminTabBtns.forEach((b) => {
      const active = b === btn;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    tabSyncPane.hidden = tab !== "sync";
    tabEditorPane.hidden = tab !== "editor";
    if (tab === "editor" && editorState.procedures.length === 0) {
      loadAdminProcedures();
    }
  });
});

async function loadAdminProcedures() {
  try {
    const r = await fetch("api_proxy.php?action=admin_procedures", { headers: headers() });
    if (!r.ok) return;
    const data = await r.json();
    editorState.procedures = data.procedures || [];
    if (editorProcCountEl) editorProcCountEl.textContent = editorState.procedures.length;
    renderEditorProcList();
  } catch {
    if (edProcListEl) edProcListEl.textContent = "Không tải được danh sách thủ tục.";
  }
}

function renderEditorProcList() {
  const q = (edSearchEl ? edSearchEl.value : "").trim().toLowerCase();
  const filtered = editorState.procedures.filter((p) => {
    const okD = !editorState.activeDomain || (p.linh_vuc || "").toLowerCase().includes(editorState.activeDomain.toLowerCase());
    const okQ =
      !q ||
      (p.ma_thu_tuc || "").toLowerCase().includes(q) ||
      (p.ten_thu_tuc || "").toLowerCase().includes(q);
    return okD && okQ;
  });

  if (!filtered.length) {
    edProcListEl.innerHTML = `<div class="muted-p" style="padding:12px 4px;">Không tìm thấy thủ tục phù hợp.</div>`;
    return;
  }

  edProcListEl.innerHTML = filtered
    .map(
      (p) => `
      <button type="button" class="ed-proc-item${p.ma_thu_tuc === editorState.selectedCode ? " active" : ""}" data-code="${esc(p.ma_thu_tuc)}">
        <div class="ed-proc-item-top">
          <span class="proc-code">${esc(p.ma_thu_tuc)}</span>
          <span class="ed-proc-mini">${p.so_giay_to} giấy tờ · ${p.so_buoc} bước</span>
        </div>
        <div class="ed-proc-item-name">${esc(p.ten_thu_tuc)}</div>
      </button>
    `
    )
    .join("");
}

if (edSearchEl) edSearchEl.addEventListener("input", renderEditorProcList);
edDomainTabs.forEach((t) => {
  t.addEventListener("click", () => {
    edDomainTabs.forEach((x) => x.classList.remove("active"));
    t.classList.add("active");
    editorState.activeDomain = t.getAttribute("data-domain") || "";
    renderEditorProcList();
  });
});

if (edProcListEl) {
  edProcListEl.addEventListener("click", (e) => {
    const btn = e.target.closest(".ed-proc-item");
    if (!btn) return;
    openProcedureForEdit(btn.getAttribute("data-code"));
  });
}

async function openProcedureForEdit(code) {
  if (!code) return;
  editorState.selectedCode = code;
  renderEditorProcList();
  edSaveBannerEl.hidden = true;
  try {
    const r = await fetch(`api_proxy.php?action=admin_proc_detail&id=${encodeURIComponent(code)}`, {
      headers: headers(),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Không tải được chi tiết thủ tục.");
    editorState.currentProc = data.procedure;
    populateEditorForm(data.procedure);
  } catch (err) {
    edSaveBannerEl.textContent = "✕ " + err.message;
    edSaveBannerEl.className = "admin-toast err";
    edSaveBannerEl.hidden = false;
  }
}

function updateSectionCounts() {
  edDocsCountEl.textContent = edDocsListEl.querySelectorAll(".ed-repeat-item").length;
  edStepsCountEl.textContent = edStepsListEl.querySelectorAll(".ed-repeat-item").length;
  edCondsCountEl.textContent = edCondsListEl.querySelectorAll(".ed-repeat-item").length;
  edLawsCountEl.textContent = edLawsListEl.querySelectorAll(".ed-repeat-item").length;
}

function addDocRow(doc = {}) {
  const row = document.createElement("div");
  row.className = "ed-repeat-item";
  row.dataset.id = doc.id || "";
  row.dataset.maGiayTo = doc.ma_giay_to || "";
  row.innerHTML = `
    <div class="ed-row-top">
      <input type="text" class="ed-input ed-doc-case" placeholder="Trường hợp áp dụng (VD: Hồ sơ chung)" value="${esc(doc.truong_hop_ap_dung || "Hồ sơ chung")}" />
      <select class="admin-select ed-doc-loai">
        <option value="nop"${doc.loai !== "xuat_trinh" ? " selected" : ""}>Nộp</option>
        <option value="xuat_trinh"${doc.loai === "xuat_trinh" ? " selected" : ""}>Xuất trình</option>
      </select>
      <label class="ed-inline-chk"><input type="checkbox" class="ed-doc-req"${doc.bat_buoc !== false ? " checked" : ""} /> Bắt buộc</label>
      <input type="number" min="0" class="ed-num ed-doc-chinh" title="Số bản chính" value="${Number(doc.ban_chinh ?? 1)}" />
      <input type="number" min="0" class="ed-num ed-doc-sao" title="Số bản sao" value="${Number(doc.ban_sao ?? 0)}" />
      <button type="button" class="btn-del ed-rm-row" title="Xóa dòng này">✕</button>
    </div>
    <textarea rows="2" class="ed-textarea ed-doc-ten" placeholder="Tên giấy tờ, thành phần hồ sơ...">${esc(doc.ten || "")}</textarea>
  `;
  edDocsListEl.appendChild(row);
  updateSectionCounts();
}

function addStepRow(step = {}) {
  const idx = edStepsListEl.querySelectorAll(".ed-repeat-item").length + 1;
  const row = document.createElement("div");
  row.className = "ed-repeat-item";
  row.innerHTML = `
    <div class="ed-row-top">
      <input type="text" class="ed-input ed-step-name" placeholder="Tên bước" value="${esc(step.ten_buoc || `Bước ${idx}`)}" />
      <input type="text" class="ed-input ed-step-group" placeholder="Nhóm trường hợp" value="${esc(step.nhom_truong_hop || "Chung")}" />
      <button type="button" class="btn-del ed-rm-row" title="Xóa bước">✕</button>
    </div>
    <textarea rows="3" class="ed-textarea ed-step-desc" placeholder="Mô tả chi tiết trình tự thực hiện...">${esc(step.mo_ta || "")}</textarea>
  `;
  edStepsListEl.appendChild(row);
  updateSectionCounts();
}

function addCondRow(cond = {}) {
  const row = document.createElement("div");
  row.className = "ed-repeat-item";
  row.innerHTML = `
    <div class="ed-row-top">
      <input type="text" class="ed-input ed-cond-group" placeholder="Nhóm điều kiện" value="${esc(cond.nhom_truong_hop || "Điều kiện chung")}" />
      <button type="button" class="btn-del ed-rm-row" title="Xóa điều kiện">✕</button>
    </div>
    <textarea rows="2" class="ed-textarea ed-cond-desc" placeholder="Mô tả điều kiện thực hiện...">${esc(cond.mo_ta || "")}</textarea>
  `;
  edCondsListEl.appendChild(row);
  updateSectionCounts();
}

function addLawRow(law = {}) {
  const row = document.createElement("div");
  row.className = "ed-repeat-item";
  row.dataset.id = law.id || "";
  row.innerHTML = `
    <div class="ed-row-top">
      <input type="text" class="ed-input ed-law-code" style="max-width:210px;" placeholder="Số hiệu (VD: 116/2026/TT-BCA)" value="${esc(law.so_hieu || "")}" />
      <input type="text" class="ed-input ed-law-name" placeholder="Tên văn bản pháp lý..." value="${esc(law.ten || "")}" />
      <button type="button" class="btn-del ed-rm-row" title="Xóa văn bản">✕</button>
    </div>
  `;
  edLawsListEl.appendChild(row);
  updateSectionCounts();
}

function populateEditorForm(p) {
  edEmptyStateEl.hidden = true;
  edFormEl.hidden = false;
  edCodeBadgeEl.textContent = `Mã thủ tục: ${p.ma_thu_tuc}`;
  edTitlePreviewEl.textContent = p.ten_thu_tuc || "";
  edTenEl.value = p.ten_thu_tuc || "";
  edLinhVucEl.value = p.linh_vuc || "Hộ tịch";
  edThoiHanEl.value = p.thoi_han_giai_quyet || "";
  edLePhiEl.value = p.le_phi || "";
  edCoQuanEl.value = (p.co_quan_thuc_hien || []).map((c) => c.ten || "").filter(Boolean).join("\n");
  edHinhThucEl.value = (p.hinh_thuc_nop || []).join("\n");
  edKetQuaEl.value = (p.ket_qua_giai_quyet || []).map((k) => k.ten || "").filter(Boolean).join("\n");
  edNoteEl.value = "";

  edDocsListEl.innerHTML = "";
  (p.thanh_phan_ho_so || []).forEach((d) => addDocRow(d));
  edStepsListEl.innerHTML = "";
  (p.trinh_tu_thuc_hien || []).forEach((s) => addStepRow(s));
  edCondsListEl.innerHTML = "";
  (p.dieu_kien || []).forEach((c) => addCondRow(c));
  edLawsListEl.innerHTML = "";
  (p.can_cu_phap_ly || []).forEach((l) => addLawRow(l));
  updateSectionCounts();
}

document.getElementById("ed-add-doc-btn").addEventListener("click", () => addDocRow());
document.getElementById("ed-add-step-btn").addEventListener("click", () => addStepRow());
document.getElementById("ed-add-cond-btn").addEventListener("click", () => addCondRow());
document.getElementById("ed-add-law-btn").addEventListener("click", () => addLawRow());

edFormEl.addEventListener("click", (e) => {
  const rm = e.target.closest(".ed-rm-row");
  if (!rm) return;
  const item = rm.closest(".ed-repeat-item");
  if (item) {
    item.remove();
    updateSectionCounts();
  }
});

edReloadBtn.addEventListener("click", () => {
  if (editorState.selectedCode) openProcedureForEdit(editorState.selectedCode);
});

edFormEl.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!editorState.selectedCode) return;

  edSaveTopBtn.disabled = true;
  edSaveBottomBtn.disabled = true;
  edSaveBannerEl.textContent = "⏳ Đang lưu thủ tục, cập nhật Vector Index tăng dần và đồng bộ Đồ thị Neo4j...";
  edSaveBannerEl.className = "admin-toast";
  edSaveBannerEl.hidden = false;

  const linesToList = (val) =>
    String(val || "")
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean);

  const docs = Array.from(edDocsListEl.querySelectorAll(".ed-repeat-item"))
    .map((row) => ({
      id: row.dataset.id || "",
      ma_giay_to: row.dataset.maGiayTo || "",
      truong_hop_ap_dung: row.querySelector(".ed-doc-case").value.trim() || "Hồ sơ chung",
      loai: row.querySelector(".ed-doc-loai").value,
      bat_buoc: row.querySelector(".ed-doc-req").checked,
      ban_chinh: Number(row.querySelector(".ed-doc-chinh").value || 0),
      ban_sao: Number(row.querySelector(".ed-doc-sao").value || 0),
      ten: row.querySelector(".ed-doc-ten").value.trim(),
    }))
    .filter((d) => d.ten);

  const steps = Array.from(edStepsListEl.querySelectorAll(".ed-repeat-item"))
    .map((row) => ({
      ten_buoc: row.querySelector(".ed-step-name").value.trim(),
      nhom_truong_hop: row.querySelector(".ed-step-group").value.trim() || "Chung",
      mo_ta: row.querySelector(".ed-step-desc").value.trim(),
    }))
    .filter((s) => s.ten_buoc || s.mo_ta);

  const conds = Array.from(edCondsListEl.querySelectorAll(".ed-repeat-item"))
    .map((row) => ({
      nhom_truong_hop: row.querySelector(".ed-cond-group").value.trim() || "Điều kiện chung",
      mo_ta: row.querySelector(".ed-cond-desc").value.trim(),
    }))
    .filter((c) => c.mo_ta);

  const laws = Array.from(edLawsListEl.querySelectorAll(".ed-repeat-item"))
    .map((row) => ({
      id: row.dataset.id || "",
      so_hieu: row.querySelector(".ed-law-code").value.trim(),
      ten: row.querySelector(".ed-law-name").value.trim(),
    }))
    .filter((l) => l.so_hieu);

  const payload = {
    ten_thu_tuc: edTenEl.value.trim(),
    linh_vuc: edLinhVucEl.value,
    thoi_han_giai_quyet: edThoiHanEl.value.trim(),
    le_phi: edLePhiEl.value.trim(),
    co_quan_thuc_hien: linesToList(edCoQuanEl.value).map((ten) => ({ ten })),
    hinh_thuc_nop: linesToList(edHinhThucEl.value),
    ket_qua_giai_quyet: linesToList(edKetQuaEl.value).map((ten) => ({ ten })),
    thanh_phan_ho_so: docs,
    trinh_tu_thuc_hien: steps,
    dieu_kien: conds,
    can_cu_phap_ly: laws,
    note: edNoteEl.value.trim(),
  };

  try {
    const r = await fetch(
      `api_proxy.php?action=admin_proc_save&id=${encodeURIComponent(editorState.selectedCode)}`,
      {
        method: "POST",
        headers: headers(),
        body: JSON.stringify(payload),
      }
    );
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Không thể lưu thủ tục.");

    const rec = data.sync_record || {};
    edSaveBannerEl.textContent = `✓ ${rec.summary || "Đã lưu và đồng bộ thành công!"}`;
    edSaveBannerEl.className = "admin-toast ok";
    edSaveBannerEl.hidden = false;
    edNoteEl.value = "";
    if (data.procedure) {
      editorState.currentProc = data.procedure;
      edTitlePreviewEl.textContent = data.procedure.ten_thu_tuc || "";
    }
    await Promise.all([fetchStatus(false), loadAdminProcedures()]);
  } catch (err) {
    edSaveBannerEl.textContent = "✕ " + err.message;
    edSaveBannerEl.className = "admin-toast err";
    edSaveBannerEl.hidden = false;
  } finally {
    edSaveTopBtn.disabled = false;
    edSaveBottomBtn.disabled = false;
  }
});

bootstrapAdmin();
