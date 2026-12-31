#!/bin/bash
# Runs as user loxberry after the files have been copied
PNAME=$2
PFOLDER=$3
PVERSION=$4
LBHOME=${5:-$LBHOMEDIR}
BIN="$LBHOME/bin/plugins/$PFOLDER"

echo "<INFO> Installiere $PNAME $PVERSION"
chmod +x "$BIN/goe.py" "$BIN/goe.sh"
mkdir -p "$LBHOME/data/plugins/$PFOLDER" "$LBHOME/log/plugins/$PFOLDER"
chmod 600 "$LBHOME/config/plugins/$PFOLDER/goe.json" 2>/dev/null
if python3 -c "import paho.mqtt.client" 2>/dev/null; then
    echo "<OK> Python-Modul paho-mqtt vorhanden"
else
    echo "<WARNING> Python-Modul paho-mqtt fehlt (python3-paho-mqtt) - MQTT nicht verfuegbar, UDP geht trotzdem"
fi
exit 0
