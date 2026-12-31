"""HTTP API v2 of the go-eCharger, over the go-e cloud or in the own network. Standard library only.

Cloud:  https://<serial>.api.v3.go-e.io/api/status | /api/set   (Authorization: Bearer <token>)
Local:  http://<address>/api/status | /api/set                   (no login, must be allowed in the go-e app)
Documentation: https://github.com/goecharger/go-eCharger-API-v2 (cloudapi-en.md, http-en.md, API_KEYS_FIRMWARE)
"""
import email.utils
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

CLOUD = "https://%s.api.v3.go-e.io"
MAX_AGE_S = 60                  # the cloud answers 404 when its data are older
TIMEOUT_S = 12
KEYS = ("car", "alw", "err", "modelStatus", "frc", "lmo", "amp", "ama", "acu", "psm", "pnp", "nrg", "wh", "eto", "dwo", "tma", "var", "adi", "cbl", "fwv", "fna", "typ", "ocppe")

CAR = {0: "Unbekannt", 1: "Kein Auto", 2: "Lädt", 3: "Wartet auf das Auto", 4: "Angesteckt, lädt nicht", 5: "Fehler"}
ERR = {1: "Fehlerstrom (AC)", 2: "Fehlerstrom (DC)", 3: "Phasenfehler", 4: "Überspannung", 5: "Überstrom", 6: "Diode im Auto", 7: "Kabel nicht erkannt", 8: "Erdung", 9: "Schütz klebt", 10: "Schütz schaltet nicht",
       11: "Fehlerstromschutz, Ursache unbekannt", 12: "Unbekannter Fehler", 13: "Übertemperatur", 14: "Keine Verbindung im Gerät", 15: "Verriegelung klemmt offen", 16: "Verriegelung klemmt geschlossen"}
REASON = {0: "Keine Daten vom Laderegler", 1: "Zu heiß", 2: "Wartet auf Freigabe (RFID oder App)", 3: "Laden ist erzwungen", 4: "Laden ist gesperrt", 5: "Zeitplan sperrt", 6: "Energielimit erreicht", 7: "Günstiger Strompreis",
          8: "Testladung", 9: "Zeit bis zur Abfahrt ist knapp", 10: "Geplante Ladung", 11: "Geplante Ladung, Uhrzeit fehlt", 12: "PV-Überschuss", 13: "Normalbetrieb", 14: "Zeitplan erlaubt", 15: "Normalbetrieb",
          16: "Strompreis zu hoch", 17: "Strompreis zu hoch", 18: "Wartet auf die geplante Ladung", 19: "Hält das Auto wach", 20: "Pause ist nicht erlaubt", 22: "Simuliert Abstecken", 23: "Schaltet die Phasen um", 24: "Mindestpause",
          26: "Fehler", 27: "Lastmanagement sperrt", 28: "Der Betreiber (OCPP) gibt nicht frei", 29: "Wartet nach Verbindungsabbruch", 30: "Adapter sperrt", 31: "Netzfrequenz zu niedrig", 32: "Schieflast", 33: "Speicher entlädt für das Auto",
          34: "Netzüberwachung", 35: "Verbindung zum Betreiber (OCPP) fehlt"}


class ChargerError(Exception):
    """text for the user; retry: may work a moment later"""
    retry = True


class Refused(ChargerError):
    pass


class NoData(ChargerError):
    pass


class Rejected(ChargerError):
    retry = False


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """a redirect would carry the token to another host"""
    def redirect_request(self, *a, **k):
        return None


def clean_serial(text):
    s = re.sub(r"\s", "", str(text or ""))
    return s.zfill(6) if re.fullmatch(r"[0-9]{1,10}", s) else ""


def clean_address(text):
    """host or IPv4 address, optionally with a port"""
    s = re.sub(r"^http://", "", str(text or "").strip()).rstrip("/")
    return s if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]{0,99}(:[0-9]{1,5})?", s) else ""


