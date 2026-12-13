<?php
/**
 * Cấu hình kết nối từ giao diện PHP tới FastAPI AI Service.
 * Khi chạy local: mặc định http://127.0.0.1:8000
 * Khi đóng gói Docker Compose (Tuần 9): truyền biến môi trường API_BASE_URL=http://api:8000
 */
$apiBase = getenv('API_BASE_URL');
$publicApi = getenv('PUBLIC_API_URL');
$googleClientId = getenv('GOOGLE_CLIENT_ID');
define('API_BASE_URL', $apiBase ? rtrim($apiBase, '/') : 'http://127.0.0.1:8000');
define('PUBLIC_API_URL', $publicApi ? rtrim($publicApi, '/') : 'http://localhost:8000');
define('GOOGLE_CLIENT_ID', $googleClientId ? trim($googleClientId) : '');
define('APP_TITLE', 'Hệ thống Hỏi đáp Thủ tục Hành chính công');
define('APP_SUBTITLE', 'Hộ tịch & Cư trú · Multi-Agent + GraphRAG');
