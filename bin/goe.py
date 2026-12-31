#!/usr/bin/env python3
"""LoxBerry plugin go-e: reads a go-eCharger over the go-e cloud (or in the own network), sends the values
to Loxone by MQTT and UDP and takes commands from Loxone.

goe.py daemon     the service, started by goe.sh
The web pages talk to it over a unix socket: one line JSON in, one JSON object out.
"""
import base64
import hmac
import json
import math
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
from xml.sax.saxutils import quoteattr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import charger  # noqa: E402
import history  # noqa: E402
import share  # noqa: E402
import udp  # noqa: E402
from charger import Charger, ChargerError  # noqa: E402

VERSION = "0.6.0"
FOLDER = os.path.basename(HERE) if os.path.basename(os.path.dirname(HERE)) == "plugins" else "goe"
LBHOME = os.environ.get("LBHOMEDIR") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CFG_FILE = os.path.join(LBHOME, "config", "plugins", FOLDER, "goe.json")
HISTORY = os.path.join(LBHOME, "data", "plugins", FOLDER, "history.json")
LOGDIR = os.path.join(LBHOME, "log", "plugins", FOLDER)
LOG_FILE = os.path.join(LOGDIR, "goe.log")
GENERAL_JSON = os.path.join(LBHOME, "config", "system", "general.json")
RAMDIR = os.path.join("/dev/shm", FOLDER) if os.path.isdir("/dev/shm") else LOGDIR
SOCKET = os.path.join(RAMDIR, "goe.sock")
HEARTBEAT = os.path.join(RAMDIR, "heartbeat")

DEFAULTS = {
    "chargers": [],                                          # see clean_chargers()
    "interval": 15, "interval_idle": 60,
    "control": True, "trigger_key": "",
    "app": {"enabled": False, "control": True, "key": ""},    # page for the phone
    "price": {"mode": "fixed", "ct": 0.0, "topic": ""},      # ct/kWh; mode mqtt: from another plugin, ct is the reserve
    "limit": {"enabled": False, "amp": 32},                  # A per phase for all chargers together
    "mqtt": {"enabled": True, "prefix": "goe"},
    "udp": {"enabled": False, "ms": "1", "port": 7074},
}
FULL_S = 300                    # everything is sent again after this time
OFFLINE_S = 180                 # so long without data: online = 0
GAP_S = 5                       # least time between two changes of the same setting
KEEP_S = 90                     # a command that cannot be delivered is dropped after this time
TRUST_S = 45                    # so long the value sent counts, the status of the cloud may still be the old one
BACKOFF_MAX_S = 120
MIN_A = share.MIN_A
SHARE = "Stromgrenze"           # source of the commands that keep the common limit
MAX_CHARGERS = 8
STUCK_S = 240                   # a thread without a sign of life for so long: the watchdog starts the service again
NO_CHARGER = "Der Zugang zur Wallbox ist noch nicht eingetragen"
PRICE_MAX_S = 26 * 3600        # an older price of the other plugin does not count
WRITE_S = 600                   # a running charge is written this often, to spare the SD card
LOGIC = {3: "Basic", 4: "Eco", 5: "Daily Trip"}                # names of the go-e app

LABELS = {
    "online": "Wallbox erreichbar", "car": "Fahrzeugstatus", "connected": "Auto angesteckt", "charging": "Lädt", "allowed": "Laden freigegeben",
    "power": "Ladeleistung kW", "power_l1": "Leistung L1 kW", "power_l2": "Leistung L2 kW", "power_l3": "Leistung L3 kW",
    "current_l1": "Strom L1 A", "current_l2": "Strom L2 A", "current_l3": "Strom L3 A",
    "voltage_l1": "Spannung L1 V", "voltage_l2": "Spannung L2 V", "voltage_l3": "Spannung L3 V", "phases": "Aktive Phasen",
    "session_kwh": "Geladen seit Anstecken kWh", "total_kwh": "Zählerstand kWh",
    "session_eur": "Kosten seit Anstecken €", "month_kwh": "Geladen diesen Monat kWh", "month_eur": "Kosten diesen Monat €",
    "amp": "Eingestellter Strom A", "amp_allowed": "Erlaubter Strom A", "amp_max": "Höchster Strom A",
    "mode": "Ladevorgabe", "logic": "Lademodus", "phase_mode": "Phasenmodus", "limit_kwh": "Energielimit kWh",
    "temperature": "Temperatur °C", "error": "Fehlercode", "reason": "Grund", "age": "Alter der Daten s", "cmd_failed": "Befehl fehlgeschlagen",
}


class Bad(Exception):
    """wrong input, text for the user"""


# ------------------------------------------------------------------ files

