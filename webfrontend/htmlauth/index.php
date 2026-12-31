<?php
require_once "loxberry_web.php";
require_once "common.php";
ini_set('display_errors', '0');
$tabs = array('overview' => 'Ladegerät', 'history' => 'Verlauf', 'info' => 'Info', 'loxone' => 'Loxone', 'settings' => 'Einstellungen');
$tab = isset($_GET['tab']) && is_string($_GET['tab']) ? $_GET['tab'] : '';
if (!isset($tabs[$tab]) && $tab !== 'help') $tab = 'overview';     // the help is not in the bar, it opens with the question mark of LoxBerry
$link = 'index.php?tab=';
$files = '/plugins/' . rawurlencode(LBPPLUGINDIR);          // shared with the page for the phone
LBWeb::lbheader("go-e Charger", "index.php?tab=help", "help.html");
$ms = array();
foreach (LBSystem::get_miniservers() as $n => $m) $ms[(string)$n] = $m['Name'];
$js = JSON_HEX_TAG | JSON_HEX_AMP;
?>
<link rel="stylesheet" href="<?= h($files) ?>/ui.css?v=<?= h(@filemtime(LBPHTMLDIR . '/ui.css')) ?>">
<div id="ge-app" class="ds-page"><div id="ge-root"><?php if ($tab === 'help') { ?><h1 class="ge-lead">Hilfe</h1><?php readfile(LBPTEMPLATEDIR . '/de/help.html'); } else echo 'Lade …'; ?></div><?php include 'tabs.php'; ?></div>
<div id="ge-toast" role="status"></div>
<script>
const TAB = <?= json_encode($tab, $js) ?>;
const FOLDER = <?= json_encode(LBPPLUGINDIR, $js) ?>;
const MINISERVERS = <?= json_encode((object)$ms, $js) ?>;
</script>
<script src="<?= h($files) ?>/ui.js?v=<?= h(@filemtime(LBPHTMLDIR . '/ui.js')) ?>"></script>
<?php
LBWeb::lbfooter();
