<?php
// Commands of Loxone: trigger.php?key=<key>&do=start|stop|auto|amp|phases|limit|logic[&value=<number>][&box=<number of the charger>]
// No login, protected by the key
require_once "loxberry_system.php";
ini_set('display_errors', '0');
header('Content-Type: text/plain; charset=utf-8');
header('Cache-Control: no-store');
$q = array('action' => 'trigger');
foreach (array('key', 'do', 'value', 'box') as $k) $q[$k] = isset($_GET[$k]) && is_string($_GET[$k]) ? substr($_GET[$k], 0, 60) : '';
$s = @stream_socket_client('unix://' . (is_dir('/dev/shm') ? '/dev/shm/' . basename(LBPBINDIR) : LBPLOGDIR) . '/goe.sock', $no, $err, 5);
if (!$s) { http_response_code(503); exit("Dienst läuft nicht\n"); }
stream_set_timeout($s, 20);
fwrite($s, json_encode($q, JSON_INVALID_UTF8_SUBSTITUTE) . "\n");
$a = json_decode((string)stream_get_contents($s), true);
if (empty($a['ok'])) { http_response_code(isset($a['error']) && $a['error'] === 'Schlüssel falsch' ? 403 : 409); exit((isset($a['error']) ? $a['error'] : 'Fehler') . "\n"); }
echo "ok\n";
