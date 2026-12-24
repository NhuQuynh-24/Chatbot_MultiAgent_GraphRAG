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
const cfgInterval = document.getElementById("cfg-interval");
const cfgHour = document.getElementById("cfg-hour");
const cfgVector = document.getElementById("cfg-vector");
const cfgNeo4j = document.getElementById("cfg-neo4j");
const saveSettingsBtn = document.getElementById("save-settings-btn");
const settingsToast = document.getElementById("settings-toast");
const settingsMeta = document.getElementById("settings-meta");

const syncProgressBox = document.getElementById("sync-progress-box");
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

function fmtInterval(hours) {
  const map = {
    6: "Mỗi 6 giờ",
    12: "Mỗi 12 giờ",
    24: "Hàng ngày",
    72: "Mỗi 3 ngày",
    168: "Hàng tuần",
  };
  return map[Number(hours)] || `Mỗi ${hours} giờ`;
}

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
    kpiScheduleSub.textContent = `${fmtInterval(settings.interval_hours)} · Kế tiếp: ${fmtVN(settings.next_run_at)}`;
  } else {
    kpiSchedule.textContent = "Đang tắt";
    kpiSchedule.className = "kpi-value kpi-off";
    kpiScheduleSub.textContent = "Chỉ chạy khi bấm thủ công hoặc CLI";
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
  cfgInterval.value = String(settings.interval_hours || 168);
  cfgHour.value = String(settings.run_hour ?? 2);
  cfgVector.checked = Boolean(settings.auto_rebuild_vector);
  cfgNeo4j.checked = Boolean(settings.auto_reload_neo4j);

  const nextTxt = settings.enabled && settings.next_run_at
    ? `Lần chạy tự động tiếp theo: ${fmtVN(settings.next_run_at)} (giờ VN).`
    : "Tự động cập nhật đang tắt.";
  const updTxt = settings.updated_at
    ? ` Cập nhật cấu hình lúc ${fmtVN(settings.updated_at)} bởi ${settings.updated_by || "system"}.`
    : "";
  settingsMeta.textContent = nextTxt + updTxt;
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
    const payload = {
      enabled: cfgEnabled.checked,
      interval_hours: Number(cfgInterval.value),
      run_hour: Number(cfgHour.value),
      auto_rebuild_vector: cfgVector.checked,
      auto_reload_neo4j: cfgNeo4j.checked,
    };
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
  } catch {
    adminState.token = "";
    localStorage.removeItem("tthc_auth_token");
    showLoginGate();
  }
}

bootstrapAdmin();
