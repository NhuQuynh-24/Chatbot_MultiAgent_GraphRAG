<?php
require_once __DIR__ . '/config.php';
?>
<!DOCTYPE html>
<html lang="vi" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Quản trị Cập nhật DVCQG · <?= htmlspecialchars(APP_TITLE, ENT_QUOTES, 'UTF-8') ?></title>
  <link rel="icon" type="image/png" href="assets/emblem.png" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:ital,wght@0,400;0,500;0,600;0,700;0,800;1,400&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="assets/style.css?v=<?= @filemtime(__DIR__ . '/assets/style.css') ?: time() ?>" />
  <script src="https://accounts.google.com/gsi/client" async defer></script>
  <script>
    (function () {
      const saved = localStorage.getItem('tthc_theme');
      document.documentElement.setAttribute('data-theme', saved || 'light');
    })();
  </script>
</head>
<body class="admin-body">
  <!-- Header chuẩn Cổng Dịch vụ công Quốc gia -->
  <header class="admin-topbar">
    <div class="admin-topbar-inner">
      <div class="admin-brand">
        <img src="assets/emblem.png" alt="Biểu trưng" class="admin-emblem" />
        <div class="admin-brand-text">
          <strong>TRUNG TÂM QUẢN TRỊ CẬP NHẬT PHÁP LUẬT</strong>
          <span>Tự động đồng bộ dữ liệu từ Cổng Dịch vụ công Quốc gia (dichvucong.gov.vn)</span>
        </div>
      </div>

      <div class="admin-topbar-actions">
        <div id="admin-user-chip" class="admin-user-chip" hidden></div>
        <button type="button" id="admin-theme-btn" class="admin-top-btn" title="Chuyển chế độ Sáng/Tối">
          <span id="admin-theme-icon">🌙</span>
          <span id="admin-theme-label">Tối</span>
        </button>
        <a href="index.php" class="admin-top-btn admin-back-btn">← Về Chatbot</a>
      </div>
    </div>
  </header>

  <main class="admin-main">
    <!-- Màn hình kiểm tra quyền / đăng nhập Admin -->
    <section id="admin-auth-gate" class="admin-gate" hidden>
      <div class="card admin-gate-card">
        <img src="assets/emblem.png" alt="Biểu trưng" class="admin-gate-emblem" />
        <h2 id="gate-title">Đăng nhập Quản trị viên</h2>
        <p id="gate-desc" class="muted-p">
          Trang này dành riêng cho Quản trị viên cấu hình tự động cập nhật dữ liệu thủ tục từ Cổng DVCQG.
        </p>

        <div id="gate-google-wrap" class="real-gsi-wrap" hidden>
          <div id="admin-gsi-slot"></div>
        </div>

        <form id="admin-login-form" class="modal-form" style="text-align:left;margin-top:10px;">
          <label for="admin-login-email">Email quản trị</label>
          <input id="admin-login-email" type="email" placeholder="quynhnong342@gmail.com" autocomplete="email" required />
          <label for="admin-login-password">Mật khẩu</label>
          <input id="admin-login-password" type="password" placeholder="Nhập mật khẩu" autocomplete="current-password" required />
          <div id="admin-login-error" class="form-error" hidden></div>
          <button type="submit" class="btn-blue btn-full">Đăng nhập Quản trị</button>
        </form>

        <div id="gate-forbidden-actions" hidden style="margin-top:16px;display:flex;gap:10px;justify-content:center;flex-wrap:wrap;">
          <button type="button" id="admin-switch-account-btn" class="btn-outline">Đăng xuất &amp; đổi tài khoản</button>
          <a href="index.php" class="btn-blue" style="text-decoration:none;">← Quay lại Chatbot</a>
        </div>
      </div>
    </section>

    <!-- Giao diện Quản trị chính -->
    <section id="admin-dashboard" class="admin-dashboard" hidden>
      <!-- 4 thẻ thống kê tổng quan -->
      <div class="admin-kpi-grid">
        <div class="card admin-kpi-card">
          <div class="kpi-label">Cơ sở tri thức Neo4j</div>
          <div id="kpi-neo4j" class="kpi-value">--</div>
          <div id="kpi-neo4j-sub" class="kpi-sub">Đang tải thống kê...</div>
        </div>
        <div class="card admin-kpi-card">
          <div class="kpi-label">Chỉ mục Vector Index</div>
          <div id="kpi-vector" class="kpi-value">--</div>
          <div id="kpi-vector-sub" class="kpi-sub">Đang tải thống kê...</div>
        </div>
        <div class="card admin-kpi-card">
          <div class="kpi-label">Lịch đồng bộ tự động</div>
          <div id="kpi-schedule" class="kpi-value">--</div>
          <div id="kpi-schedule-sub" class="kpi-sub">Chưa bật tự động</div>
        </div>
        <div class="card admin-kpi-card">
          <div class="kpi-label">Lần cập nhật gần nhất</div>
          <div id="kpi-last-run" class="kpi-value">--</div>
          <div id="kpi-last-run-sub" class="kpi-sub">Chưa có lịch sử chạy</div>
        </div>
      </div>

      <!-- Thanh chuyển 2 phân hệ Quản trị -->
      <div class="admin-nav-tabs" role="tablist">
        <button type="button" class="admin-nav-tab active" data-admin-tab="sync" role="tab" aria-selected="true">
          ⟳ Tự động đồng bộ &amp; Lịch sử
        </button>
        <button type="button" class="admin-nav-tab" data-admin-tab="editor" role="tab" aria-selected="false">
          ✎ Chỉnh sửa thủ tục bằng tay (<span id="editor-proc-count">49</span>)
        </button>
      </div>

      <!-- TAB 1: TỰ ĐỘNG ĐỒNG BỘ & LỊCH SỬ -->
      <div id="admin-tab-sync" class="admin-tab-pane">
      <!-- Lưới 2 cột: Cấu hình tự động + Chạy đồng bộ & Lệnh CLI -->
      <div class="admin-control-grid">
        <!-- Cột trái: Cấu hình tự động -->
        <div class="card">
          <h2 class="card-heading">Cấu hình Tự động Cập nhật Luật mới</h2>
          <form id="sync-settings-form" class="admin-form">
            <label class="switch-row" for="cfg-enabled">
              <div>
                <strong>Bật tự động kéo dữ liệu định kỳ</strong>
                <span>Hệ thống tự đối chiếu 49 thủ tục trên Cổng DVCQG theo lịch và chỉ nạp lại khi có thay đổi.</span>
              </div>
              <input id="cfg-enabled" type="checkbox" class="toggle-input" />
              <span class="toggle-track" aria-hidden="true"></span>
            </label>

            <div class="admin-field-grid">
              <div class="admin-field">
                <label for="cfg-interval-value">Chu kỳ kiểm tra (nhập tay tùy ý)</label>
                <div class="interval-custom-row">
                  <input id="cfg-interval-value" type="number" min="1" max="30" value="7" class="ed-input" required />
                  <select id="cfg-interval-unit" class="admin-select">
                    <option value="minute">Phút</option>
                    <option value="hour">Giờ</option>
                    <option value="day" selected>Ngày</option>
                  </select>
                </div>
                <div class="preset-chips" aria-label="Chọn nhanh chu kỳ">
                  <button type="button" class="preset-chip" data-val="15" data-unit="minute">15 phút (Test)</button>
                  <button type="button" class="preset-chip" data-val="6" data-unit="hour">6 giờ</button>
                  <button type="button" class="preset-chip" data-val="1" data-unit="day">Hàng ngày</button>
                  <button type="button" class="preset-chip" data-val="7" data-unit="day">7 ngày</button>
                </div>
              </div>
              <div class="admin-field">
                <label for="cfg-time">Khung giờ chạy (Giờ VN, UTC+7)</label>
                <input id="cfg-time" type="time" value="02:00" class="ed-input" required />
                <span class="field-hint">Nhập hoặc chọn chính xác giờ &amp; phút (VD: 02:00 hoặc 13:20 để thử).</span>
              </div>
            </div>

            <div class="admin-checks">
              <label class="check-line">
                <input id="cfg-vector" type="checkbox" checked />
                <span>Tự động cập nhật <strong>Vector Index tăng dần</strong> (chỉ embed lại các đoạn thay đổi để tiết kiệm quota Gemini)</span>
              </label>
              <label class="check-line">
                <input id="cfg-neo4j" type="checkbox" checked />
                <span>Tự động đồng bộ lại <strong>Đồ thị tri thức Neo4j</strong> ngay khi phát hiện thủ tục thay đổi</span>
              </label>
            </div>

            <!-- Cấu hình Trạm trung chuyển IP Việt Nam (Hosting Tenten) -->
            <div class="relay-config-box">
              <div class="relay-config-head">
                <strong>Trạm trung chuyển IP Việt Nam (Hosting Tenten)</strong>
                <span id="relay-token-badge" class="mini-tag" hidden>Đã lưu Token ✓</span>
              </div>
              <p class="field-hint" style="margin-bottom:8px;">
                AWS Singapore bị Cổng DVCQG chặn Geo-blocking. Dán URL <code>api.php</code> bạn upload lên Hosting Tenten (<code>quinmon.id.vn</code>) để tự động đồng bộ 24/7 qua IP Việt Nam.
              </p>
              <div class="admin-field" style="margin-bottom:8px;">
                <label for="cfg-relay-url">URL API Service Tenten</label>
                <input id="cfg-relay-url" type="url" class="ed-input" placeholder="https://quinmon.id.vn/dvcqg_sync/api.php" autocomplete="off" />
              </div>
              <div class="admin-field-grid">
                <div class="admin-field">
                  <label for="cfg-relay-token">Mã bí mật (X-Sync-Token)</label>
                  <input id="cfg-relay-token" type="password" class="ed-input" placeholder="Nhập SYNC_API_TOKEN từ config.php..." autocomplete="new-password" />
                </div>
                <div class="admin-field">
                  <label for="cfg-relay-mode">Chế độ đồng bộ qua Tenten</label>
                  <select id="cfg-relay-mode" class="admin-select">
                    <option value="relay" selected>Relay trực tiếp (Khuyên dùng — không cần Cron Tenten)</option>
                    <option value="export">Lấy gói Export từ Tenten (khi đã bật Cron Tenten)</option>
                  </select>
                </div>
              </div>
              <div class="relay-test-row">
                <button type="button" id="btn-test-relay" class="btn-ghost">Kiểm tra kết nối Tenten → DVCQG</button>
                <span id="relay-test-result" class="admin-toast" hidden></span>
              </div>
            </div>

            <div class="admin-form-footer">
              <button type="submit" id="save-settings-btn" class="btn-blue">Lưu cấu hình tự động</button>
              <span id="settings-toast" class="admin-toast" hidden></span>
            </div>
            <p id="settings-meta" class="admin-meta-note"></p>
          </form>
        </div>

        <!-- Cột phải: Chạy đồng bộ thủ công + Collector Agent VN + Lệnh CLI -->
        <div class="card">
          <h2 class="card-heading">Đồng bộ Thủ công &amp; Collector Việt Nam</h2>

          <!-- Trạng thái Collector Agent Việt Nam -->
          <div id="collector-status-box" class="collector-box">
            <div class="collector-head">
              <div class="collector-title-wrap">
                <span id="collector-dot" class="status-dot off" aria-hidden="true"></span>
                <strong id="collector-status-text">Collector Việt Nam: Chưa bật (Offline)</strong>
              </div>
              <button type="button" id="btn-copy-collector-token" class="btn-ghost" style="padding:4px 10px;font-size:12px;">
                Sao chép Mã kết nối
              </button>
            </div>
            <p id="collector-sub-msg" class="field-hint" style="margin-top:5px;">
              Mở file <code>deploy\start_vn_collector.bat</code> trên máy Windows ở Việt Nam (dán Mã kết nối lần đầu) để cả <strong>Lịch tự động</strong> và nút <strong>Kéo dữ liệu ngay</strong> chạy xanh 100% không bị Geo-blocking.
            </p>
          </div>

          <div id="sync-progress-box" class="sync-progress-box">
            <div class="sync-progress-head">
              <strong id="sync-stage-label">Sẵn sàng</strong>
              <span id="sync-counter">0/0</span>
            </div>
            <div class="sync-bar-track">
              <div id="sync-bar-fill" class="sync-bar-fill" style="width:0%"></div>
            </div>
            <p id="sync-progress-msg" class="sync-progress-msg">
              Nhấn nút bên dưới để kiểm tra và kéo dữ liệu mới nhất trực tiếp từ Cổng Dịch vụ công Quốc gia.
            </p>
          </div>

          <label class="check-line" style="margin: 12px 0;">
            <input id="opt-force-rebuild" type="checkbox" />
            <span>Ép nạp lại toàn bộ Vector Index &amp; Neo4j kể cả khi không phát hiện thay đổi</span>
          </label>

          <div class="admin-run-actions">
            <button type="button" id="btn-run-sync" class="btn-blue">Kéo &amp; Cập nhật luật mới ngay</button>
            <button type="button" id="btn-run-dry" class="btn-outline">Kiểm tra thay đổi (Dry-run)</button>
          </div>

          <div class="cli-box">
            <div class="cli-box-head">
              <span>Lệnh tự động chạy bằng dòng lệnh (CLI)</span>
            </div>
            <div class="cli-row">
              <code>bash ~/app/deploy/sync_data.sh</code>
              <button type="button" class="btn-ghost cli-copy-btn" data-copy="bash ~/app/deploy/sync_data.sh">Sao chép</button>
            </div>
            <div class="cli-row">
              <code>python -m src.ingestion.sync_dvcqg</code>
              <button type="button" class="btn-ghost cli-copy-btn" data-copy="python -m src.ingestion.sync_dvcqg">Sao chép</button>
            </div>
          </div>
        </div>
      </div>

      <!-- Bảng Lịch sử Cập nhật -->
      <div class="card">
        <div class="admin-history-head">
          <h2 class="card-heading" style="margin-bottom:0;">Lịch sử Cập nhật Pháp luật từ Cổng DVCQG</h2>
          <button type="button" id="btn-refresh-history" class="btn-ghost">↻ Làm mới</button>
        </div>

        <div class="admin-table-wrap">
          <table class="admin-table">
            <thead>
              <tr>
                <th>Thời gian (VN)</th>
                <th>Nguồn &amp; Người chạy</th>
                <th>Trạng thái</th>
                <th>Kiểm tra / Thay đổi</th>
                <th>Thời lượng</th>
                <th>Tóm tắt &amp; Chi tiết</th>
              </tr>
            </thead>
            <tbody id="sync-history-tbody">
              <tr><td colspan="6" class="table-empty">Đang tải lịch sử cập nhật...</td></tr>
            </tbody>
          </table>
        </div>
      </div>
      </div><!-- /#admin-tab-sync -->

      <!-- TAB 2: CHỈNH SỬA THỦ TỤC BẰNG TAY -->
      <div id="admin-tab-editor" class="admin-tab-pane" hidden>
        <div class="editor-layout">
          <!-- Cột trái: Danh sách 49 thủ tục -->
          <div class="card editor-sidebar">
            <h2 class="card-heading" style="margin-bottom:10px;">Chọn thủ tục cần chỉnh sửa</h2>
            <input
              id="ed-search"
              type="search"
              class="docs-search"
              style="width:100%;margin-bottom:10px;"
              placeholder="Tìm theo mã (VD: 1.001193) hoặc tên thủ tục..."
            />
            <div class="filter-tabs" style="margin-bottom:10px;">
              <button type="button" class="filter-tab ed-domain-tab active" data-domain="">Tất cả</button>
              <button type="button" class="filter-tab ed-domain-tab" data-domain="Hộ tịch">Hộ tịch</button>
              <button type="button" class="filter-tab ed-domain-tab" data-domain="Cư trú">Cư trú</button>
              <button type="button" class="filter-tab ed-domain-tab" data-domain="Liên thông">Liên thông</button>
            </div>
            <div id="ed-proc-list" class="ed-proc-list">Đang tải danh sách thủ tục...</div>
          </div>

          <!-- Cột phải: Form chỉnh sửa chi tiết -->
          <div class="card editor-main">
            <div id="ed-empty-state" class="ed-empty-state">
              <h3>Chọn 1 thủ tục ở danh sách bên trái</h3>
              <p class="muted-p">
                Bạn có thể chỉnh sửa trực tiếp <strong>Lệ phí, Thời hạn, Cơ quan, Thành phần hồ sơ, Trình tự thực hiện, Điều kiện, Căn cứ pháp lý</strong>.
                Khi bấm <strong>Lưu &amp; Đồng bộ ngay</strong>, hệ thống sẽ tự cập nhật <code>procedures.json</code>, re-embed tăng dần chỉ các đoạn thay đổi, nạp lại Đồ thị Neo4j và ghi vào <strong>Lịch sử Cập nhật</strong>.
              </p>
            </div>

            <form id="ed-form" class="ed-form" hidden>
              <div class="ed-form-header">
                <div>
                  <span id="ed-code-badge" class="proc-code">Mã --</span>
                  <h2 id="ed-title-preview" style="font-size:17px;margin-top:3px;">--</h2>
                </div>
                <div class="ed-header-btns">
                  <button type="button" id="ed-reload-btn" class="btn-ghost">↻ Tải lại</button>
                  <button type="submit" id="ed-save-top-btn" class="btn-blue">Lưu &amp; Đồng bộ ngay</button>
                </div>
              </div>

              <div id="ed-save-banner" class="admin-toast" hidden style="margin-bottom:4px;"></div>

              <!-- 1. Thông tin chung -->
              <fieldset class="ed-section">
                <legend>1. Thông tin chung</legend>
                <div class="admin-field">
                  <label for="ed-ten">Tên thủ tục</label>
                  <input id="ed-ten" type="text" class="ed-input" required />
                </div>
                <div class="admin-field-grid">
                  <div class="admin-field">
                    <label for="ed-linh-vuc">Lĩnh vực</label>
                    <select id="ed-linh-vuc" class="admin-select">
                      <option value="Hộ tịch">Hộ tịch</option>
                      <option value="Cư trú">Cư trú</option>
                      <option value="Liên thông Hộ tịch - Cư trú">Liên thông Hộ tịch - Cư trú</option>
                    </select>
                  </div>
                  <div class="admin-field">
                    <label for="ed-thoi-han">Thời hạn giải quyết</label>
                    <input id="ed-thoi-han" type="text" class="ed-input" />
                  </div>
                </div>
                <div class="admin-field">
                  <label for="ed-le-phi">Lệ phí</label>
                  <textarea id="ed-le-phi" rows="2" class="ed-textarea"></textarea>
                </div>
                <div class="admin-field-grid">
                  <div class="admin-field">
                    <label for="ed-co-quan">Cơ quan thực hiện (mỗi dòng 1 cơ quan)</label>
                    <textarea id="ed-co-quan" rows="2" class="ed-textarea"></textarea>
                  </div>
                  <div class="admin-field">
                    <label for="ed-hinh-thuc">Hình thức nộp (mỗi dòng 1 hình thức)</label>
                    <textarea id="ed-hinh-thuc" rows="2" class="ed-textarea"></textarea>
                  </div>
                </div>
                <div class="admin-field">
                  <label for="ed-ket-qua">Kết quả giải quyết (mỗi dòng 1 kết quả)</label>
                  <textarea id="ed-ket-qua" rows="2" class="ed-textarea"></textarea>
                </div>
              </fieldset>

              <!-- 2. Thành phần hồ sơ -->
              <fieldset class="ed-section">
                <div class="ed-sec-head">
                  <legend style="margin-bottom:0;">2. Thành phần hồ sơ (<span id="ed-docs-count">0</span>)</legend>
                  <button type="button" id="ed-add-doc-btn" class="btn-ghost">+ Thêm giấy tờ</button>
                </div>
                <div id="ed-docs-list" class="ed-repeat-list"></div>
              </fieldset>

              <!-- 3. Trình tự thực hiện -->
              <fieldset class="ed-section">
                <div class="ed-sec-head">
                  <legend style="margin-bottom:0;">3. Trình tự thực hiện (<span id="ed-steps-count">0</span>)</legend>
                  <button type="button" id="ed-add-step-btn" class="btn-ghost">+ Thêm bước</button>
                </div>
                <div id="ed-steps-list" class="ed-repeat-list"></div>
              </fieldset>

              <!-- 4. Điều kiện thực hiện -->
              <fieldset class="ed-section">
                <div class="ed-sec-head">
                  <legend style="margin-bottom:0;">4. Điều kiện thực hiện (<span id="ed-conds-count">0</span>)</legend>
                  <button type="button" id="ed-add-cond-btn" class="btn-ghost">+ Thêm điều kiện</button>
                </div>
                <div id="ed-conds-list" class="ed-repeat-list"></div>
              </fieldset>

              <!-- 5. Căn cứ pháp lý -->
              <fieldset class="ed-section">
                <div class="ed-sec-head">
                  <legend style="margin-bottom:0;">5. Căn cứ pháp lý (<span id="ed-laws-count">0</span>)</legend>
                  <button type="button" id="ed-add-law-btn" class="btn-ghost">+ Thêm văn bản</button>
                </div>
                <div id="ed-laws-list" class="ed-repeat-list"></div>
              </fieldset>

              <!-- Ghi chú & Lưu -->
              <div class="ed-save-bar">
                <div class="admin-field" style="flex:1;">
                  <label for="ed-note">Ghi chú lý do chỉnh sửa (lưu vào Lịch sử cập nhật)</label>
                  <input id="ed-note" type="text" class="ed-input" placeholder="VD: Cập nhật lệ phí mới theo Nghị quyết HĐND tỉnh..." />
                </div>
                <button type="submit" id="ed-save-bottom-btn" class="btn-blue">Lưu &amp; Đồng bộ ngay (Neo4j + Vector)</button>
              </div>
            </form>
          </div>
        </div>
      </div><!-- /#admin-tab-editor -->
    </section>
  </main>

  <footer class="bottom-strip">
    <span class="gold-star" aria-hidden="true">★</span>
    TRUNG TÂM QUẢN TRỊ DỮ LIỆU PHÁP LUẬT · MULTI-AGENT + GRAPHRAG · DỮ LIỆU CỔNG DỊCH VỤ CÔNG QUỐC GIA
  </footer>

  <!-- Modal xem chi tiết phiên đồng bộ -->
  <div id="sync-detail-modal" class="modal-backdrop" hidden>
    <div class="modal-card admin-detail-modal" role="dialog" aria-modal="true" aria-labelledby="detail-modal-title">
      <div class="modal-head">
        <h3 id="detail-modal-title">Chi tiết phiên đồng bộ</h3>
        <button type="button" id="close-detail-modal" class="modal-close" aria-label="Đóng">✕</button>
      </div>
      <div id="detail-modal-body" class="detail-modal-body"></div>
    </div>
  </div>

  <script>
    window.APP_CONFIG = {
      googleClientId: <?= json_encode(GOOGLE_CLIENT_ID) ?>
    };
  </script>
  <script src="assets/admin.js?v=<?= @filemtime(__DIR__ . '/assets/admin.js') ?: time() ?>"></script>
</body>
</html>
