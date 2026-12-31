#!/usr/bin/env python3
"""Builds docs/index.html (the real web page of the plugin with an invented charger) and docs/energie-ag.html.

    python demo/make_demo.py

No network, no data of a real charger: demo/demo.js plays the service.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "bin"))
import charger  # noqa: E402
import goe  # noqa: E402


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def fill(text, **parts):
    for k, v in parts.items():
        mark = "{{%s}}" % k
        assert mark in text, k
        text = text.replace(mark, v)
    assert "{{" not in re.sub(r"\$\{\{", "", text.split("<script>")[0])
    return text


icons = dict(re.findall(r"'(\w+)' => '(<path.*?)',\n", read("webfrontend", "htmlauth", "tabs.php")))
names = dict(re.findall(r"'(\w+)' => '(\w+)'", re.search(r"\$tabs = array\((.*?)\);", read("webfrontend", "htmlauth", "index.php")).group(1)))
nav = "".join('<a class="ge-tab%s" data-tab="%s" href="#"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">%s</svg>%s</a>' % (" on" * (k == "overview"), k, icons[k], n) for k, n in names.items())
css, js = read("webfrontend", "html", "ui.css"), read("webfrontend", "html", "ui.js")
assert "</script" not in js
data = json.dumps({"labels": goe.LABELS, "reason": charger.REASON, "car": charger.CAR, "version": goe.VERSION, "max": goe.MAX_CHARGERS}, ensure_ascii=False)
os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
for name, page in (("index.html", fill(read("demo", "index.html"), CSS=css, NAV=nav, VERSION=goe.VERSION, DATA=data, DEMO=read("demo", "demo.js"), UI=js)),
                   ("energie-ag.html", fill(read("demo", "energie-ag.html"), CSS=css))):
    with open(os.path.join(ROOT, "docs", name), "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    print(name, len(page))
