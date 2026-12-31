<?php
// Data and commands for the phone page. No LoxBerry login: the service checks the key and offers nothing but "get" and "command" here
require_once "loxberry_system.php";
require_once LBPHTMLAUTHDIR . "/common.php";
ini_set('display_errors', '0');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
$q = $_SERVER['REQUEST_METHOD'] === 'POST' ? json_decode((string)file_get_contents('php://input', false, null, 0, 4096), true) : null;
$ask = array('action' => 'app');
foreach (array('key', 'what', 'do', 'value', 'box') as $k) $ask[$k] = isset($q[$k]) && is_scalar($q[$k]) ? substr((string)$q[$k], 0, 80) : '';
if (!is_array($q)) $a = array('ok' => false, 'error' => 'Keine Daten');
elseif (ge_updating()) $a = array('ok' => false, 'updating' => true, 'error' => 'Das Plugin wird gerade aktualisiert');
else $a = ge_ask($ask, 20);
echo json_encode($a, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
