"""Shows the web page with the real service and a simulated charger: python tests/ui_server.py [port]   (token "test-token-123")"""
import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import fake
from fake import goe

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WEB = os.path.join(ROOT, "webfrontend", "htmlauth")
PUBLIC = os.path.join(ROOT, "webfrontend", "html")
PHONE = "/plugins/goe/app.php"
fake.Box()
S = fake.service(serial="", token="") if "empty" in sys.argv else fake.service()


def work():
    while True:
        S.wake.clear()
        S.wake.wait(S.step())


threading.Thread(target=work, daemon=True).start()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, b, kind):
        b = b.encode() if isinstance(b, str) else b
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ("/", "/index.php", PHONE):
            tab = q.get("tab", "overview")
            with open(os.path.join(ROOT, "templates", "de", "help.html"), encoding="utf-8") as f:
                body = "<h1 class=ge-lead>Hilfe</h1>" + f.read() if tab == "help" else "Lade …"
            with open(os.path.join(WEB, "tabs.php"), encoding="utf-8") as f:
                icons = dict(re.findall(r"'(\w+)' => '(<path.*?)',\n", f.read()))
            names = {"overview": "Ladegerät", "history": "Verlauf", "info": "Info", "loxone": "Loxone", "settings": "Einstellungen"}
            nav = "".join("<a class='ge-tab%s' data-tab='%s' href='index.php?tab=%s'><svg viewBox='0 0 24 24' fill=currentColor>%s</svg>%s</a>" % (" on" * (t == tab), t, t, icons[t], n) for t, n in names.items() if u.path != PHONE or t in ("overview", "history", "info"))
            if u.path == PHONE:
                return self.send("<!doctype html><html lang=de><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Wallbox</title><link rel=stylesheet href=ui.css><body class=ge-phone><div id=ge-app><main id=ge-root>Lade …</main>"
                                 "<nav class=ge-tabs>%s</nav></div><div id=ge-toast role=status></div><script>let TAB='overview';const APPKEY=%s,MINISERVERS={};</script><script src=ui.js></script>" % (nav, json.dumps(q.get("k", ""))), "text/html")
            return self.send("<!doctype html><html lang=de><meta charset=utf-8><meta name=viewport content='width=device-width'><title>go-e</title><link rel=stylesheet href=ui.css><div id=ge-app><div id=ge-root>%s</div><nav class=ge-tabs>%s</nav></div>"
                             "<div id=ge-toast role=status></div><script>const TAB=%s;const FOLDER='goe',MINISERVERS={'1':'Haus'};</script><script src=ui.js></script>" % (body, nav, json.dumps(tab)), "text/html")
        if u.path == "/ajax.php":
            return self.send(S.handle(dict(q, base="http://192.0.2.1"))["xml"], "application/xml")
        f = os.path.join(PUBLIC, os.path.basename(u.path))
        if not os.path.isfile(f):
            return self.send_error(404)
        with open(f, "rb") as x:
            self.send(x.read(), {".css": "text/css", ".js": "application/javascript"}.get(os.path.splitext(f)[1], "text/html"))

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith("/api.php"):
            r = S.handle(dict(q, action="app"))
        elif q["action"] == "log":
            with open(goe.LOG_FILE, encoding="utf-8") as f:
                r = {"ok": True, "log": f.read()}
        else:
            r = dict(S.handle(q), base="http://127.0.0.1:%d" % port) if q["action"] == "get" else S.handle(q)
        self.send(json.dumps(r), "application/json")


port = int(next((a for a in sys.argv[1:] if a.isdigit()), "8794"))
print("http://127.0.0.1:%d" % port, flush=True)
ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
