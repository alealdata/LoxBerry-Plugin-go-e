"""A simulated go-eCharger with the answers of the cloud and the local API, and a service in a temporary LoxBerry folder"""
import json
import os
import socket
import sys
import tempfile
import threading
import time
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

HOME = tempfile.mkdtemp(prefix="goe-test-")
os.environ["LBHOMEDIR"] = HOME
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import charger  # noqa: E402
import goe  # noqa: E402

TOKEN = "test-token-123"
socket.getfqdn = lambda *a: "localhost"                     # HTTPServer asks for the name of the computer, on Windows that takes a second


class Box:
    def __init__(self):
        self.data = {"car": 2, "alw": True, "err": 0, "modelStatus": 3, "frc": 2, "lmo": 3, "amp": 16, "ama": 16, "acu": 16, "psm": 2, "pnp": 3,
                     "nrg": [231, 230, 232, 1, 15.9, 15.8, 16.0, 3672, 3634, 3712, 0, 11018, 100, 100, 100, 0], "wh": 8432.5, "eto": 1234567, "dwo": None,
                     "tma": [31.5, 38.25], "var": 11, "adi": False, "cbl": 20, "fwv": "60.4", "fna": "Garage", "typ": "go-eCharger_Phoenix", "ocppe": True}
        self.code, self.reject, self.age, self.sets, self.auth, self.queries = 0, False, 0, [], [], []
        self.cloud = True
        box = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                u = urlsplit(self.path)
                box.auth.append(self.headers.get("Authorization"))
                q = dict(parse_qsl(u.query))
                box.queries.append((u.path, q))
                if box.code:
                    if box.code == 302:
                        self.send_response(302)
                        self.send_header("Location", "/stolen")
                        self.end_headers()
                        return None
                    return self.answer(box.code, {})
                if box.cloud and self.headers.get("Authorization") != "Bearer " + TOKEN:
                    return self.answer(403, {})
                if u.path == "/api/status":
                    return self.answer(200, {k: box.data[k] for k in q["filter"].split(",") if k in box.data})
                k, v = next(iter(q.items()))
                if box.reject:
                    return self.answer(422 if box.cloud else 200, {k: "not allowed"})
                box.data[k] = json.loads(v)
                box.sets.append((k, json.loads(v)))
                return self.answer(202 if box.cloud else 200, {k: True})

            def answer(self, code, d):
                b = json.dumps(d).encode()
                self.send_response(code)
                self.send_header("Last-Modified", formatdate(time.time() - box.age, usegmt=True))
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        charger.CLOUD = self.url + "%.0s"                       # the serial number is not part of the test address

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def service(**cfg):
    if os.path.exists(goe.HISTORY):
        os.remove(goe.HISTORY)
    goe.write_json(goe.CFG_FILE, dict({"serial": "012345", "token": TOKEN, "mqtt": {"enabled": False, "prefix": "goe"}}, **cfg))
    return goe.Service()
