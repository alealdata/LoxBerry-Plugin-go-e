<?php
// Page for the phone: app.php?k=<key>. No LoxBerry login; without the right key api.php gives no data
require_once "loxberry_system.php";
require_once LBPHTMLAUTHDIR . "/common.php";
ini_set('display_errors', '0');
header('Cache-Control: no-store');
header('Referrer-Policy: no-referrer');                         // the key is part of the address
header('X-Robots-Tag: noindex');
$key = isset($_GET['k']) && is_string($_GET['k']) && preg_match('/^[0-9a-f]{8,64}$/', $_GET['k']) ? $_GET['k'] : '';
$tabs = array('overview' => 'Ladegerät', 'history' => 'Verlauf', 'info' => 'Info');
$tab = 'overview';
$link = '#';
$icon = '/system/images/icons/' . rawurlencode(LBPPLUGINDIR) . '/icon_256.png';
?>
<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Wallbox</title>
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Wallbox">
<meta name="theme-color" content="#272d3a">
<link rel="icon" href="<?= h($icon) ?>">
<link rel="apple-touch-icon" href="<?= h($icon) ?>">
<link rel="stylesheet" href="ui.css?v=<?= h(@filemtime(__DIR__ . '/ui.css')) ?>">
</head>
<body class="ge-phone">
<div id="ge-app"><main id="ge-root">Lade …</main><?php include LBPHTMLAUTHDIR . '/tabs.php'; ?></div>
<div id="ge-toast" role="status"></div>
<script>
let TAB = "overview";
const APPKEY = <?= json_encode($key) ?>, MINISERVERS = {};
</script>
<script src="ui.js?v=<?= h(@filemtime(__DIR__ . '/ui.js')) ?>"></script>
</body>
</html>
