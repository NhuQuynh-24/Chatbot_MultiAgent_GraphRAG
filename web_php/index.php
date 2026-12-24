<?php
require_once __DIR__ . '/config.php';

$suggestedQuestions = [
    'Thủ tục đăng ký khai sinh nộp ở đâu, cần giấy tờ gì và lệ phí bao nhiêu?',
    'Tôi chuẩn bị đi đăng ký kết hôn trong nước, hiện mới có CCCD và giấy khai sinh thì còn thiếu giấy gì?',
    'Tôi thuê nhà trọ để ở thì muốn đăng ký thường trú cần điều kiện gì và có cần xin xác nhận của UBND xã không?',
    'Hướng dẫn từng bước làm thủ tục liên thông đăng ký khai sinh và đăng ký thường trú cho trẻ dưới 6 tuổi?',
    'Tôi muốn đăng ký thường trú, hiện có tờ khai CT01 và CCCD rồi thì đã đủ chưa?',
    'Xin giấy xác nhận thông tin về cư trú (mẫu CT07) làm ở đâu và mất mấy ngày?',
];

$featuredProcedures = [
    ['code' => '1.001193', 'name' => 'Thủ tục đăng ký khai sinh'],
    ['code' => '1.000894', 'name' => 'Thủ tục đăng ký kết hôn'],
    ['code' => '1.004873', 'name' => 'Thủ tục cấp Giấy xác nhận tình trạng hôn nhân'],
    ['code' => '1.000656', 'name' => 'Thủ tục đăng ký khai tử'],
    ['code' => '1.004884', 'name' => 'Thủ tục đăng ký lại khai sinh'],
    ['code' => '1.004859', 'name' => 'Thay đổi, cải chính, bổ sung thông tin hộ tịch'],
    ['code' => '2.000635', 'name' => 'Cấp bản sao Trích lục hộ tịch, bản sao Giấy khai sinh'],
    ['code' => '1.116788', 'name' => 'Đăng ký thường trú (gồm Tách hộ, Xóa ĐKTT, Điều chỉnh cư trú)'],
    ['code' => '1.116789', 'name' => 'Đăng ký tạm trú (gồm Gia hạn, Xóa tạm trú)'],
    ['code' => '1.010041', 'name' => 'Xác nhận thông tin về cư trú (mẫu CT07)'],
    ['code' => '3.000722', 'name' => 'Liên thông: Khai sinh – Thường trú – BHYT – Căn cước dưới 6 tuổi'],
    ['code' => '2.002913', 'name' => 'Liên thông: Khai tử – Xóa thường trú – Mai táng phí'],
];

