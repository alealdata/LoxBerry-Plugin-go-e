#!/bin/bash
# Runs after an upgrade (after postinstall): bring the settings back
PFOLDER=$3
LBHOME=${5:-$LBHOMEDIR}
KEEP="$LBHOME/data/plugins/$PFOLDER.upgrade"
CFG="$LBHOME/config/plugins/$PFOLDER/goe.json"
if [ -f "$KEEP/goe.json" ]; then
    if cp -p "$KEEP/goe.json" "$CFG" && chmod 600 "$CFG" && cmp -s "$KEEP/goe.json" "$CFG"; then
        rm -f "$KEEP/goe.json"
        echo "<OK> Einstellungen zurueckgespielt"
    else
        echo "<WARNING> Einstellungen konnten nicht zurueckgespielt werden - Sicherung liegt in $KEEP"
    fi
fi
HIST="$LBHOME/data/plugins/$PFOLDER/history.json"
if [ -f "$KEEP/history.json" ]; then
    mkdir -p "$(dirname "$HIST")"
    if cp -p "$KEEP/history.json" "$HIST" && cmp -s "$KEEP/history.json" "$HIST"; then
        rm -f "$KEEP/history.json"
        echo "<OK> Ladeverlauf zurueckgespielt"
    else
        echo "<WARNING> Ladeverlauf konnte nicht zurueckgespielt werden - Sicherung liegt in $KEEP"
    fi
fi
rmdir "$KEEP" 2>/dev/null
exit 0
