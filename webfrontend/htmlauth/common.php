<?php
// Shared helpers of the web pages
require_once "loxberry_system.php";
define('GE_SH', LBPBINDIR . '/goe.sh');

function h($s) { return htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8'); }

function ge_updating() {
    $dir = LBPDATADIR . '.upgrade';
    clearstatcache();
    return file_exists($dir) && time() - (int)@filemtime($dir) < 1800;
}

/* https, or a request of the LoxBerry to itself */
function ge_secure() {
    return (!empty($_SERVER['HTTPS']) && strtolower($_SERVER['HTTPS']) !== 'off') || in_array(isset($_SERVER['REMOTE_ADDR']) ? $_SERVER['REMOTE_ADDR'] : '', array('127.0.0.1', '::1'), true);
}

/* one request to the service. The socket is only accessible for the user loxberry */
function ge_ask($q, $timeout = 120) {
    $path = (is_dir('/dev/shm') ? '/dev/shm/' . basename(LBPBINDIR) : LBPLOGDIR) . '/goe.sock';
    $s = @stream_socket_client('unix://' . $path, $no, $err, 5);
    if (!$s) return array('ok' => false, 'down' => true, 'error' => 'Der Dienst läuft nicht');
    stream_set_timeout($s, $timeout);
    $line = json_encode($q, JSON_UNESCAPED_UNICODE) . "\n";
    for ($n = 0; $n < strlen($line); $n += $w) { $w = @fwrite($s, substr($line, $n)); if (!$w) break; }
    $a = json_decode((string)stream_get_contents($s), true);
    fclose($s);
    return is_array($a) ? $a : array('ok' => false, 'error' => 'Der Dienst antwortet nicht. Dauert die Anfrage länger, lade die Seite in einer Minute neu');
}

function ge_service($what) {
    return trim((string)shell_exec('LBHOMEDIR=' . escapeshellarg(LBHOMEDIR) . ' bash ' . escapeshellarg(GE_SH) . ' ' . escapeshellarg($what) . ' 2>&1'));
}

/* address of this LoxBerry for Loxone and for the phone */
function ge_base() {
    $port = function_exists('lbwebserverport') ? (int)lbwebserverport() : 80;
    return 'http://' . LBSystem::get_localip() . ($port && $port !== 80 ? ':' . $port : '');
}