$faqs = [
    [
        'q' => 'Đăng ký khai sinh và đăng ký kết hôn trong nước có mất lệ phí không?',
        'a' => 'Đăng ký khai sinh đúng hạn (1.001193) và đăng ký kết hôn trong nước (1.000894) tại UBND cấp xã đều được **miễn lệ phí**.',
    ],
    [
        'q' => 'Năm 2026 cơ quan nào giải quyết các thủ tục hộ tịch có yếu tố nước ngoài?',
        'a' => 'Theo Nghị định 120/2025/NĐ-CP và Thông tư 08/2025/TT-BTP (chính quyền địa phương 02 cấp), thẩm quyền giải quyết thủ tục hộ tịch hiện tập trung tại **Ủy ban nhân dân cấp xã**.',
    ],
    [
        'q' => 'Muốn tách hộ hoặc xóa đăng ký thường trú thì dùng mã thủ tục nào?',
        'a' => 'Theo Thông tư 116/2026/TT-BCA, các nghiệp vụ **Đăng ký thường trú, Tách hộ, Xóa đăng ký thường trú, Điều chỉnh thông tin cư trú** đã được tích hợp vào 01 mã thủ tục duy nhất **`1.116788`** do Công an cấp xã thực hiện.',
    ],
    [
        'q' => 'Tại sao hệ thống từ chối các câu hỏi về sổ đỏ, bằng lái xe hay thuế?',
        'a' => 'Để đảm bảo độ chính xác tuyệt đối và tránh AI tự bịa luật (ảo giác), hệ thống được thiết kế chuyên sâu cho **49 thủ tục thuộc 2 lĩnh vực Hộ tịch & Cư trú** có căn cứ pháp lý xác thực từ Cổng DVCQG.',
    ],
];
?>
<!DOCTYPE html>
<html lang="vi" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title><?= htmlspecialchars(APP_TITLE, ENT_QUOTES, 'UTF-8') ?></title>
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
<body>
  <!-- Backdrop cho menu trượt trên điện thoại -->
  <div id="sidebar-backdrop" class="sidebar-backdrop" hidden></div>

  <div class="app-shell">
    <!-- Left Navigation Sidebar (Phong cách chuẩn Cổng Dịch vụ công Quốc gia) -->
    <aside id="nav-sidebar" class="nav-sidebar">
      <button type="button" id="mobile-close-menu-btn" class="mobile-close-btn" aria-label="Đóng menu">← Thu gọn</button>
      <div class="nav-brand">
        <div class="emblem">
          <img src="assets/emblem.png" alt="Biểu trưng Hệ thống Hỏi đáp Thủ tục Hành chính công" />
        </div>
        <div class="nav-brand-title">
          HỆ THỐNG HỎI ĐÁP THÔNG MINH<br />
          VỀ THỦ TỤC HÀNH CHÍNH CÔNG<br />
          <span>HỘ TỊCH &amp; CƯ TRÚ</span>
        </div>
      </div>

      <nav class="nav-menu" aria-label="Menu chính">
        <button type="button" class="nav-item active" data-view="home">
          <span class="nav-icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <path d="M3 10.5L12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/><path d="M9 21v-6h6v6"/>
            </svg>
          </span>
          <span>Trang chủ</span>
        </button>
        <button type="button" class="nav-item" data-view="chat">
          <span class="nav-icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M8 10h.01"/><path d="M12 10h.01"/><path d="M16 10h.01"/>
            </svg>
          </span>
          <span>Hỏi đáp</span>
        </button>
        <button type="button" class="nav-item" data-view="docs">
          <span class="nav-icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <path d="M2 4h7a4 4 0 0 1 4 4v12a3 3 0 0 0-3-3H2z"/><path d="M22 4h-7a4 4 0 0 0-4 4v12a3 3 0 0 1 3-3h8z"/>
            </svg>
          </span>
          <span>Kho thủ tục</span>
        </button>
        <button type="button" class="nav-item" data-view="history">
          <span class="nav-icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/>
            </svg>
          </span>
          <span>Lịch sử trò chuyện</span>
          <span id="history-badge" class="nav-badge" hidden>0</span>
        </button>
        <button type="button" class="nav-item" data-view="faq">
          <span class="nav-icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9"/><path d="M9.5 9.2a2.6 2.6 0 0 1 5 1c0 1.8-2.5 2.2-2.5 3.6"/><line x1="12" y1="17" x2="12.01" y2="17"/>
            </svg>
          </span>
          <span>Câu hỏi thường gặp</span>
        </button>
        <button type="button" class="nav-item" data-view="guide">
          <span class="nav-icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>
            </svg>
          </span>
          <span>Hướng dẫn &amp; Giới thiệu</span>
        </button>
        <a id="nav-admin-link" href="admin.php" class="nav-item nav-admin-link" hidden>
          <span class="nav-icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
            </svg>
          </span>
          <span>Quản trị cập nhật</span>
        </a>
      </nav>

      <!-- Khu vực Tài khoản Google & Chế độ Sáng/Tối ở đáy Sidebar -->
      <div class="nav-footer">
        <div id="auth-box" class="auth-card">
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
        </div>

        <button type="button" id="theme-toggle-btn" class="theme-switch-btn">
          <span id="theme-icon">🌙</span>
          <span id="theme-label">Giao diện tối</span>
        </button>
      </div>
    </aside>

    <!-- Main Workspace -->
    <div class="workspace">
      <!-- Thanh điều hướng gọn trên điện thoại (chỉ hiện <= 900px) -->
      <header class="mobile-header">
        <button type="button" id="mobile-menu-btn" class="mobile-icon-btn" aria-label="Mở menu">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
            <line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/>
          </svg>
        </button>
        <div class="mobile-brand">
          <strong>Hỏi đáp Hộ tịch &amp; Cư trú</strong>
          <span>Multi-Agent + GraphRAG</span>
        </div>
        <button type="button" id="mobile-home-btn" class="mobile-icon-btn" aria-label="Trang chủ" title="Về trang chủ">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 10.5L12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/>
          </svg>
        </button>
      </header>

      <!-- VIEW 1: TRANG CHỦ (Giống ảnh mẫu 1) -->
      <section id="view-home" class="view active">
        <div class="home-wrap">
          <div class="hero-card">
            <div class="hero-left">
              <div class="hero-kicker">
                <span class="kicker-star" aria-hidden="true">★</span>
                TRỢ LÝ DỊCH VỤ CÔNG TRỰC TUYẾN · HỘ TỊCH &amp; CƯ TRÚ 2026
              </div>
              <h1>Xin chào! Bạn cần hỗ trợ thông tin gì về Hộ tịch &amp; Cư trú?</h1>
              <p class="hero-desc">Tra cứu nhanh điều kiện, kiểm tra hồ sơ thiếu – đủ và hướng dẫn quy trình thực hiện có căn cứ pháp lý xác thực.</p>
              <form id="home-search-form" class="hero-search">
                <input
                  id="home-search-input"
                  type="text"
                  placeholder="Nhập hoặc bấm Micro để nói câu hỏi... (VD: Đăng ký khai sinh cần giấy tờ gì?)"
                  autocomplete="off"
                />
                <button
                  type="button"
                  id="home-mic-btn"
                  class="btn-mic"
                  title="Bấm để nói câu hỏi bằng giọng nói tiếng Việt"
                  aria-label="Nói câu hỏi bằng giọng nói"
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/>
                    <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
                    <line x1="12" y1="19" x2="12" y2="22"/>
                  </svg>
                </button>
                <button type="submit" class="btn-blue">Tra cứu ngay</button>
              </form>
              <div id="home-voice-status" class="voice-status" hidden></div>
              <div class="hero-stats" aria-label="Thông số hệ thống">
                <span class="hero-stat-pill"><strong>49</strong> thủ tục chuẩn DVCQG</span>
                <span class="hero-stat-pill"><strong>Multi-Agent</strong> + GraphRAG</span>
                <span class="hero-stat-pill"><strong>Giọng nói</strong> Micro &amp; Loa đọc</span>
              </div>
            </div>
            <div class="hero-mascot" aria-hidden="true">
              <img src="assets/bot-avatar.png" alt="Trợ lý AI Hộ tịch &amp; Cư trú" />
            </div>
          </div>

          <div class="home-grid">
            <!-- Cột trái: Câu hỏi gợi ý -->
            <div class="card">
              <h2 class="card-heading">Câu hỏi gợi ý</h2>
              <ul class="suggest-list">
                <?php foreach ($suggestedQuestions as $q): ?>
                  <li>
                    <button
                      type="button"
                      class="suggest-btn"
                      data-q="<?= htmlspecialchars($q, ENT_QUOTES, 'UTF-8') ?>"
                    >
                      <span><?= htmlspecialchars($q, ENT_QUOTES, 'UTF-8') ?></span>
                      <span class="chevron">›</span>
                    </button>
                  </li>
                <?php endforeach; ?>
              </ul>
            </div>

            <!-- Cột phải: Thủ tục nổi bật -->
            <div class="card">
              <h2 class="card-heading">Thủ tục nổi bật</h2>
              <ul class="featured-list">
                <?php foreach ($featuredProcedures as $fp): ?>
                  <li>
                    <button
                      type="button"
                      class="featured-btn"
                      data-q="<?= htmlspecialchars('Cho tôi biết tóm tắt điều kiện, hồ sơ, thời hạn và lệ phí của ' . $fp['name'] . ' (mã ' . $fp['code'] . ').', ENT_QUOTES, 'UTF-8') ?>"
                    >
                      <span class="doc-ico" aria-hidden="true">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/>
                        </svg>
                      </span>
                      <span><?= htmlspecialchars($fp['name'], ENT_QUOTES, 'UTF-8') ?></span>
                    </button>
                  </li>
                <?php endforeach; ?>
              </ul>
              <div class="card-more">
                <button type="button" id="goto-all-docs-btn" class="link-btn">Xem tất cả 49 thủ tục →</button>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- VIEW 2: HỎI ĐÁP (Giống ảnh mẫu 2 & 3) -->
      <section id="view-chat" class="view">
        <div class="chat-topbar">
          <div class="chat-topbar-left">
            <strong id="chat-conv-title">Cuộc trò chuyện mới</strong>
            <span id="chat-save-badge" class="save-pill">Khách (chưa lưu)</span>
          </div>
          <div class="chat-topbar-right">
            <button
              type="button"
              id="auto-speak-btn"
              class="btn-ghost voice-toggle-btn"
              title="Bật/Tắt tự động đọc câu trả lời bằng giọng nói tiếng Việt"
              aria-pressed="false"
            >
              <span class="voice-toggle-ico" aria-hidden="true">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/>
                  <path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>
                  <path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>
                </svg>
              </span>
              <span id="auto-speak-label">Tự đọc: Tắt</span>
            </button>
            <select id="mode-select" class="compact-select" title="Chọn kiến trúc AI để so sánh">
              <option value="multi_agent" selected>Multi-Agent + GraphRAG</option>
              <option value="graphrag">GraphRAG (Hybrid + Neo4j)</option>
              <option value="single_agent">Single-Agent (Baseline)</option>
              <option value="baseline_rag">RAG truyền thống</option>
            </select>
            <button type="button" id="new-chat-btn" class="btn-ghost">+ Mới</button>
          </div>
        </div>

        <div id="messages-container" class="chat-messages">
          <div id="chat-empty-state" class="chat-empty">
            <div class="chat-empty-icon" aria-hidden="true">
              <svg width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M8 10h.01"/><path d="M12 10h.01"/><path d="M16 10h.01"/>
              </svg>
            </div>
            <h3>Bắt đầu hỏi đáp về Thủ tục Hộ tịch &amp; Cư trú</h3>
            <p>Gõ câu hỏi hoặc bấm <strong>nút Micro</strong> để nói trực tiếp bằng tiếng Việt tự nhiên. Hệ thống sẽ trả lời ngắn gọn, dễ hiểu kèm thẻ <strong>Nguồn trích dẫn</strong> và nút <strong>Loa nghe đọc</strong>.</p>
          </div>
        </div>

        <div class="chat-composer-wrap">
          <div id="chat-voice-status" class="voice-status chat-voice-bar" hidden></div>
          <form id="chat-form" class="chat-composer">
            <input
              id="chat-input"
              type="text"
              placeholder="Nhập hoặc bấm Micro để nói câu hỏi tiếp theo..."
              autocomplete="off"
              required
            />
            <button
              type="button"
              id="chat-mic-btn"
              class="btn-mic"
              title="Bấm để nói câu hỏi bằng giọng nói tiếng Việt"
              aria-label="Nói câu hỏi bằng giọng nói"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/>
                <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
                <line x1="12" y1="19" x2="12" y2="22"/>
              </svg>
            </button>
            <button id="send-btn" type="submit" class="btn-blue">Gửi</button>
            <button id="back-home-btn" type="button" class="btn-outline">Quay lại</button>
          </form>
        </div>
      </section>

      <!-- VIEW 3: KHO 49 THỦ TỤC -->
      <section id="view-docs" class="view">
        <div class="page-wrap">
          <div class="page-header">
            <div>
              <h2>Kho dữ liệu Thủ tục Hành chính công</h2>
              <p>Toàn bộ 49 thủ tục Hộ tịch &amp; Cư trú đang hiệu lực, thu thập trực tiếp từ Cổng Dịch vụ công Quốc gia (2026).</p>
            </div>
            <div class="docs-controls">
              <div class="filter-tabs">
                <button type="button" class="filter-tab active" data-domain="">Tất cả</button>
                <button type="button" class="filter-tab" data-domain="Hộ tịch">Hộ tịch</button>
                <button type="button" class="filter-tab" data-domain="Cư trú">Cư trú</button>
                <button type="button" class="filter-tab" data-domain="Liên thông">Liên thông</button>
              </div>
              <input id="proc-search" type="search" class="docs-search" placeholder="Tìm theo tên hoặc mã thủ tục..." />
            </div>
          </div>
          <div id="proc-grid" class="proc-grid">Đang tải danh sách thủ tục...</div>
        </div>
      </section>

      <!-- VIEW 4: LỊCH SỬ TRÒ CHUYỆN CŨ -->
      <section id="view-history" class="view">
        <div class="page-wrap">
          <div class="page-header">
            <div>
              <h2>Lịch sử cuộc trò chuyện đã lưu</h2>
              <p>Mở lại bất kỳ cuộc trò chuyện cũ nào để xem lại câu trả lời, nguồn pháp lý hoặc tiếp tục hỏi đáp.</p>
            </div>
            <button type="button" id="history-new-chat-btn" class="btn-blue">+ Cuộc trò chuyện mới</button>
          </div>
          <div id="history-content" class="history-list"></div>
        </div>
      </section>

      <!-- VIEW 5: CÂU HỎI THƯỜNG GẶP -->
      <section id="view-faq" class="view">
        <div class="page-wrap">
          <div class="page-header">
            <div>
              <h2>Câu hỏi thường gặp</h2>
              <p>Tổng hợp nhanh những câu hỏi phổ biến nhất về lĩnh vực Hộ tịch &amp; Cư trú năm 2026.</p>
            </div>
          </div>
          <div class="faq-list">
            <?php foreach ($faqs as $faq): ?>
              <div class="card faq-card">
                <h3><?= htmlspecialchars($faq['q'], ENT_QUOTES, 'UTF-8') ?></h3>
                <p><?= str_replace(['**', '`'], ['', ''], htmlspecialchars($faq['a'], ENT_QUOTES, 'UTF-8')) ?></p>
                <button type="button" class="link-btn ask-faq-btn" data-q="<?= htmlspecialchars($faq['q'], ENT_QUOTES, 'UTF-8') ?>">
                  Hỏi chi tiết chatbot về câu này →
                </button>
              </div>
            <?php endforeach; ?>
          </div>
        </div>
      </section>

      <!-- VIEW 6: HƯỚNG DẪN & GIỚI THIỆU -->
      <section id="view-guide" class="view">
        <div class="page-wrap">
          <div class="page-header">
            <div>
              <h2>Hướng dẫn sử dụng &amp; Kiến trúc hệ thống</h2>
              <p>Đồ án tốt nghiệp: Hệ thống Multi-Agent kết hợp GraphRAG hỗ trợ Thủ tục Hành chính công.</p>
            </div>
          </div>
          <div class="guide-grid">
            <div class="card">
              <h3 class="card-heading">Trạng thái cơ sở tri thức trực tiếp</h3>
              <div id="health-status" class="health-status">Đang kiểm tra kết nối Neo4j &amp; Vector Index...</div>
            </div>
            <div class="card">
              <h3 class="card-heading">3 chức năng chính của Chatbot</h3>
              <ul class="simple-list">
                <li><strong>Tra cứu thủ tục &amp; suy luận nhiều bước:</strong> Kết hợp tìm kiếm ngữ nghĩa và đồ thị tri thức Neo4j 2-hop.</li>
                <li><strong>Kiểm tra thành phần hồ sơ:</strong> Đối chiếu giấy tờ người dân hiện có, báo giấy còn thiếu và hỏi lại nếu thiếu tình huống.</li>
                <li><strong>Hướng dẫn thực hiện:</strong> Tóm tắt quy trình từng bước, nơi nộp (UBND cấp xã / Công an cấp xã / VNeID), thời hạn và lệ phí.</li>
              </ul>
            </div>
            <div class="card">
              <h3 class="card-heading">Hỏi đáp bằng Giọng nói (Micro &amp; Loa đọc)</h3>
              <p class="muted-p">
                Người dân (đặc biệt là người lớn tuổi hoặc ở địa bàn vùng cao ít quen gõ phím) có thể bấm nút <strong>Micro</strong> để nói trực tiếp câu hỏi bằng tiếng Việt, và bấm nút <strong>Nghe đọc</strong> (hoặc bật <strong>Tự đọc</strong>) để nghe trợ lý đọc lại hướng dẫn chi tiết.
              </p>
            </div>
            <div class="card">
              <h3 class="card-heading">Đăng nhập Google &amp; Lưu lịch sử</h3>
              <p class="muted-p">
                Bấm <strong>Đăng nhập bằng Google</strong> ở góc dưới bên trái để đồng bộ lịch sử cuộc trò chuyện cũ vào cơ sở dữ liệu SQLite. Bạn có thể xem lại hoặc xóa lịch sử ở mục <strong>Lịch sử trò chuyện</strong>.
              </p>
            </div>
          </div>
        </div>
      </section>

      <footer class="bottom-strip">
        <span class="gold-star" aria-hidden="true">★</span>
        CÔNG NGHỆ PHỤC VỤ NGƯỜI DÂN · MINH BẠCH THỦ TỤC · ĐỒNG HÀNH CÙNG CHÍNH QUYỀN SỐ
      </footer>
    </div>
  </div>

  <!-- Modal Đăng nhập Google & Tài khoản có mật khẩu -->
  <div id="login-modal" class="modal-backdrop" hidden>
    <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="login-modal-title">
      <div class="modal-head">
        <h3 id="login-modal-title">Đăng nhập tài khoản</h3>
        <button type="button" id="close-login-modal" class="modal-close" aria-label="Đóng">✕</button>
      </div>
      <p class="modal-sub">Đăng nhập để lưu bảo mật lịch sử các cuộc trò chuyện cũ của bạn.</p>

      <!-- Nút Google OAuth 2.0 thật -->
      <div id="real-google-signin-wrap" class="real-gsi-wrap" hidden>
        <div id="google-signin-btn-slot"></div>
        <div class="divider"><span>hoặc dùng tài khoản Email &amp; Mật khẩu</span></div>
      </div>

      <!-- Chuyển tab Đăng nhập / Đăng ký -->
      <div class="auth-tabs">
        <button type="button" class="auth-tab active" data-auth-tab="login">Đăng nhập</button>
        <button type="button" class="auth-tab" data-auth-tab="register">Đăng ký mới</button>
      </div>

      <!-- Form Đăng nhập (yêu cầu email đã đăng ký + mật khẩu đúng) -->
      <form id="local-login-form" class="modal-form">
        <label for="login-email">Email</label>
        <input id="login-email" type="email" placeholder="ten.cua.ban@gmail.com" autocomplete="email" required />

        <label for="login-password">Mật khẩu</label>
        <input id="login-password" type="password" placeholder="Nhập mật khẩu" autocomplete="current-password" required />

        <div id="login-error" class="form-error" hidden></div>
        <button type="submit" class="btn-blue btn-full">Đăng nhập</button>
      </form>

      <!-- Form Đăng ký mới (mã hóa mật khẩu PBKDF2-SHA256) -->
      <form id="local-register-form" class="modal-form" hidden>
        <label for="reg-name">Họ và tên</label>
        <input id="reg-name" type="text" placeholder="Nguyễn Văn A" autocomplete="name" required />

        <label for="reg-email">Email</label>
        <input id="reg-email" type="email" placeholder="ten.cua.ban@gmail.com" autocomplete="email" required />

        <label for="reg-password">Mật khẩu (tối thiểu 6 ký tự)</label>
        <input id="reg-password" type="password" placeholder="Tạo mật khẩu ít nhất 6 ký tự" minlength="6" autocomplete="new-password" required />

        <label for="reg-password2">Nhập lại mật khẩu</label>
        <input id="reg-password2" type="password" placeholder="Nhập lại mật khẩu" minlength="6" autocomplete="new-password" required />

        <div id="register-error" class="form-error" hidden></div>
        <button type="submit" class="btn-blue btn-full">Tạo tài khoản &amp; Đăng nhập</button>
      </form>

      <p id="oauth-hint" class="modal-hint"></p>
    </div>
  </div>

  <script>
    window.APP_CONFIG = {
      googleClientId: <?= json_encode(GOOGLE_CLIENT_ID) ?>
    };
  </script>
  <script src="assets/app.js?v=<?= @filemtime(__DIR__ . '/assets/app.js') ?: time() ?>"></script>
</body>
</html>
