#!/bin/bash
# Runs before an upgrade: stop the service, keep the settings (LoxBerry empties the config folder)
PFOLDER=$3
LBHOME=${5:-$LBHOMEDIR}
KEEP="$LBHOME/data/plugins/$PFOLDER.upgrade"
CFG="$LBHOME/config/plugins/$PFOLDER/goe.json"
umask 077
# 1: the file is complete and an access or a key is entered
filled() { python3 -c 'import json,sys; c=json.load(open(sys.argv[1],encoding="utf-8")); sys.exit(0 if c.get("trigger_key") else 1)' "$1" 2>/dev/null; }

LBHOMEDIR="$LBHOME" bash "$LBHOME/bin/plugins/$PFOLDER/goe.sh" stop >/dev/null 2>&1
mkdir -p "$KEEP"
touch "$KEEP"          # goe.sh does not start the service while this folder is new
if filled "$CFG"; then
    if ! { cp -p "$CFG" "$KEEP/goe.json" && cmp -s "$CFG" "$KEEP/goe.json"; }; then
        rm -rf "${KEEP:?}"
        echo "<FAIL> Einstellungen konnten nicht gesichert werden (Speicher voll?). Das Update wird nicht ausgefuehrt"
        exit 2
    fi
    echo "<OK> Einstellungen gesichert"
    HIST="$LBHOME/data/plugins/$PFOLDER/history.json"
    if [ -s "$HIST" ]; then
        if ! { cp -p "$HIST" "$KEEP/history.json" && cmp -s "$HIST" "$KEEP/history.json"; }; then
            rm -rf "${KEEP:?}"
            echo "<FAIL> Ladeverlauf konnte nicht gesichert werden (Speicher voll?). Das Update wird nicht ausgefuehrt"
            exit 2
        fi
        echo "<OK> Ladeverlauf gesichert"
    fi
elif filled "$KEEP/goe.json"; then
    echo "<OK> Einstellungen aus einem abgebrochenen Update gefunden"
fi
exit 0
