#!/bin/bash
# Runs as root at the very end (after postupgrade): start the service
PFOLDER=$3
LBHOME=${5:-$LBHOMEDIR}
su loxberry -s /bin/bash -c "LBHOMEDIR='$LBHOME' bash '$LBHOME/bin/plugins/$PFOLDER/goe.sh' check" >/dev/null 2>&1 && echo "<OK> Dienst gestartet"
echo "<OK> Fertig - jetzt im Plugin unter 'Einstellungen' den Zugang zur Wallbox eintragen"
exit 0