class Charger:
    def __init__(self, mode, serial="", token="", address="", version="0"):
        self.cloud = mode != "local"
        self.base = CLOUD % serial if self.cloud else "http://" + address
        self.token = token if self.cloud else ""
        self.agent = "LoxBerry-Plugin-go-e/" + version
        self.opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))

    def request(self, path):
        """-> (HTTP status, headers, body)"""
        head = {"User-Agent": self.agent, "Accept": "application/json"}
        if self.token:
            head["Authorization"] = "Bearer " + self.token
        try:
            with self.opener.open(urllib.request.Request(self.base + path, headers=head), timeout=TIMEOUT_S) as r:
                return r.status, r.headers, r.read(1024 * 1024)
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.headers, e.read(4096)
        except (urllib.error.URLError, socket.timeout, OSError, ValueError) as e:
            why = getattr(e, "reason", e)
            if isinstance(why, ssl.SSLCertVerificationError):
                raise ChargerError("Das Zertifikat der go-e-Cloud ist ungültig. Stimmt die Uhrzeit des LoxBerry?") from None
            if isinstance(why, (socket.timeout, TimeoutError)):
                raise ChargerError("Die %s antwortet nicht" % self.name()) from None
            raise ChargerError("Die %s ist nicht erreichbar" % self.name()) from None

    def name(self):
        return "go-e-Cloud" if self.cloud else "Wallbox"

    def check(self, code):
        if code in (200, 202):
            return
        if code in (401, 403):
            raise Refused("Die go-e-Cloud lehnt ab: Token oder Seriennummer falsch, Cloud-API nicht eingeschaltet oder Wallbox offline" if self.cloud else "Die Wallbox lehnt ab: Die lokale HTTP-API v2 ist nicht erlaubt")
        if code == 404:
            raise NoData("Der Zugang stimmt, aber die Wallbox liefert der Cloud gerade keine Daten" if self.cloud else "Die lokale HTTP-API v2 ist nicht eingeschaltet")
        if code == 422:
            raise Rejected("Die Wallbox nimmt diesen Wert nicht an")
        raise ChargerError("Die %s meldet Fehler %d" % (self.name(), code))

    def status(self):
        """-> (values by API key, time of the data)"""
        q = "filter=" + ",".join(KEYS) + ("&age=%d" % MAX_AGE_S if self.cloud else "")
        code, head, body = self.request("/api/status?" + q)
        self.check(code)
        try:
            d = json.loads(body)
        except ValueError:
            d = None
        if not isinstance(d, dict) or not any(k in d for k in KEYS):
            raise ChargerError("Die Antwort der %s ist unverständlich" % self.name())
        now, ts = time.time(), None
        try:
            ts = email.utils.parsedate_to_datetime(head.get("Last-Modified") or "").timestamp()
        except (TypeError, ValueError):
            pass
        return d, min(ts, now) if ts else now

    def set(self, key, value):
        code, _head, body = self.request("/api/set?%s=%s" % (key, urllib.parse.quote(json.dumps(value), safe="")))
        self.check(code)
        try:
            d = json.loads(body)
        except ValueError:
            return
        if isinstance(d, dict) and key in d and d[key] is not True:
            raise Rejected("Die Wallbox nimmt diesen Wert nicht an (%s)" % str(d[key])[:100])


# ------------------------------------------------------------------ values

def number(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None


def values(raw):
    """what Loxone gets, numbers only. A key the charger does not send is left out"""
    out = {}

    def put(name, v, digits=0, factor=1.0):
        v = number(v)
        if v is not None:
            out[name] = round(v * factor, digits) if digits else int(round(v * factor))
    if "car" in raw:
        car = number(raw["car"])
        car = 5 if car is None else int(car)                 # null: internal error
        out.update(car=car, connected=int(car in (2, 3, 4)), charging=int(car == 2))
    if isinstance(raw.get("alw"), bool):
        out["allowed"] = int(raw["alw"])
    nrg = raw.get("nrg")
    if isinstance(nrg, list) and len(nrg) >= 12:             # U L1-L3,N | I L1-L3 | P L1-L3,N,total | power factor
        for i in (1, 2, 3):
            put("voltage_l%d" % i, nrg[i - 1])
            put("current_l%d" % i, nrg[i + 3], 1)
            put("power_l%d" % i, nrg[i + 6], 3, 0.001)
        put("power", nrg[11], 3, 0.001)
        out["phases"] = sum(1 for i in (4, 5, 6) if (number(nrg[i]) or 0) > 1)
    put("session_kwh", raw.get("wh"), 2, 0.001)
    put("total_kwh", raw.get("eto"), 1, 0.001)
    put("amp", raw.get("amp"))
    put("amp_max", raw.get("ama"))
    if "acu" in raw:
        put("amp_allowed", raw["acu"] or 0)                  # null: nothing allowed
    put("mode", raw.get("frc"))
    put("phase_mode", raw.get("psm"))
    put("logic", raw.get("lmo"))
    if "dwo" in raw:
        put("limit_kwh", raw["dwo"] or 0, 2, 0.001)
    temps = [t for t in raw["tma"] if number(t) is not None] if isinstance(raw.get("tma"), list) else []
    if temps:
        put("temperature", max(temps), 1)
    if "err" in raw:
        put("error", raw["err"] if raw["err"] is not None else 12)
    put("reason", raw.get("modelStatus"))
    return out


def max_amp(raw):
    """the highest current that this charger can be asked for"""
    top = 16 if number(raw.get("var")) == 11 or raw.get("adi") is True else 32
    ama = number(raw.get("ama"))
    return int(min(top, ama)) if ama and ama >= 6 else top
