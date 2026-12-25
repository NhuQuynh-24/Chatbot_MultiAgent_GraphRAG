<?php
/**
 * PHP API Proxy: Chuyển tiếp toàn bộ request (kèm Authorization Bearer token) giữa
 * giao diện PHP và FastAPI AI Service (chat, auth Google, lịch sử cuộc trò chuyện, thủ tục, health).
 */
header('Content-Type: application/json; charset=utf-8');
require_once __DIR__ . '/config.php';

$action = $_GET['action'] ?? '';
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

$routes = [
    'health'               => ['GET',    '/api/health'],
    'procedures'           => ['GET',    '/api/procedures'],
    'chat'                 => ['POST',   '/api/chat'],
    'reset'                => ['POST',   '/api/chat/reset'],
    'auth_config'          => ['GET',    '/api/auth/config'],
    'auth_google'          => ['POST',   '/api/auth/google'],
    'auth_register'        => ['POST',   '/api/auth/register'],
    'auth_login'           => ['POST',   '/api/auth/login'],
    'auth_me'              => ['GET',    '/api/auth/me'],
    'conversations'        => ['GET',    '/api/conversations'],
    'conversation_detail'  => ['GET',    '/api/conversations/'],
    'conversation_delete'  => ['DELETE', '/api/conversations/'],
    'admin_sync_status'    => ['GET',    '/api/admin/sync/status'],
    'admin_sync_settings'  => ['GET',    '/api/admin/sync/settings'],
    'admin_sync_save'      => ['POST',   '/api/admin/sync/settings'],
    'admin_sync_test_relay'=> ['POST',   '/api/admin/sync/test_relay'],
    'admin_sync_run'       => ['POST',   '/api/admin/sync/run'],
    'admin_sync_history'   => ['GET',    '/api/admin/sync/history'],
    'admin_sync_detail'    => ['GET',    '/api/admin/sync/history/'],
    'admin_procedures'     => ['GET',    '/api/admin/procedures'],
    'admin_proc_detail'    => ['GET',    '/api/admin/procedures/'],
    'admin_proc_save'      => ['POST',   '/api/admin/procedures/'],
    'admin_collector_token'=> ['GET',    '/api/admin/collector/token'],
    'collector_poll'       => ['GET',    '/api/collector/poll'],
    'collector_progress'   => ['POST',   '/api/collector/progress'],
    'collector_submit'     => ['POST',   '/api/collector/submit'],
    'collector_fail'       => ['POST',   '/api/collector/fail'],
];

if (!isset($routes[$action])) {
    http_response_code(400);
    echo json_encode(['detail' => 'Hành động không hợp lệ.'], JSON_UNESCAPED_UNICODE);
    exit;
}

[$expectedMethod, $path] = $routes[$action];

if (
    $action === 'conversation_detail'
    || $action === 'conversation_delete'
    || $action === 'admin_sync_detail'
    || $action === 'admin_proc_detail'
    || $action === 'admin_proc_save'
) {
    $cid = preg_replace('/[^a-zA-Z0-9_\-\.]/', '', $_GET['id'] ?? '');
    if (!$cid) {
        http_response_code(400);
        echo json_encode(['detail' => 'Thiếu mã định danh.'], JSON_UNESCAPED_UNICODE);
        exit;
    }
    $path .= $cid;
}

$url = API_BASE_URL . $path;

if ($action === 'procedures') {
    $params = [];
    if (!empty($_GET['linh_vuc'])) $params['linh_vuc'] = $_GET['linh_vuc'];
    if (!empty($_GET['q'])) $params['q'] = $_GET['q'];
    if ($params) $url .= '?' . http_build_query($params);
}

if ($action === 'collector_poll' && !empty($_GET['host'])) {
    $url .= '?' . http_build_query(['host' => $_GET['host']]);
}

$rawBody = ($expectedMethod === 'POST') ? file_get_contents('php://input') : null;

// Chuyển tiếp Authorization & X-Collector-Token headers nếu có
$authHeader = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
$collectorTokenHeader = $_SERVER['HTTP_X_COLLECTOR_TOKEN'] ?? '';
if ((!$authHeader || !$collectorTokenHeader) && function_exists('apache_request_headers')) {
    $allHeaders = apache_request_headers();
    foreach ($allHeaders as $k => $v) {
        $kl = strtolower($k);
        if (!$authHeader && $kl === 'authorization') {
            $authHeader = $v;
        }
        if (!$collectorTokenHeader && $kl === 'x-collector-token') {
            $collectorTokenHeader = $v;
        }
    }
}

$headers = ['Content-Type: application/json', 'Accept: application/json'];
if ($authHeader) {
    $headers[] = 'Authorization: ' . $authHeader;
}
if ($collectorTokenHeader) {
    $headers[] = 'X-Collector-Token: ' . $collectorTokenHeader;
}

if (function_exists('curl_init')) {
    $ch = curl_init($url);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 120);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 8);
    curl_setopt($ch, CURLOPT_CUSTOMREQUEST, $expectedMethod);
    curl_setopt($ch, CURLOPT_HTTPHEADER, $headers);

    if ($expectedMethod === 'POST') {
        curl_setopt($ch, CURLOPT_POSTFIELDS, $rawBody ?: '{}');
    }

    $response = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curlErr = curl_error($ch);
    curl_close($ch);

    if ($response === false) {
        http_response_code(502);
        echo json_encode([
            'detail' => 'Không kết nối được FastAPI AI Service tại ' . API_BASE_URL . ' (' . $curlErr . ')',
        ], JSON_UNESCAPED_UNICODE);
        exit;
    }

    http_response_code($httpCode ?: 200);
    echo $response;
    exit;
}

$opts = [
    'http' => [
        'method'        => $expectedMethod,
        'header'        => implode("\r\n", $headers) . "\r\n",
        'timeout'       => 120,
        'ignore_errors' => true,
    ],
];
if ($expectedMethod === 'POST') {
    $opts['http']['content'] = $rawBody ?: '{}';
}
$response = @file_get_contents($url, false, stream_context_create($opts));
if ($response === false) {
    http_response_code(502);
    echo json_encode(['detail' => 'Không kết nối được FastAPI AI Service.'], JSON_UNESCAPED_UNICODE);
    exit;
}
echo $response;
