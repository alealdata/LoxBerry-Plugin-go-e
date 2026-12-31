#!/bin/bash
# Control script for the go-e daemon: start | stop | restart | status | check
BINDIR="$(cd "$(dirname "$0")" && pwd)"
FOLDER="$(basename "$BINDIR")"
LBHOMEDIR=${LBHOMEDIR:-$(cd "$BINDIR/../../.." && pwd)}
LOGDIR="$LBHOMEDIR/log/plugins/$FOLDER"
if [ -d /dev/shm ]; then RAMDIR="/dev/shm/$FOLDER"; else RAMDIR="$LOGDIR"; fi
DATADIR="$LBHOMEDIR/data/plugins/$FOLDER"
PATTERN="$BINDIR/goe.py daemon"
export LBHOMEDIR
PY=python3

# pgrep (procps) is missing in some minimal Docker images -> fall back to /proc
daemon_pids() {
    if command -v pgrep >/dev/null 2>&1; then
        pgrep -f "$PATTERN" 2>/dev/null
        return
    fi
    local d cmd
    for d in /proc/[0-9]*; do
        cmd=$(tr '\0' ' ' < "$d/cmdline" 2>/dev/null)
        case "$cmd" in *"$PATTERN"*) echo "${d#/proc/}" ;; esac
    done
}
is_running() { [ -n "$(daemon_pids)" ]; }

# While an update is being installed the settings and the history are put aside: started now, the daemon would find nothing and write
# an empty history over the real one. A folder left behind by an update that failed does not block for longer than 15 minutes
updating() { [ -n "$(find "$DATADIR.upgrade" -maxdepth 0 -mmin -15 2>/dev/null)" ]; }

start() {
    if is_running; then echo "running"; return 0; fi
    if updating; then echo "update"; return 0; fi
    mkdir -p "$LOGDIR" "$DATADIR"
    mkdir -p -m 700 "$RAMDIR"
    rm -f "$RAMDIR/heartbeat"      # an old one would make the watchdog kill the fresh daemon
    if [ -f "$LOGDIR/daemon_stdout.log" ] && [ "$(stat -c %s "$LOGDIR/daemon_stdout.log" 2>/dev/null || echo 0)" -gt 1048576 ]; then
        tail -c 262144 "$LOGDIR/daemon_stdout.log" > "$LOGDIR/daemon_stdout.log.tmp" && \
            mv "$LOGDIR/daemon_stdout.log.tmp" "$LOGDIR/daemon_stdout.log"
    fi
    if command -v setsid >/dev/null 2>&1; then
        setsid nohup "$PY" "$BINDIR/goe.py" daemon >>"$LOGDIR/daemon_stdout.log" 2>&1 < /dev/null &
    else
        nohup "$PY" "$BINDIR/goe.py" daemon >>"$LOGDIR/daemon_stdout.log" 2>&1 < /dev/null &
    fi
    for i in 1 2 3 4 5; do
        sleep 1
        is_running && { echo "started"; return 0; }
    done
    echo "failed"
    return 1
}

stop() {
    local pids
    pids="$(daemon_pids)"
    if [ -n "$pids" ]; then
        kill $pids 2>/dev/null
        for i in $(seq 1 10); do is_running || break; sleep 1; done
        pids="$(daemon_pids)"
        [ -n "$pids" ] && kill -9 $pids 2>/dev/null
    fi
    rm -f "$DATADIR/daemon.pid"
    echo "stopped"
}

# Watchdog (cron): start if not running, restart if the heartbeat is older than 5 minutes
check() {
    # stopped on purpose in the web UI -> the watchdog leaves it alone
    [ -f "$LOGDIR/stopped_by_user" ] && return 0
    if ! is_running; then start; return; fi
    local hb="$RAMDIR/heartbeat" now age
    [ -f "$hb" ] || return 0
    now=$(date +%s)
    age=$(( now - $(stat -c %Y "$hb" 2>/dev/null || echo "$now") ))
    if [ "$age" -gt 300 ]; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') WARNING Watchdog: Daemon reagiert seit ${age}s nicht - Neustart" >> "$LOGDIR/goe.log"
        stop; start
    fi
}

case "$1" in
    start) start ;;
    stop) stop ;;
    restart) stop; start ;;
    check) check ;;
    status) is_running && echo "running" || echo "stopped" ;;
    *) echo "Usage: $0 start|stop|restart|status|check"; exit 1 ;;
esac
