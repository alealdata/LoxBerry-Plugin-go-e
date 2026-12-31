<?php
// JSON endpoint of the web pages. The service answers almost everything and checks the input
require_once "common.php";
ini_set('display_errors', '0');
header('Cache-Control: no-store');

function out($d) {
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($d, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}
function fail($text) { out(array('ok' => false, 'error' => $text)); }

if ($_SERVER['REQUEST_METHOD'] === 'GET' && isset($_GET['action']) && $_GET['action'] === 'template') {
    $names = array('udp' => 'VIU_go-e.xml', 'mqtt' => 'VIU_go-e_MQTT.xml', 'out' => 'VO_go-e.xml');
    $kind = isset($_GET['kind']) && is_string($_GET['kind']) && isset($names[$_GET['kind']]) ? $_GET['kind'] : 'udp';
    $a = ge_ask(array('action' => 'template', 'kind' => $kind, 'box' => isset($_GET['box']) && is_string($_GET['box']) ? substr($_GET['box'], 0, 3) : '', 'base' => ge_base()), 20);
    if (empty($a['ok'])) fail($a['error']);
    header('Content-Type: application/xml; charset=utf-8');
    header('Content-Disposition: attachment; filename="' . (isset($_GET['box']) && preg_match('/^[2-9]$/', (string)$_GET['box']) ? str_replace('go-e', 'go-e' . $_GET['box'], $names[$kind]) : $names[$kind]) . '"');
    echo $a['xml'];
    exit;
}

// only POST with JSON: another web page cannot send that without asking (CSRF)
if ($_SERVER['REQUEST_METHOD'] !== 'POST' || stripos(isset($_SERVER['CONTENT_TYPE']) ? $_SERVER['CONTENT_TYPE'] : '', 'application/json') !== 0) fail('Nur per POST');
$q = json_decode((string)file_get_contents('php://input'), true);
if (!is_array($q) || !isset($q['action']) || !is_string($q['action'])) fail('Keine Daten');
if (ge_updating()) out(array('ok' => false, 'updating' => true, 'error' => 'Das Plugin wird gerade aktualisiert. Bitte warte, bis das Update fertig ist'));

switch ($q['action']) {
case 'get':
    $a = ge_ask($q, 20);
    $a['stopped'] = file_exists(LBPLOGDIR . '/stopped_by_user');
    $a['base'] = ge_base();
    out($a);

case 'service':
    $what = isset($q['what']) ? $q['what'] : '';
    if (!in_array($what, array('restart', 'stop'), true)) fail('Unbekannt');
    if ($what === 'stop') @touch(LBPLOGDIR . '/stopped_by_user'); else @unlink(LBPLOGDIR . '/stopped_by_user');
    $r = explode("\n", ge_service($what));
    out(array('ok' => in_array(end($r), array('stopped', 'started', 'running'), true), 'error' => 'Der Dienst startet nicht. Sieh ins Protokoll'));

case 'log':
    $lines = explode("\n", rtrim((string)@file_get_contents(LBPLOGDIR . '/goe.log')));
    out(array('ok' => true, 'log' => implode("\n", array_slice($lines, -300))));

case 'app_qr':
    $q['base'] = ge_base();
    out(ge_ask($q, 20));

case 'app':
case 'trigger':
    fail('Unbekannte Aktion');

default:
    out(ge_ask($q, 60));
}