def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """always 0600: the token is inside"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_config():
    raw = read_json(CFG_FILE, {})
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for k, v in DEFAULTS.items():
        c = raw.get(k)
        if isinstance(v, dict):
            out[k] = dict(v, **{a: b for a, b in (c if isinstance(c, dict) else {}).items() if a in v and type(b) is type(v[a])})
        else:
            out[k] = c if type(c) is type(v) else v
    # up to 0.4 there was one charger, written at the top level
    old = dict({k: raw.get(k) for k in ("mode", "serial", "token", "address")}, id=1) if "chargers" not in raw and (raw.get("serial") or raw.get("address")) else None
    out["chargers"] = clean_chargers([old] if old else out["chargers"])
    return out


def clean_chargers(rows):
    out = {}
    for r in rows:
        if isinstance(r, dict) and type(r.get("id")) is int and 1 <= r["id"] <= 99:
            t = {k: r[k] if isinstance(r.get(k), str) else "" for k in ("name", "serial", "token", "address")}
            out[r["id"]] = dict(t, id=r["id"], mode="local" if r.get("mode") == "local" else "cloud")
    return [out[k] for k in sorted(out)]


def log(level, text):
    os.makedirs(LOGDIR, exist_ok=True)
    try:
        if os.path.getsize(LOG_FILE) > 1024 * 1024:
            os.replace(LOG_FILE, LOG_FILE + ".1")
    except OSError:
        pass
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write("%s %-7s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), level, text))


# ------------------------------------------------------------------ MQTT

def mqtt_details():
    m = (read_json(GENERAL_JSON, {}) or {}).get("Mqtt") or {}
    try:
        port = int(m.get("Brokerport") or 1883)
    except (TypeError, ValueError):
        port = 1883
    return {"host": m.get("Brokerhost") or "localhost", "port": port, "user": m.get("Brokeruser") or None, "password": m.get("Brokerpass") or None}


class Mqtt:
    """<prefix>/<value> retained, commands <prefix>/cmd/<command>. Works with paho-mqtt 1.x (Debian 12) and 2.x (Debian 13)"""
    def __init__(self, prefix, on_command, on_ready, price_topic="", on_price=None, topics=("",)):
        self.will = list(topics)                             # prefixes of the chargers. A broker takes one last will only: the first gets it
        self.price_topic, self.on_price = price_topic, on_price
        self.prefix, self.on_command, self.on_ready = prefix, on_command, on_ready
        self.client, self.connected, self.error = None, False, ""

    def start(self):
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            self.error = "Python-Modul paho-mqtt fehlt"
            log("ERROR", self.error)
            return
        d = mqtt_details()
        name = "goe-%d" % os.getpid()
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=name) if hasattr(mqtt, "CallbackAPIVersion") else mqtt.Client(client_id=name)
        if d["user"]:
            c.username_pw_set(d["user"], d["password"])
        if self.will:
            c.will_set("%s/%sonline" % (self.prefix, self.will[0]), "0", qos=1, retain=True)
        c.on_connect, c.on_disconnect, c.on_message = self._on_connect, self._on_disconnect, self._on_message
        c.reconnect_delay_set(2, 60)
        self.client = c
        try:
            c.connect_async(d["host"], d["port"], 30)
            c.loop_start()
        except (OSError, ValueError) as e:
            self.error = "MQTT %s:%s – %s" % (d["host"], d["port"], e)
            log("ERROR", self.error)

    def _on_connect(self, c, userdata, flags, reason, *props):
        if reason.is_failure if hasattr(reason, "is_failure") else reason != 0:
            self.connected, self.error = False, "Der MQTT-Broker lehnt ab (%s)" % reason
            log("ERROR", self.error)
            return
        self.connected, self.error = True, ""
        c.subscribe([(self.prefix + "/cmd/+", 1), (self.prefix + "/+/cmd/+", 1)])
        if self.price_topic:
            c.subscribe(self.price_topic, 0)
        log("INFO", "MQTT verbunden")
        self.on_ready()

    def _on_disconnect(self, *a):
        if self.connected:
            log("WARNING", "MQTT getrennt")
        self.connected = False

    def _on_message(self, c, userdata, msg):
        if self.price_topic and msg.topic == self.price_topic:
            return self.on_price(msg.payload[:40].decode("utf-8", "replace"))
        if msg.retain:
            return                                           # an old command must not run again after a restart
        part = msg.topic[len(self.prefix) + 1:].split("/")
        box, do, value = part[0] if len(part) == 3 else "1", part[-1], msg.payload[:40].decode("utf-8", "replace").strip()
        if do in ("start", "stop", "auto") and value == "0":
            return                                           # the falling edge of a Loxone output
        try:
            self.on_command(box, do, value, "MQTT")
        except Bad as e:
            log("WARNING", "Befehl über MQTT abgelehnt: %s" % e)

    def publish(self, key, value):
        if self.client and self.connected:
            self.client.publish("%s/%s" % (self.prefix, key), str(value), qos=0, retain=True)

    def clear(self, keys):
        """takes retained values away from the broker"""
        if self.client and self.connected:
            for k in keys:
                last = self.client.publish("%s/%s" % (self.prefix, k), b"", qos=1, retain=True)
            try:
                last.wait_for_publish(2)
            except (RuntimeError, ValueError):
                pass

    def stop(self):
        if self.client:
            try:
                if self.connected:
                    for t in self.will:
                        self.client.publish("%s/%sonline" % (self.prefix, t), "0", qos=1, retain=True).wait_for_publish(2)
            except (RuntimeError, ValueError):
                pass
            self.client.disconnect()
            self.client.loop_stop()


def price_hint():
    """topic of the all-in price of the plugin Strommanager, if it is installed and publishes prices"""
    c = read_json(os.path.join(LBHOME, "config", "plugins", "strommanager", "solarweb.json"), {})
    c = c if isinstance(c, dict) else {}
    return "%s/gesamt_ct" % (c.get("topic") or "solarweb") if c.get("price_enabled") and c.get("mqtt_enabled", True) else ""


# ------------------------------------------------------------------ commands

def parse_number(text, what):
    try:
        v = float(str(text).strip().replace(",", "."))
    except ValueError:
        v = math.nan
    if not math.isfinite(v):
        raise Bad("%s: Zahl fehlt" % what)
    return v


def parse_command(do, value, raw):
    """-> (API key, value, text for the user)"""
    if do in ("start", "stop", "auto"):
        return {"start": ("frc", 2, "Laden starten"), "stop": ("frc", 1, "Laden stoppen"), "auto": ("frc", 0, "Automatik der Wallbox")}[do]
    if do == "amp":
        top, v = charger.max_amp(raw), math.floor(parse_number(value, "Ladestrom") + 1e-6)
        if v < MIN_A:
            raise Bad("Ladestrom unter %d A geht nicht, zum Beenden „stop“ verwenden" % MIN_A)
        v = min(v, top)                                      # Loxone may ask for more than this charger can do
        return "amp", v, "Ladestrom %d A" % v
    if do == "phases":
        v = parse_number(value, "Phasen")
        if v not in (0, 1, 3):
            raise Bad("Phasen: 1, 3 oder 0 (automatisch)")
        return "psm", {0: 0, 1: 1, 3: 2}[int(v)], {0: "Phasen automatisch", 1: "1-phasig laden", 3: "3-phasig laden"}[int(v)]
    if do == "limit":
        v = parse_number(value, "Energielimit")
        if not 0 <= v <= 200:
            raise Bad("Energielimit: 0 (aus) bis 200 kWh")
        return "dwo", round(v * 1000) or None, "Energielimit %s kWh" % ("%.1f" % v).replace(".", ",") if v else "Energielimit aus"
    if do == "logic":
        v = parse_number(value, "Lademodus")
        if v not in LOGIC:
            raise Bad("Lademodus: 3 Basic, 4 Eco oder 5 Daily Trip")
        return "lmo", int(v), "Lademodus " + LOGIC[v]
    raise Bad("Unbekannter Befehl")


# ------------------------------------------------------------------ service

class Unit:
    """one charger: its access, values, commands and charges. Has a thread of its own, so that a dead charger does not hold up the others"""
    def __init__(self, service, entry, data=None):
        self.service, self.entry, self.id, self.lock = service, entry, entry["id"], service.lock
        # the first one has the addresses in Loxone from the time when there was only one
        self.topic, self.udp_name = ("", "goe") if self.id == 1 else ("%d/" % self.id, "goe%d" % self.id)
        self.history = history.History(data)
        w = data.get("wish") if isinstance(data, dict) else None
        self.wish = w if type(w) is int and MIN_A <= w <= 32 else None        # current the user wants; kept only while there is a common limit
        self.hold = 0                                        # no new try for the limit before this time
        self.sent, self.full_ts = {}, 0
        self.wake, self.alive, self.thread, self.beat = threading.Event(), True, None, time.time()
        self.reset()

    @property
    def cfg(self):
        return self.service.cfg

    def title(self):
        return self.entry["name"] or str(self.raw.get("fna") or "")[:60] or ("Wallbox" if self.id == 1 else "Wallbox %d" % self.id)

    def log(self, level, text):
        log(level, text if self.id == 1 and len(self.service.units) < 2 else "Lader %d: %s" % (self.id, text))

    def start(self):
        if not self.thread:
            self.thread = threading.Thread(target=self.work, daemon=True)
            self.thread.start()

    def work(self):
        while self.alive and self.service.running:
            self.wake.clear()
            try:
                wait = self.step()
            except Exception as e:  # noqa: BLE001 - logged, the next round may work
                self.log("ERROR", "%s: %s" % (type(e).__name__, e))
                wait = 5
            self.beat = time.time()
            self.wake.wait(wait)

    def remove(self):
        """last news to Loxone: not reachable, no values from the past"""
        with self.lock:
            self.alive, self.box, self.raw, self.data_ts, self.ok_ts, self.last_cmd, self.pending = False, None, {}, 0, 0, None, {}
            self.history = history.History()
        self.publish(True)
        self.wake.set()
        if self.service.mqtt:
            self.service.mqtt.will = [t for t in self.service.mqtt.will if t != self.topic]       # or its "online" comes back at the end
            self.service.mqtt.clear([self.topic + k for k in LABELS])

    def reset(self):
        """another charger or another way to it"""
        self.box = self.make_box(self.entry)
        self.raw, self.data_ts, self.ok_ts, self.error, self.fails = {}, 0, 0, "", 0
        self.next_poll, self.quick_until = 0, 0
        self.pending, self.last_set, self.last_cmd = {}, {}, None

    @staticmethod
    def make_box(c):
        if c["mode"] == "local":
            return Charger("local", address=c["address"], version=VERSION) if c["address"] else None
        return Charger("cloud", serial=c["serial"], token=c["token"], version=VERSION) if c["serial"] and c["token"] else None

    def poll(self):
        """one question to the charger; the answer is dropped if the settings changed meanwhile"""
        box = self.box
        if not box:
            return
        try:
            raw, ts = box.status()
            err = ""
        except ChargerError as e:
            raw, ts, err = None, 0, str(e)
        with self.lock:
            if box is not self.box:
                return
            now = time.time()
            if raw is None:
                self.fails += 1
                if err != self.error:
                    self.log("WARNING", err)
                self.error = err
                self.next_poll = now + min(BACKOFF_MAX_S, self.cfg["interval"] * 2 ** min(self.fails - 1, 4))
            else:
                if self.error or not self.ok_ts:
                    self.log("INFO", "Wallbox antwortet")
                self.raw, self.data_ts, self.ok_ts, self.error, self.fails = raw, ts, now, "", 0
                self.history.update(raw, now, self.service.price())
                busy = raw.get("car") in (2, 3, 4)
                self.next_poll = now + (3 if now < self.quick_until else self.cfg["interval"] if busy else max(self.cfg["interval"], self.cfg["interval_idle"]))
        self.service.balance()
        self.service.save_history()
        self.publish()

    def online(self):
        return bool(self.ok_ts) and time.time() - self.ok_ts < max(OFFLINE_S, 3 * self.cfg["interval_idle"])

    def values(self):
        with self.lock:
            out = charger.values(self.raw)
            out["online"] = int(self.online())
            out["cmd_failed"] = int(bool(self.last_cmd and self.last_cmd["state"] == "failed"))
            now, month = self.history.current(), self.history.months(time.time())[0]
            out.update(session_eur=(now or {}).get("eur") or 0, month_kwh=month["kwh"], month_eur=month["eur"] or 0)
            if self.data_ts:
                out["age"] = max(0, int(time.time() - self.data_ts))
            return out

    def publish(self, full=False):
        with self.lock:
            now = time.time()
            full = full or now - self.full_ts >= FULL_S
            if full:
                self.full_ts = now
            out = self.values()
            # the age alone is no news: it goes out with the others or once a minute
            new = {k: v for k, v in out.items() if full or (self.sent.get(k) != v if k != "age" else abs(v - self.sent.get(k, -99)) >= 60)}
            self.sent = dict(self.sent, **new)
            c, m = self.cfg["udp"], self.service.mqtt
        if not new:
            return
        if m:
            for k, v in new.items():
                m.publish(self.topic + k, v)
        if c["enabled"]:
            err = udp.send(udp.target_host(LBHOME, c["ms"]), c["port"], [p for _k, p in udp.datagrams(new, self.udp_name)])[1]
            if err and err != self.service.udp_error:
                self.log("ERROR", err)
            self.service.udp_error = err

    # -------------------------------------------------------------- commands

    def command(self, do, value, source):
        """takes a command; the worker sends it. Only the newest value per setting counts"""
        with self.lock:
            if not self.cfg["control"]:
                raise Bad("Steuern ist in den Einstellungen ausgeschaltet")
            if not self.box:
                raise Bad(NO_CHARGER)
            key, v, text = parse_command(do, value, self.raw)
            now = time.time()
            if key == "amp" and self.service.limited():
                self.wish = v                                # the limit decides how much of it is possible
                if source not in ("MQTT", "Loxone"):         # those may come every few seconds: not onto the SD card each time
                    self.history.dirty = True
                self.last_cmd = {"ts": now, "text": text, "source": source, "state": "shared", "error": ""}
                self.service.balance()
                return text
            if key not in self.pending and self.current(key, now) == (v,):
                return text + ": ist schon so eingestellt"
            self.pending[key] = {"value": v, "text": text, "source": source, "ts": now, "next": max(now, self.last_set.get(key, (0,))[0] + GAP_S)}
            self.last_cmd = {"ts": now, "text": text, "source": source, "state": "waiting", "error": ""}
        self.wake.set()
        return text

    def current(self, key, now):
        """(value,) the charger surely has, () if unknown"""
        ts, v = self.last_set.get(key, (0, None))
        if now - ts < TRUST_S:
            return (v,)
        return (self.raw[key],) if key in self.raw and self.data_ts > ts and now - self.data_ts < 2 * self.cfg["interval_idle"] else ()

    def amp_now(self):
        """current set in the charger, as far as known"""
        ts, v = self.last_set.get("amp", (0, None))
        if v and (time.time() - ts < TRUST_S or self.data_ts <= ts):
            return v
        v = charger.number(self.raw.get("amp"))
        return int(v) if v else None

    def send_pending(self):
        """stop before everything else. -> seconds until the next one is due"""
        while True:
            with self.lock:
                now, box = time.time(), self.box
                due = sorted((k for k, p in self.pending.items() if p["next"] <= now), key=lambda k: (k != "frc", self.pending[k]["ts"]))
                if not due or not box:
                    return min((p["next"] - now for p in self.pending.values()), default=60)
                key = due[0]
                p = self.pending[key]
            err = None
            try:
                box.set(key, p["value"])
            except ChargerError as e:
                err = e
            failed = False
            with self.lock:
                now = time.time()
                if box is not self.box:
                    return 0
                newest = self.pending.get(key) is p
                if err is None:
                    self.last_set[key] = (now, p["value"])
                    self.quick_until, self.next_poll = now + 15, now + 2
                    self.log("INFO", "%s (%s) gesendet" % (p["text"], p["source"]))
                    if newest:
                        del self.pending[key]
                    else:
                        self.pending[key]["next"] = now + GAP_S
                    self.note(p, "sent")
                elif newest and err.retry and now - p["ts"] < KEEP_S:
                    p["next"] = now + GAP_S
                elif newest:
                    del self.pending[key]
                    failed = True
                    if p["source"] == SHARE:
                        self.hold = now + 60
                    self.log("ERROR", "%s (%s) nicht ausgeführt: %s" % (p["text"], p["source"], err))
                    self.note(p, "failed", str(err))
            if failed or err is None:
                self.publish()

    def note(self, p, state, error=""):
        if self.last_cmd and self.last_cmd["ts"] == p["ts"]:
            self.last_cmd.update(state=state, error=error)

    def other_charger(self, yes):
        """the running charge belongs to the old one"""
        if yes:
            if self.history.open:
                self.history.close(self.history.open["seen"])
            self.history.free_wh, self.wish = None, None
            self.service.save_history()

    def step(self):
        """one round of the worker -> seconds to wait"""
        wait = self.send_pending()
        if self.box and time.time() >= self.next_poll:
            self.poll()
        else:
            self.publish()                                   # online and age change without an answer, too
        return max(0.2, min(5, wait, self.next_poll - time.time() if self.box else 5))


class Service:
    def __init__(self):
        self.cfg = load_config()
        if not self.cfg["trigger_key"]:
            self.cfg["trigger_key"] = secrets.token_hex(12)
            self.save()
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.running = True
        self.mqtt = None
        self.udp_error, self.mqtt_price, self.written = "", None, time.time()
        h = read_json(HISTORY, {})
        h = h if isinstance(h, dict) else {}
        h = {"1": h} if "rows" in h else h.get("chargers") if isinstance(h.get("chargers"), dict) else {}
        self.units = [Unit(self, e, h.get(str(e["id"]))) for e in self.cfg["chargers"]]

    def save(self):
        write_json(CFG_FILE, self.cfg)

    def unit(self, box):
        """the charger with this number"""
        for u in self.units:
            if str(u.id) == str(box):
                return u
        raise Bad("Diesen Lader gibt es nicht" if self.units else NO_CHARGER)

    def chosen(self, q):
        """for the pages: without a number the first charger"""
        return self.unit(q.get("box") or (self.units[0].id if self.units else 0))

    def command(self, box, do, value, source):
        return self.unit(box).command(do, value, source)

    # -------------------------------------------------------------- history and costs

    def save_history(self, force=False):
        with self.lock:
            now, all_ = time.time(), [u.history for u in self.units]
            if not (force or any(h.dirty for h in all_) or now - self.written >= WRITE_S and any(h.open for h in all_)):
                return
            try:
                write_json(HISTORY, {"chargers": {str(u.id): dict(u.history.data(), **({"wish": u.wish} if u.wish else {})) for u in self.units}})
                for h in all_:
                    h.dirty = False
            except OSError as e:
                log("ERROR", "Ladeverlauf nicht schreibbar: %s" % e)
            self.written = now

    def on_price(self, text):
        try:
            ct = parse_number(text, "Preis")
        except Bad:
            return
        if -100 <= ct <= 500:
            self.mqtt_price = (time.time(), ct)

    def price(self):
        """ct/kWh now or None"""
        p, m = self.cfg["price"], self.mqtt_price
        if p["mode"] == "mqtt" and m and time.time() - m[0] < PRICE_MAX_S:
            return m[1]
        return p["ct"] or None

    # -------------------------------------------------------------- common current limit

    def limited(self):
        return self.cfg["limit"]["enabled"] and self.cfg["control"]

    def balance(self):
        """splits the limit and queues what has to change. A charger is raised only after the others have been lowered"""
        with self.lock:
            # right after the start wait until each has answered or failed, otherwise the currents go down and up again
            if not self.limited() or not all(u.ok_ts or u.fails for u in self.units):
                return
            now, total, groups, amps = time.time(), self.cfg["limit"]["amp"], {"charging": {}, "idle": {}, "fixed": {}}, {}
            for u in self.units:
                amps[u.id] = a = u.amp_now()
                if u.wish is None:
                    u.wish = a
                if u.online() and a:
                    groups["charging" if u.raw.get("car") == 2 else "idle"][u.id] = max(MIN_A, min(u.wish, charger.max_amp(u.raw)))
                else:
                    groups["fixed"][u.id] = a or u.wish or 16
            want = share.share(total, **groups)
            using = [u.id for u in self.units if u.id not in groups["idle"]]
            for u in self.units:
                if u.id not in want or now < u.hold:
                    continue
                v, p = want[u.id], u.pending.get("amp")
                others = sum(max(amps[k], want.get(k, 0)) for k in using if k != u.id and k not in groups["fixed"]) + sum(groups["fixed"].values())
                # with an unreachable charger there may be more than the limit already: then the least current must do
                if v == amps[u.id] or v > amps[u.id] and v > MIN_A and others + v > total:
                    if p and p["source"] == SHARE:
                        del u.pending["amp"]
                elif not p or p["value"] != v:
                    u.pending["amp"] = {"value": v, "text": "Ladestrom %d A" % v, "source": SHARE, "ts": now, "next": max(now, u.last_set.get("amp", (0,))[0] + GAP_S)}
                    u.wake.set()

    def share_info(self, u):
        """for the pages, None without a limit"""
        if not self.limited() or not u:
            return None
        used = sum(b.amp_now() or 0 for b in self.units if b.raw.get("car") == 2 or not b.online())
        return {"total": self.cfg["limit"]["amp"], "wish": u.wish, "used": used, "missing": [b.title() for b in self.units if not b.online()]}

    def op_save_limit(self, q):
        on, low = q.get("enabled") is True, MIN_A * max(1, len(self.units))
        amp = parse_number(q.get("amp"), "Stromgrenze")
        if amp != int(amp) or not low <= amp <= 250:
            raise Bad("Stromgrenze: ganze Ampere von %d bis 250. Jeder Lader braucht mindestens %d A" % (low, MIN_A))
        if on and not self.cfg["control"]:
            raise Bad("Schalte dafür zuerst „Wallbox steuern“ ein")
        with self.lock:
            was = self.cfg["limit"]["enabled"]
            self.cfg["limit"] = {"enabled": on, "amp": int(amp)}
            self.save()
            if on:
                self.balance()
            for u in self.units if was and not on else ():
                u.pending.pop("amp", None)
                if u.wish and u.wish != u.amp_now() and self.cfg["control"] and u.box:      # everybody gets the own current back
                    now = time.time()
                    u.pending["amp"] = {"value": u.wish, "text": "Ladestrom %d A" % u.wish, "source": SHARE, "ts": now, "next": now}
                    u.wake.set()
                u.wish = None
            self.save_history(True)
        return {}

    # -------------------------------------------------------------- web pages

    def handle(self, q):
        fn = getattr(self, "op_" + str(q.get("action") or ""), None)
        if not fn:
            return {"ok": False, "error": "Unbekannte Aktion"}
        try:
            return dict({"ok": True}, **(fn(q) or {}))
        except (Bad, ChargerError) as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:  # noqa: BLE001 - the page needs an answer, the service must go on
            log("ERROR", "%s: %s: %s" % (q.get("action"), type(e).__name__, e))
            return {"ok": False, "error": "Interner Fehler, siehe Protokoll"}

    def op_get(self, q):
        with self.lock:
            u = next((x for x in self.units if str(x.id) == str(q.get("box"))), self.units[0] if self.units else None)
            v, raw = (u.values(), u.raw) if u else ({}, {})
            c = {k: x for k, x in self.cfg.items() if k != "chargers"}
            return {
                "version": VERSION, "now": time.time(), "config": c, "ready": bool(u and u.box), "box_id": u.id if u else 0, "title": u.title() if u else "Wallbox",
                "chargers": [dict({k: x for k, x in b.entry.items() if k != "token"}, has_token=bool(b.entry["token"]), title=b.title(), online=b.online(), error=b.error,
                                  car=charger.CAR.get(charger.values(b.raw).get("car"), "")) for b in self.units], "max_chargers": MAX_CHARGERS,
                "values": v, "error": u.error if u else "", "data_ts": u.data_ts if u else 0, "last_cmd": u.last_cmd if u else None, "max_amp": charger.max_amp(raw),
                "text": {"car": charger.CAR.get(v.get("car"), "Unbekannt"), "error": charger.ERR.get(v.get("error"), ""), "reason": charger.REASON.get(v.get("reason"), "")},
                "box": {"name": str(raw.get("fna") or "")[:60], "type": str(raw.get("typ") or "")[:60], "firmware": str(raw.get("fwv") or "")[:30], "ocpp": raw.get("ocppe") is True},
                "mqtt": {"connected": bool(self.mqtt and self.mqtt.connected), "error": self.mqtt.error if self.mqtt else ""}, "udp_error": self.udp_error, "labels": LABELS,
                "share": self.share_info(u), "price": self.price(), "price_hint": price_hint()}

    def op_command(self, q):
        return {"text": self.chosen(q).command(str(q.get("do") or ""), q.get("value", ""), "Webseite")}

    def op_trigger(self, q):
        """command of Loxone over trigger.php. Without a number it means charger 1, never another one"""
        if not hmac.compare_digest(str(q.get("key") or "").encode(), self.cfg["trigger_key"].encode()):
            raise Bad("Schlüssel falsch")
        return {"text": self.command(q.get("box") or "1", str(q.get("do") or ""), q.get("value", ""), "Loxone")}

    def op_save_charger(self, q):
        """id 0 or none: a new one. Saved only if the charger answers, or if the user wants it anyway"""
        u = self.unit(q["id"]) if q.get("id") else None
        if not u and len(self.units) >= MAX_CHARGERS:
            raise Bad("Mehr als %d Lader gehen nicht" % MAX_CHARGERS)
        need = MIN_A * (len(self.units) + 1)
        if not u and self.cfg["limit"]["enabled"] and self.cfg["limit"]["amp"] < need:
            raise Bad("Für einen weiteren Lader muss die gemeinsame Stromgrenze mindestens %d A sein" % need)
        new = dict(u.entry if u else {"id": 0, "serial": "", "token": "", "address": ""}, mode="local" if q.get("mode") == "local" else "cloud")
        new["name"] = re.sub(r"[\x00-\x1f\x7f]", " ", str(q.get("name") or "")).strip()[:40]
        if new["mode"] == "local":
            new["address"] = charger.clean_address(q.get("address"))
            if not new["address"]:
                raise Bad("Adresse der Wallbox fehlt oder ist ungültig")
        else:
            new["serial"] = charger.clean_serial(q.get("serial"))
            token = str(q.get("token") or "").strip()
            if token and not re.fullmatch(r"[\x21-\x7e]{8,200}", token):
                raise Bad("Das Token enthält ungültige Zeichen oder ist zu kurz")
            new["token"] = token or new["token"]
            if not new["serial"]:
                raise Bad("Seriennummer fehlt (Ziffern, steht auf der Wallbox)")
            if not new["token"]:
                raise Bad("API-Token fehlt")
        same = "address" if new["mode"] == "local" else "serial"
        if any(b is not u and b.entry["mode"] == new["mode"] and b.entry[same] == new[same] for b in self.units):
            raise Bad("Dieser Lader ist schon eingetragen")
        if q.get("anyway") is not True:
            try:
                Unit.make_box(new).status()
            except ChargerError as e:
                return {"ok": False, "error": str(e), "anyway": True}
        with self.lock:
            if u and u in self.units:
                u.other_charger(any(new[k] != u.entry[k] for k in ("mode", "serial", "address")))
                u.entry.update(new)
                u.reset()
            else:
                if len(self.units) >= MAX_CHARGERS:
                    raise Bad("Mehr als %d Lader gehen nicht" % MAX_CHARGERS)
                new["id"] = next(n for n in range(1, 99) if n not in [b.id for b in self.units])
                u = Unit(self, new)
                self.units = sorted(self.units + [u], key=lambda b: b.id)
                self.cfg["chargers"] = [b.entry for b in self.units]
            self.save()
        log("INFO", "Lader %d gespeichert (%s)" % (u.id, "Cloud" if new["mode"] == "cloud" else "lokales Netz"))
        if not u.thread:
            self.start_mqtt()                                # the list of chargers is part of the connection
        u.poll()
        self.start_units()
        u.wake.set()
        return {"id": u.id}

    def op_delete_charger(self, q):
        """with its access data and its history"""
        u = self.unit(q.get("id"))
        with self.lock:
            self.units = [b for b in self.units if b is not u]
            self.cfg["chargers"] = [b.entry for b in self.units]
            self.save()
            u.remove()
            self.save_history(True)
            self.balance()
        log("INFO", "Lader %d gelöscht" % u.id)
        self.start_mqtt()
        return {}

    def op_save_settings(self, q):
        def whole(k, low, high, name):
            v = parse_number(q.get(k), name)
            if not low <= v <= high or v != int(v):
                raise Bad("%s: %d bis %d" % (name, low, high))
            return int(v)
        with self.lock:
            new = {"interval": whole("interval", 5, 300, "Abfrage beim Laden"), "interval_idle": whole("interval_idle", 5, 900, "Abfrage ohne Auto"), "control": q.get("control") is True}
            self.cfg.update(new)
            if not new["control"]:
                for u in self.units:
                    u.pending = {}
            for u in self.units:
                u.next_poll = 0
                u.wake.set()
            self.save()
        return {}

    def op_save_transfer(self, q):
        port = parse_number(q.get("port"), "UDP-Port")
        if not 1 <= port <= 65535 or port != int(port):
            raise Bad("UDP-Port: 1 bis 65535")
        prefix = str(q.get("prefix") or "").strip().strip("/")
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}(/[A-Za-z0-9_\-]{1,40}){0,3}", prefix):
            raise Bad("MQTT-Thema: nur Buchstaben, Ziffern, - und _")
        ms = str(q.get("ms") or "1").strip()
        if not re.fullmatch(r"[A-Za-z0-9.\-]{1,100}", ms):
            raise Bad("Miniserver ungültig")
        new = {"mqtt": {"enabled": q.get("mqtt") is True, "prefix": prefix}, "udp": {"enabled": q.get("udp") is True, "ms": ms, "port": int(port)}}
        if new["udp"]["enabled"] and new["udp"] != self.cfg["udp"]:
            known = udp.known_ports(LBHOME, FOLDER)
            hit = udp.conflicts(known, new["udp"]["port"], udp.resolve(udp.target_host(LBHOME, ms)))
            if hit:
                raise Bad("UDP-Port %d benutzt schon: %s. Frei ist %d" % (new["udp"]["port"], hit[0]["source"], udp.suggest(known, 7074)))
        with self.lock:
            again = new["mqtt"] != self.cfg["mqtt"]
            self.cfg.update(new)
            self.save()
        if again:
            self.start_mqtt()
        self.publish_all()
        return {}

    def op_history(self, q):
        with self.lock:
            h = self.chosen(q).history if self.units else history.History()
            now = h.current()
            out = {"rows": ([now] if now else []) + h.rows[:-101:-1], "months": h.months(time.time())[1], "price": self.price()}
            if len(self.units) > 1:
                every = [(u, *u.history.months(time.time())) for u in self.units]
                out["all"] = {"months": history.total([m for _u, _this, m in every]), "chargers": [dict(this, id=u.id, title=u.title()) for u, this, _m in every]}
            return out

    def op_save_price(self, q):
        mode, topic = "mqtt" if q.get("mode") == "mqtt" else "fixed", str(q.get("topic") or "").strip().strip("/")
        ct = parse_number(q.get("ct") or 0, "Strompreis")
        if not 0 <= ct <= 200:
            raise Bad("Strompreis: 0 bis 200 Cent")
        if (topic or mode == "mqtt") and not re.fullmatch(r"[^\s+#$][^+#\x00-\x1f]{0,149}", topic):
            raise Bad("MQTT-Thema des Preises fehlt oder ist ungültig")
        if mode == "mqtt" and not self.cfg["mqtt"]["enabled"]:
            raise Bad("Schalte dafür zuerst unter „Loxone“ MQTT ein")
        with self.lock:
            self.cfg["price"] = {"mode": mode, "ct": float(ct), "topic": topic}
            self.mqtt_price = None
            self.save()
        self.start_mqtt()
        for _ in range(20):                                  # so that the page can show the price at once
            if mode != "mqtt" or self.mqtt_price or not self.running:
                break
            time.sleep(0.1)
        return {}

    def op_new_key(self, q):
        with self.lock:
            self.cfg["trigger_key"] = secrets.token_hex(12)
            self.save()
        return {}

    # ------------------------------------------------- page for the phone

    def op_app(self, q):
        """everything the phone page may do. It has no login, so it gets neither keys nor access data"""
        with self.lock:
            a = dict(self.cfg["app"])
        if not a["enabled"] or not a["key"] or not hmac.compare_digest(str(q.get("key") or "").encode(), a["key"].encode()):
            return {"ok": False, "gone": True, "error": "Dieser Link gilt nicht mehr"}
        if q.get("what") == "get":
            d = self.op_get(q)
            return dict({k: d[k] for k in ("now", "ready", "values", "error", "data_ts", "last_cmd", "max_amp", "text", "box", "price", "share", "box_id", "title")}, chargers=[{"id": b["id"], "title": b["title"]} for b in d["chargers"]], config={"control": self.cfg["control"] and a["control"]})
        if q.get("what") == "history":
            return self.op_history(q)
        if q.get("what") == "command":
            if not a["control"]:
                raise Bad("Dieser Link darf nur ansehen")
            return {"text": self.chosen(q).command(str(q.get("do") or ""), q.get("value", ""), "Handy")}
        raise Bad("Unbekannte Aktion")

    def op_save_app(self, q):
        with self.lock:
            a = self.cfg["app"]
            self.cfg["app"] = {"enabled": q.get("enabled") is True, "control": q.get("control") is True, "key": a["key"] or secrets.token_hex(16)}
            self.save()
        return {}

    def op_new_app_key(self, q):
        with self.lock:
            self.cfg["app"] = dict(self.cfg["app"], key=secrets.token_hex(16))
            self.save()
        return {}

    def op_app_qr(self, q):
        """QR code of the link as a picture; the link goes in by stdin, so it is not in the list of processes"""
        url = "%s/plugins/%s/app.php?k=%s" % (q.get("base") or "", FOLDER, self.cfg["app"]["key"])
        try:
            r = subprocess.run(["qrencode", "-t", "SVG", "-m", "2", "-o", "-"], input=url.encode(), capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return {"svg": ""}
        return {"svg": base64.b64encode(r.stdout).decode() if r.returncode == 0 else ""}

    def op_template(self, q):
        return {"xml": template(self.cfg, str(q.get("kind") or "udp"), str(q.get("base") or ""), self.chosen(q).id if self.units else 1)}

    # -------------------------------------------------------------- running

    def start_mqtt(self):
        if self.mqtt:
            self.mqtt.stop()
        self.mqtt = Mqtt(self.cfg["mqtt"]["prefix"], self.command, self.publish_all, self.cfg["price"]["topic"] if self.cfg["price"]["mode"] == "mqtt" else "", self.on_price,
                         [u.topic for u in self.units]) if self.cfg["mqtt"]["enabled"] else None
        if self.mqtt:
            self.mqtt.start()

    def publish_all(self):
        for u in self.units:
            u.publish(True)

    def start_units(self):
        for u in self.units:
            u.start()

    def serve(self):
        try:
            os.remove(SOCKET)
        except OSError:
            pass
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(SOCKET)
        os.chmod(SOCKET, 0o600)
        s.listen(16)

        def answer(c):
            with c:
                try:
                    c.settimeout(10)
                    with c.makefile("rb") as f:
                        q = json.loads(f.readline(64 * 1024))
                    c.settimeout(30)
                    c.sendall(json.dumps(self.handle(q if isinstance(q, dict) else {}), ensure_ascii=False).encode() + b"\n")
                except (OSError, ValueError):
                    pass
        while self.running:
            try:
                c = s.accept()[0]
            except OSError:
                time.sleep(0.5)
                continue
            threading.Thread(target=answer, args=(c,), daemon=True).start()

    def end(self, *a):
        self.running = False
        self.wake.set()

    def run(self):
        os.makedirs(RAMDIR, mode=0o700, exist_ok=True)
        log("INFO", "Dienst gestartet (Version %s)" % VERSION)
        for s in (signal.SIGTERM, signal.SIGINT):
            signal.signal(s, self.end)
        self.start_mqtt()
        threading.Thread(target=self.serve, daemon=True).start()
        self.start_units()
        while self.running:
            self.wake.clear()
            if all(time.time() - u.beat < STUCK_S for u in self.units):
                try:
                    with open(HEARTBEAT, "w") as f:
                        f.write(str(int(time.time())))
                except OSError as e:
                    log("ERROR", "Lebenszeichen nicht schreibbar: %s" % e)
            self.wake.wait(5)
        for u in self.units:
            u.wake.set()
        self.save_history(True)
        if self.mqtt:
            self.mqtt.stop()
        log("INFO", "Dienst beendet")


# ------------------------------------------------------------------ Loxone templates

def template(cfg, kind, base="", box=1):
    nr, sub, name = ("", "", "goe") if box == 1 else (" %d" % box, "%d/" % box, "goe%d" % box)
    q = lambda s: quoteattr(str(s), {'"': "&quot;"})  # noqa: E731
    x, note = ['<?xml version="1.0" encoding="utf-8"?>'], q("LoxBerry Plugin go-e Charger")
    if kind == "out":
        x.append('<VirtualOut Title="go-e Charger%s" Comment=%s Address=%s CmdInit="" CloseAfterSend="true" CmdSep="">' % (nr, note, q(base)))
        url = lambda do, v="": q("/plugins/%s/trigger.php?key=%s%s&do=%s%s" % (FOLDER, cfg["trigger_key"], "&box=%d" % box if box != 1 else "", do, "&value=" + v if v else ""))  # noqa: E731
        rows = [("Laden ein/aus", url("start"), url("stop"), False), ("Automatik der Wallbox", url("auto"), '""', False), ("Ladestrom A", url("amp", "<v>"), '""', True),
                ("Phasen (1, 3, 0 = automatisch)", url("phases", "<v>"), '""', True), ("Energielimit kWh (0 = aus)", url("limit", "<v.1>"), '""', True),
                ("Lademodus (3 Basic, 4 Eco, 5 Daily Trip)", url("logic", "<v>"), '""', True)]
        for title, on, off, analog in rows:
            x.append('\t<VirtualOutCmd Title=%s Comment="" CmdOnMethod="GET" CmdOn=%s CmdOnHTTP="" CmdOnPost="" CmdOffMethod="GET" CmdOff=%s CmdOffHTTP="" CmdOffPost="" Analog="%s" Repeat="0" RepeatRate="0"/>'
                     % (q(title), on, off, "true" if analog else "false"))
        return "\r\n".join(x + ["</VirtualOut>", ""])
    port, mqtt = cfg["udp"]["port"], kind == "mqtt"
    if mqtt:
        port = ((read_json(os.path.join(LBHOME, "config", "system", "mqttgateway.json"), {}) or {}).get("Main") or {}).get("udpport") or 11883
    x.append('<VirtualInUdp Title=%s Comment=%s Address="" Port=%s>' % (q("go-e Charger" + nr + (" MQTT" if mqtt else "")), note, q(port)))
    for key, title in LABELS.items():
        check = "MQTT:\\i%s/%s%s=\\i\\v" % (cfg["mqtt"]["prefix"], sub, key) if mqtt else "%s %s=\\v" % (name, key)
        x.append('\t<VirtualInUdpCmd Title=%s Comment="" Address="" Check=%s Signed="true" Analog="true" SourceValLow="0" DestValLow="0" SourceValHigh="100" DestValHigh="100" DefVal="0" MinVal="-2147483648" MaxVal="2147483647"/>' % (q("go-e%s %s" % (nr, title)), q(check)))
    return "\r\n".join(x + ["</VirtualInUdp>", ""])


if __name__ == "__main__":
    if sys.argv[1:] == ["daemon"]:
        Service().run()
    else:
        sys.exit("Aufruf: goe.py daemon")
