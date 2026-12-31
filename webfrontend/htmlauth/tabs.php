<nav class="ge-tabs" aria-label="Seiten">
<?php
// bar with the pages, included by index.php and by the page for the phone
$icons = array(
    'overview' => '<path fill-rule="evenodd" d="M12 2a6 6 0 0 1 6 6v8a6 6 0 0 1-12 0V8a6 6 0 0 1 6-6zm1 8.500a3.700 3.700 0 1 0 0 7.400 3.700 3.700 0 0 0 0-7.400zM9 7.500A1.200 1.200 0 1 0 9 9.900 1.200 1.200 0 0 0 9 7.500z"/>',
    'history' => '<path fill-rule="evenodd" d="M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18zm-1.100 4v5.600l4.200 2.500 1.100-1.800-3.100-1.800V7z"/>',
    'info' => '<path d="M4 12h4v8H4zM10 4h4v16h-4zM16 9h4v11h-4z"/>',
    'loxone' => '<path fill-rule="evenodd" d="M12 3 2.500 11H5v9h14v-9h2.500zm-1.200 7.500h2.400v2.300h2.300v2.400h-2.300v2.300h-2.400v-2.300H8.500v-2.400h2.300z"/>',
    'settings' => '<path fill-rule="evenodd" d="m10.300 2-.5 2.700-1.700.9-2.500-1-1.700 2.900 2 1.900v2.200l-2 1.900 1.700 2.900 2.500-1 1.700.9.5 2.700h3.400l.5-2.700 1.700-.9 2.500 1 1.700-2.900-2-1.900V9.400l2-1.900-1.700-2.900-2.500 1-1.700-.9-.5-2.700zM12 7.500a3 3 0 1 1 0 6 3 3 0 0 1 0-6z"/>',
);
foreach ($tabs as $k => $label) { ?>
<a class="ge-tab<?= $k === $tab ? ' on' : '' ?>"<?= $k === $tab ? ' aria-current="page"' : '' ?> data-ajax="false" data-tab="<?= $k ?>" href="<?= $link === '#' ? '#' : $link . $k ?>"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><?= $icons[$k] ?></svg><?= h($label) ?></a>
<?php } ?>
</nav>
