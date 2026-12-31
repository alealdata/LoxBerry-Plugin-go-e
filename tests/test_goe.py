import json
import os
import socket
import time
import unittest
import xml.dom.minidom
from unittest import mock

import fake
from fake import TOKEN, charger, goe


class Base(unittest.TestCase):
    def setUp(self):
        self.box = fake.Box()
        self.s = fake.service()
        self.u = self.s.units[0]

    def tearDown(self):
        self.box.close()

    def ask(self, action, **q):
        return self.s.handle(dict(q, action=action))


class Reading(Base):
    def test_values(self):
        self.u.poll()
        v = self.u.values()
        want = {"online": 1, "car": 2, "connected": 1, "charging": 1, "allowed": 1, "power": 11.018, "power_l1": 3.672, "current_l2": 15.8, "voltage_l3": 232, "phases": 3, "session_kwh": 8.43,
                "total_kwh": 1234.6, "amp": 16, "amp_allowed": 16, "mode": 2, "phase_mode": 2, "limit_kwh": 0, "temperature": 38.2, "error": 0, "reason": 3, "cmd_failed": 0}
        self.assertEqual({k: v.get(k) for k in want}, want)
        self.assertLessEqual(set(v), set(goe.LABELS))
        self.assertEqual(set(goe.LABELS) - set(v), set())

    def test_nulls_and_missing(self):
        v = charger.values({"car": None, "err": None, "acu": None, "nrg": [None] * 16, "tma": None, "dwo": 5000.0, "amp": "x"})
        self.assertEqual((v["car"], v["error"], v["amp_allowed"], v["limit_kwh"]), (5, 12, 0, 5))
        self.assertNotIn("amp", v)
        self.assertNotIn("power", v)
        self.assertEqual(charger.values({}), {})

    def test_token_only_in_header(self):
        self.u.poll()
        self.assertEqual(self.box.auth, ["Bearer " + TOKEN])
        self.assertNotIn(TOKEN, json.dumps(self.box.queries))

    def test_redirect_is_not_followed(self):
        self.box.code = 302
        self.u.poll()
        self.assertEqual(len(self.box.auth), 1)
        self.assertIn("302", self.u.error)

    def test_errors_back_off_and_recover(self):
        for code, text in ((403, "lehnt ab"), (404, "keine Daten"), (500, "Fehler 500")):
            self.box.code = code
            self.u.poll()
            self.assertIn(text, self.u.error)
        for _ in range(8):
            self.u.poll()
        self.assertGreater(self.u.next_poll - time.time(), 100)
        self.assertEqual(self.u.values(), {"online": 0, "cmd_failed": 0, "session_eur": 0, "month_kwh": 0, "month_eur": 0})
        self.box.code = 0
        self.u.poll()
        self.assertEqual((self.u.error, self.u.values()["online"]), ("", 1))

    def test_offline_keeps_values(self):
        self.u.poll()
        self.u.ok_ts -= 1000
        self.u.data_ts -= 1000
        v = self.u.values()
        self.assertEqual((v["online"], v["power"]), (0, 11.018))
        self.assertGreaterEqual(v["age"], 1000)

    def test_online_with_slow_polling(self):
        self.s.cfg["interval_idle"] = 900
        self.u.poll()
        self.u.ok_ts -= 950
        self.assertEqual(self.u.values()["online"], 1)

    def test_intervals(self):
        self.u.poll()
        self.assertAlmostEqual(self.u.next_poll - time.time(), 15, delta=1)
        self.box.data["car"] = 1
        self.u.poll()
        self.assertAlmostEqual(self.u.next_poll - time.time(), 60, delta=1)

    def test_age_from_the_cloud(self):
        self.box.age = 40
        self.u.poll()
        self.assertAlmostEqual(self.u.values()["age"], 40, delta=2)

    def test_local(self):
        self.box.cloud = False
        self.assertTrue(self.ask("save_charger", id=1, mode="local", address=self.box.url)["ok"])
        self.assertEqual(self.u.values()["car"], 2)
        self.assertIsNone(self.box.auth[-1])                 # the token never goes to a local address
        self.assertNotIn("age", self.box.queries[-1][1])
        self.box.reject = True
        self.u.command("amp", 10, "x")
        self.u.send_pending()
        self.assertEqual(self.u.last_cmd["state"], "failed")


class Commands(Base):
    def setUp(self):
        super().setUp()
        self.u.poll()

    def test_all(self):
        for do, v, want in (("stop", "", ("frc", 1)), ("amp", "10,9", ("amp", 10)), ("phases", "1", ("psm", 1)), ("limit", "12.5", ("dwo", 12500)), ("logic", "4", ("lmo", 4))):
            self.u.command(do, v, "x")
            self.u.send_pending()
            self.assertEqual(self.box.sets[-1], want)
        self.u.poll()
        v = self.u.values()
        self.assertEqual((v["mode"], v["amp"], v["phase_mode"], v["limit_kwh"], v["logic"]), (1, 10, 1, 12.5, 4))

    def test_limit_off_is_null(self):
        self.box.data["dwo"] = 9000
        self.u.poll()
        self.u.command("limit", "0", "x")
        self.u.send_pending()
        self.assertEqual(self.box.sets, [("dwo", None)])

    def test_bounds(self):
        self.assertEqual(goe.parse_command("amp", "32", {"var": 11})[1], 16)
        self.assertEqual(goe.parse_command("amp", "32", {"var": 22})[1], 32)
        self.assertEqual(goe.parse_command("amp", "32", {"var": 22, "ama": 20})[1], 20)
        self.assertEqual(goe.parse_command("amp", "32", {"var": 22, "adi": True})[1], 16)
        for do, v in (("amp", "5"), ("amp", ""), ("amp", "nan"), ("amp", "inf"), ("phases", "2"), ("limit", "-1"), ("limit", "999"), ("logic", "6"), ("logic", ""), ("cak", "1"), ("", "")):
            with self.assertRaises(goe.Bad, msg=(do, v)):
                goe.parse_command(do, v, {})

    def test_newest_counts_and_gap(self):
        for a in (10, 11, 12):
            self.u.command("amp", a, "x")
        self.u.send_pending()
        self.assertEqual(self.box.sets, [("amp", 12)])
        self.u.command("amp", 8, "x")
        wait = self.u.send_pending()
        self.assertEqual(len(self.box.sets), 1)
        self.assertTrue(3 < wait <= 5)

    def test_same_value_is_not_sent(self):
        self.assertIn("schon", self.u.command("amp", 16, "x"))
        self.assertEqual(self.u.pending, {})

    def test_back_to_the_old_value(self):
        """the status of the cloud still shows 16 A although 10 A were just sent: 16 A must be sent again"""
        self.u.command("amp", 10, "x")
        self.u.send_pending()
        self.box.data["amp"] = 16
        self.u.poll()
        self.u.command("amp", 16, "x")
        self.assertIn("amp", self.u.pending)

    def test_stop_goes_first(self):
        self.u.command("amp", 10, "x")
        self.u.command("stop", "", "x")
        self.u.send_pending()
        self.assertEqual([k for k, _ in self.box.sets], ["frc", "amp"])

    def test_retry_then_give_up(self):
        self.box.code = 404
        self.u.command("stop", "", "x")
        self.u.send_pending()
        self.assertEqual(self.u.last_cmd["state"], "waiting")
        p = self.u.pending["frc"]
        p["next"] = 0
        self.box.code = 0
        self.u.send_pending()
        self.assertEqual((self.box.sets, self.u.last_cmd["state"]), ([("frc", 1)], "sent"))
        self.box.code = 404
        self.u.command("auto", "", "x")
        self.u.pending["frc"].update(next=0, ts=time.time() - 200)
        self.u.last_cmd["ts"] = self.u.pending["frc"]["ts"]
        self.u.send_pending()
        self.assertEqual((self.u.pending, self.u.values()["cmd_failed"]), ({}, 1))

    def test_rejected_is_not_repeated(self):
        self.box.reject = True
        self.u.command("phases", 1, "x")
        self.u.send_pending()
        self.assertEqual((self.u.pending, self.u.last_cmd["state"]), ({}, "failed"))

    def test_control_off(self):
        self.assertTrue(self.ask("save_settings", interval="10", interval_idle="60", control=False)["ok"])
        self.assertFalse(self.ask("command", do="stop")["ok"])
        self.assertFalse(self.ask("trigger", key=self.s.cfg["trigger_key"], do="stop")["ok"])

    def test_trigger_key(self):
        self.assertEqual(self.ask("trigger", key="falsch", do="stop")["error"], "Schlüssel falsch")
        self.assertFalse(self.ask("trigger", key="", do="stop")["ok"])
        self.assertTrue(self.ask("trigger", key=self.s.cfg["trigger_key"], do="stop")["ok"])

    def test_mqtt_messages(self):
        got = []
        m = goe.Mqtt("goe", lambda *a: got.append(a), None)

        def msg(topic, payload, retain=False):
            m._on_message(None, None, type("M", (), {"topic": topic, "payload": payload, "retain": retain}))
        msg("goe/cmd/amp", b"10")
        msg("goe/cmd/start", b"0")
        msg("goe/cmd/start", b"1", True)
        msg("goe/cmd/stop", b"1")
        msg("goe/2/cmd/amp", b"8")
        self.assertEqual(got, [("1", "amp", "10", "MQTT"), ("1", "stop", "1", "MQTT"), ("2", "amp", "8", "MQTT")])


class Phone(Base):
    def app(self, what="get", key=None, **q):
        return self.ask("app", key=self.s.cfg["app"]["key"] if key is None else key, what=what, **q)

    def test_closed_until_switched_on(self):
        for key in ("", None, "x", self.s.cfg["trigger_key"]):
            self.assertEqual(self.app(key=key).get("gone"), True)

    def test_page(self):
        self.u.poll()
        self.ask("save_app", enabled=True, control=True)
        self.assertEqual(goe.load_config()["app"], self.s.cfg["app"])
        self.assertTrue(self.app(key="falsch")["gone"])
        self.assertTrue(self.app(key="")["gone"])
        d = self.app()
        self.assertEqual((d["ok"], d["values"]["car"], d["config"]), (True, 2, {"control": True}))
        text = json.dumps(d)
        for secret in (TOKEN, self.s.cfg["trigger_key"], self.s.cfg["app"]["key"], "012345"):
            self.assertNotIn(secret, text)
        self.assertTrue(self.app("command", do="stop")["ok"])
        self.u.send_pending()
        self.assertEqual((self.box.sets, self.u.last_cmd["source"]), ([("frc", 1)], "Handy"))
        for what in ("save_settings", "save_charger", "delete_charger", "new_key", "template", ""):
            self.assertFalse(self.app(what)["ok"])

    def test_view_only_and_new_link(self):
        self.u.poll()
        self.ask("save_app", enabled=True, control=False)
        self.assertFalse(self.app("command", do="stop")["ok"])
        self.assertEqual((self.app()["config"]["control"], self.u.pending), (False, {}))
        old = self.s.cfg["app"]["key"]
        self.ask("new_app_key")
        self.assertTrue(self.app(key=old)["gone"])
        self.assertTrue(self.app()["ok"])
        self.ask("save_app", enabled=False, control=True)
        self.assertTrue(self.app()["gone"])

    def test_control_switched_off_for_everybody(self):
        self.u.poll()
        self.ask("save_app", enabled=True, control=True)
        self.s.cfg["control"] = False
        self.assertFalse(self.app()["config"]["control"])
        self.assertFalse(self.app("command", do="stop")["ok"])

    def test_qr_without_program(self):
        self.assertIn("svg", self.ask("app_qr", base="http://192.0.2.1"))


class Charges(Base):
    """goe.time is moved by hand: every poll is one step later"""
    def setUp(self):
        super().setUp()
        self.now = time.mktime((2026, 12, 10, 20, 0, 0, 0, 0, -1))
        clock = lambda: self.now  # noqa: E731
        p = mock.patch.object(goe.time, "time", clock)
        p.start()
        self.addCleanup(p.stop)
        self.s.cfg["price"]["ct"] = 20.0

    def go(self, car, wh, later=60, **k):
        self.now += later
        self.box.data.update({"car": car, "wh": wh, "frc": 0, "modelStatus": 15, "alw": True}, **k)
        self.u.poll()
        return self.u.values()

    def test_one_charge(self):
        self.go(1, 5000)                                      # the counter still shows the charge before
        self.go(3, 5000)
        self.go(2, 0)
        v = self.go(2, 6000, 600)
        self.assertEqual((v["session_eur"], v["month_kwh"], v["month_eur"]), (1.2, 6, 1.2))
        self.s.cfg["price"]["ct"] = 40.0                      # only for the energy from now on
        self.go(2, 10000, 600)
        self.go(4, 10000)
        self.go(4, 10000, 730)
        self.go(1, 10000)
        r = self.ask("history")["rows"]
        self.assertEqual([(x["kwh"], x["eur"], x["secs"], x["late"]) for x in r], [(10, 2.8, 1260, False)])
        self.assertEqual(goe.Service().units[0].history.rows, r)

    def test_restart_and_late_start(self):
        self.go(2, 3000)
        self.go(2, 4000)
        self.s.save_history(True)
        self.s = goe.Service()
        self.u = self.s.units[0]
        self.assertEqual(self.u.history.open["wh"], 4000)
        self.s.cfg["price"]["ct"] = 40.0                      # the energy before the restart keeps its price
        self.go(2, 5000)
        self.go(1, 5500)
        r = self.u.history.rows
        self.assertEqual([(x["kwh"], x["eur"], x["late"]) for x in r], [(5.5, 1.4, True)])

    def test_next_car_seen_late_and_tiny_charge(self):
        self.go(1, 0)
        self.go(2, 5000)
        self.go(2, 700)
        self.go(1, 700)
        self.assertEqual([x["kwh"] for x in self.u.history.rows], [5, 0.7])
        self.go(3, 0)
        self.go(1, 50)
        self.assertEqual(len(self.u.history.rows), 2)

    def test_without_price_and_months(self):
        self.s.cfg["price"]["ct"] = 0.0
        self.go(1, 0)
        self.go(2, 5000)
        self.go(1, 5000)
        self.assertIsNone(self.u.history.rows[0]["eur"])
        self.s.cfg["price"]["ct"] = 20.0
        self.go(2, 1000, 30 * 86400)
        self.go(1, 1000)
        self.assertEqual([(m["month"], m["n"], m["kwh"], m["eur"]) for m in self.ask("history")["months"]], [("2027-01", 1, 1, 0.2), ("2026-12", 1, 5, None)])

    def test_running_charge_spares_the_card(self):
        self.go(1, 0)
        self.go(2, 1000)
        with mock.patch.object(goe, "write_json") as w:
            for i in range(9):
                self.go(2, 2000 + i)
            self.assertEqual(w.call_count, 0)
            self.go(2, 3000, 120)
            self.assertEqual(w.call_count, 1)

    def test_other_charger_and_broken_file(self):
        self.go(1, 0)
        self.go(2, 5000)
        self.ask("save_charger", id=1, serial="777", anyway=True)
        self.assertEqual((self.u.history.rows[0]["kwh"], self.u.history.free_wh), (5, None))
        self.assertEqual(goe.Service().units[0].history.rows[0]["kwh"], 5)
        for d in (None, [], {"rows": [1, {}], "open": {"start": 1}}, {"rows": None}):
            h = goe.history.History(d)
            self.assertEqual((h.rows, h.open), ([], None))

    def test_price_from_mqtt(self):
        self.s.cfg["price"] = {"mode": "mqtt", "ct": 30.0, "topic": "x/ct"}
        self.assertEqual(self.s.price(), 30)
        for text in ("20.9", "nichts", "99999"):
            self.s.on_price(text)
        self.assertEqual(self.s.price(), 20.9)
        self.now += 27 * 3600
        self.assertEqual(self.s.price(), 30)

    def test_save(self):
        self.assertFalse(self.ask("save_price", mode="mqtt", ct="", topic="a/b")["ok"])       # MQTT is off
        self.assertTrue(self.ask("save_price", mode="fixed", ct="27,5", topic="")["ok"])
        self.assertEqual(goe.load_config()["price"], {"mode": "fixed", "ct": 27.5, "topic": ""})
        self.s.cfg["mqtt"]["enabled"] = True
        for topic in ("", "a/#", "+/b", "$SYS/x"):
            self.assertFalse(self.ask("save_price", mode="mqtt", ct="1", topic=topic)["ok"])
        self.assertFalse(self.ask("save_price", mode="fixed", ct="-1")["ok"])
        self.ask("save_app", enabled=True, control=False)
        for what in ("get", "history"):
            d = self.ask("app", key=self.s.cfg["app"]["key"], what=what)
            self.assertTrue(d["ok"])


class Several(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, self.s, "running", False)
        self.s.start_units = lambda: None                     # no threads: every step by hand

    def add(self, **q):
        return self.ask("save_charger", **dict({"serial": "222", "token": TOKEN, "name": "Carport"}, **q))

    def test_old_config(self):
        """0.4 had one charger at the top level"""
        self.assertEqual([(u.id, u.entry["serial"], u.entry["token"]) for u in self.s.units], [(1, "012345", TOKEN)])
        self.s.save()
        raw = goe.read_json(goe.CFG_FILE)
        self.assertEqual((raw["chargers"][0]["serial"], "serial" in raw), ("012345", False))
        goe.write_json(goe.CFG_FILE, {"trigger_key": "x", "chargers": [5, {"id": "1"}, {"id": 3, "serial": 7, "mode": "x"}]})
        self.assertEqual(goe.load_config()["chargers"], [{"id": 3, "name": "", "mode": "cloud", "serial": "", "token": "", "address": ""}])
        goe.write_json(goe.CFG_FILE, {"trigger_key": "x"})
        self.assertEqual(goe.Service().units, [])

    def test_old_history(self):
        row = {"start": 1796929320, "end": 1796931430, "kwh": 10.0, "eur": 2.8, "secs": 1260, "late": False}
        goe.write_json(goe.HISTORY, {"rows": [row], "open": None})
        s = goe.Service()
        self.assertEqual(s.units[0].history.rows, [row])
        s.save_history(True)
        self.assertEqual(goe.Service().units[0].history.rows, [row])

    def test_add_and_delete(self):
        self.assertEqual(self.add()["id"], 2)
        self.assertIn("schon", self.add()["error"])
        self.assertFalse(self.add(serial="333", token="")["ok"])
        d = self.ask("get", box=2)
        self.assertEqual((d["box_id"], d["title"], [c["title"] for c in d["chargers"]], d["values"]["car"]), (2, "Carport", ["Wallbox", "Carport"], 2))
        self.assertNotIn(TOKEN, json.dumps(d))
        self.assertTrue(self.ask("delete_charger", id=1)["ok"])
        self.assertEqual([u.id for u in goe.Service().units], [2])
        self.assertEqual(self.ask("get", box=1)["box_id"], 2)
        self.assertFalse(self.ask("delete_charger", id=1)["ok"])
        self.assertEqual(self.add(serial="444")["id"], 1)       # the free number is used again
        self.ask("delete_charger", id=1)
        self.ask("delete_charger", id=2)
        d = self.ask("get")
        self.assertEqual((d["ready"], d["chargers"], d["values"], self.ask("history")["rows"]), (False, [], {}, []))
        for i in range(goe.MAX_CHARGERS):
            self.assertTrue(self.add(serial=str(500 + i))["ok"])
        self.assertFalse(self.add(serial="999")["ok"])

    def test_commands_reach_the_right_one(self):
        self.add()
        one, two = self.s.units
        self.box.data["amp"] = 16
        for u in (one, two):
            u.poll()
        key = self.s.cfg["trigger_key"]
        self.ask("trigger", key=key, do="amp", value="10", box="2")
        self.assertEqual((list(one.pending), list(two.pending)), ([], ["amp"]))
        self.ask("trigger", key=key, do="amp", value="9")
        self.assertEqual(one.pending["amp"]["value"], 9)
        self.s.command("2", "stop", "1", "MQTT")
        self.assertIn("frc", two.pending)
        self.assertFalse(self.ask("trigger", key=key, do="stop", box="7")["ok"])
        self.ask("delete_charger", id=1)
        self.assertFalse(self.ask("trigger", key=key, do="stop")["ok"])        # meant the deleted one, must not stop another
        self.ask("save_app", enabled=True, control=True)
        d = self.ask("app", key=self.s.cfg["app"]["key"], what="get", box="2")
        self.assertEqual(d["chargers"], [{"id": 2, "title": "Carport"}])
        self.assertNotIn("000222", json.dumps(d))

    def test_values_and_history_apart(self):
        sent, gone = {}, []
        self.s.mqtt = type("M", (), {"publish": lambda _s, k, v: sent.__setitem__(k, v), "clear": lambda _s, keys: gone.extend(keys), "stop": lambda _s: None, "will": ["", "2/"]})()
        self.s.start_mqtt = lambda: None
        self.add()
        self.s.units[0].poll()
        self.assertEqual((sent["power"], sent["2/power"]), (11.018, 11.018))
        self.box.data["wh"] += 1000
        self.s.units[1].poll()
        self.assertEqual([round(u.history.open["wh"]) for u in self.s.units], [8432, 9432])
        self.assertEqual(self.ask("history", box=2)["rows"][0]["kwh"], 9.43)
        self.ask("delete_charger", id=2)
        self.assertEqual((sent["2/online"], sent["online"]), (0, 1))
        self.assertIn("2/power", gone)
        self.assertEqual(self.s.mqtt.will, [""])
        self.assertEqual(list(goe.read_json(goe.HISTORY)["chargers"]), ["1"])

    def test_dead_charger_does_not_stop_the_other(self):
        self.add()
        del self.s.start_units
        self.s.units[0].step = lambda: time.sleep(3) or 1
        self.s.units[1].next_poll = 0
        n = self.s.units[1].ok_ts
        self.s.start_units()
        end = time.time() + 2
        while self.s.units[1].ok_ts == n and time.time() < end:
            time.sleep(0.02)
        self.assertGreater(self.s.units[1].ok_ts, n)
        self.s.running = False

    def test_templates(self):
        self.add()
        for kind, want in (("udp", "goe2 power=\\v"), ("mqtt", "\\igoe/2/power=\\i"), ("out", "&amp;box=2&amp;do=start")):
            xml_ = self.ask("template", kind=kind, base="http://192.0.2.1", box=2)["xml"]
            xml.dom.minidom.parseString(xml_.encode())
            self.assertIn(want, xml_)
            self.assertNotIn("box=", self.ask("template", kind=kind, base="http://192.0.2.1", box=1)["xml"])


class Limit(Base):
    """two chargers of their own, 20 A together"""
    def setUp(self):
        super().setUp()
        self.now = time.time()
        p = mock.patch("time.time", lambda: self.now)
        p.start()
        self.addCleanup(p.stop)
        self.boxes = [self.box, fake.Box()]
        self.addCleanup(self.boxes[1].close)
        for b in self.boxes:
            b.cloud = False
        self.s.cfg["chargers"] = [{"id": i + 1, "name": "", "mode": "local", "serial": "", "token": "", "address": b.url[7:]} for i, b in enumerate(self.boxes)]
        self.s.units = [goe.Unit(self.s, e) for e in self.s.cfg["chargers"]]
        self.s.start_units = lambda: None

    def go(self, seconds=60, step=2):
        for _ in range(seconds // step):
            self.now += step
            for u in self.s.units:
                u.step()

    def amps(self):
        return [b.data["amp"] for b in self.boxes]

    def on(self, amp=20):
        self.go(4)
        r = self.ask("save_limit", enabled=True, amp=str(amp))
        self.assertTrue(r["ok"], r)

    def test_split(self):
        sh = goe.share.share
        self.assertEqual(sh(20, {1: 16, 2: 16}, {}, {}), {1: 10, 2: 10})
        self.assertEqual(sh(21, {1: 16, 2: 16}, {}, {}), {1: 11, 2: 10})
        self.assertEqual(sh(20, {1: 16, 2: 8}, {}, {}), {1: 12, 2: 8})
        self.assertEqual(sh(20, {1: 16}, {2: 16}, {}), {1: 16, 2: 6})
        self.assertEqual(sh(20, {}, {1: 16, 2: 16}, {}), {1: 10, 2: 10})
        self.assertEqual(sh(20, {1: 16}, {}, {2: 16}), {1: 6})
        self.assertEqual(sh(20, {1: 16}, {}, {2: 8}), {1: 12})
        for total in range(18, 60):
            r = sh(total, {1: 16, 2: 32, 3: 6}, {}, {})
            self.assertTrue(sum(r.values()) <= total and min(r.values()) >= 6 and r[3] == 6, (total, r))

    def test_two_cars_then_one(self):
        self.on()
        self.go()
        self.assertEqual(self.amps(), [10, 10])
        self.boxes[1].data["car"] = 4
        self.go()
        self.assertEqual(self.amps(), [16, 6])
        self.boxes[1].data["car"] = 2
        self.go()
        self.assertEqual(self.amps(), [10, 10])
        self.assertTrue(self.ask("save_limit", enabled=False, amp="20")["ok"])
        self.go()
        self.assertEqual((self.amps(), [u.wish for u in self.s.units]), ([16, 16], [None, None]))

    def test_first_down_then_up(self):
        self.boxes[1].data.update(car=1)
        self.on()
        self.go()
        self.assertEqual(self.amps(), [16, 6])
        self.boxes[1].data["car"] = 2
        self.s.units[1].next_poll = 0
        self.now += 6
        self.s.units[1].step()                                # sees the car, but the other one still has 16 A
        self.s.units[1].step()
        self.assertEqual(self.amps(), [16, 6])
        self.s.units[0].step()
        self.assertEqual(self.amps(), [10, 6])
        self.go()
        self.assertEqual(self.amps(), [10, 10])

    def test_wish(self):
        self.on()
        self.go()
        self.ask("command", box=2, do="amp", value="7")
        self.go()
        self.assertEqual(self.amps(), [13, 7])
        d = self.ask("get", box=1)
        self.assertEqual((d["share"]["wish"], d["share"]["total"], d["share"]["used"], d["last_cmd"]), (16, 20, 20, None))
        self.s.save_history(True)
        self.assertEqual([u.wish for u in goe.Service().units], [16, 7])
        self.boxes[0].data["amp"] = 16                          # changed in the app: put back
        self.go(120)
        self.assertEqual(self.amps(), [13, 7])

    def test_unreachable_counts_with_its_current(self):
        self.on()
        self.go()
        self.boxes[1].code = 500
        self.boxes[0].data["car"] = 1
        self.go(400)
        self.assertEqual(self.amps(), [10, 10])
        self.assertEqual(self.ask("get", box=1)["share"]["missing"], ["Garage"])
        self.boxes[1].code = 0
        self.boxes[1].data["car"] = 1
        self.boxes[0].data["car"] = 2
        self.go(400)
        self.assertEqual(self.amps(), [16, 6])

    def test_nothing_before_everybody_answered(self):
        self.s.cfg["limit"] = {"enabled": True, "amp": 20}
        self.s.units[0].poll()
        self.assertEqual(self.s.units[0].pending, {})

    def test_refused_and_off(self):
        self.go(4)
        for amp in ("11", "20.5", "", "999"):
            self.assertFalse(self.ask("save_limit", enabled=True, amp=amp)["ok"], amp)
        self.on(12)
        self.assertIn("18 A", self.ask("save_charger", mode="local", address="127.0.0.1:9", anyway=True)["error"])
        self.s.cfg["control"] = False
        self.assertFalse(self.ask("save_limit", enabled=True, amp="20")["ok"])
        for u in self.s.units:
            u.pending = {}
        self.go()
        self.assertEqual(self.amps(), [16, 16])

    def test_rejected_is_not_repeated_all_the_time(self):
        self.boxes[0].reject = True
        self.on()
        n = lambda: sum(1 for p, _q in self.boxes[0].queries if p == "/api/set")  # noqa: E731
        self.go(120)
        self.assertLessEqual(n(), 3)

    def test_total_costs(self):
        rows = [{"start": self.now - 60, "end": self.now, "kwh": 10.0, "eur": 2.5, "secs": 60, "late": False}]
        for u, k in zip(self.s.units, (1, 2)):
            u.history.rows = rows * k
        a = self.ask("history", box=2)["all"]
        self.assertEqual((a["months"][0]["eur"], a["months"][0]["kwh"], a["months"][0]["n"]), (7.5, 30, 3))
        self.assertEqual([(c["id"], c["eur"]) for c in a["chargers"]], [(1, 2.5), (2, 5.0)])
        self.s.units[1].history.rows = [dict(rows[0], eur=None)]
        self.assertTrue(self.ask("history")["all"]["months"][0]["part"])
        self.s.units = self.s.units[:1]
        self.assertNotIn("all", self.ask("history"))


class Settings(Base):
    def test_token_is_never_shown(self):
        self.u.poll()
        self.assertNotIn(TOKEN, json.dumps(self.ask("get")))
        self.assertTrue(self.ask("get")["chargers"][0]["has_token"])
        with open(goe.LOG_FILE, encoding="utf-8") as f:
            self.assertNotIn(TOKEN, f.read())

    def test_access(self):
        save = lambda **q: self.ask("save_charger", id=1, **q)  # noqa: E731
        r = save(serial="1234", token="falsches-token")
        self.assertEqual((r["ok"], r["anyway"], self.u.entry["token"]), (False, True, TOKEN))
        self.assertTrue(save(serial="1234", token="", name=" Garage\n")["ok"])
        self.assertEqual(goe.load_config()["chargers"], [{"id": 1, "name": "Garage", "mode": "cloud", "serial": "001234", "token": TOKEN, "address": ""}])
        self.assertTrue(save(serial="1234", token="falsches-token", anyway=True)["ok"])
        self.assertIn("lehnt ab", self.u.error)
        for q in ({"serial": "12a.evil.com/"}, {"serial": ""}, {"serial": "1", "token": "a\r\nX-Evil: 1"}, {"mode": "local", "address": "a/b?c"}, {"mode": "local", "address": "x@y"}):
            self.assertFalse(save(**q)["ok"], q)

    def test_transfer(self):
        self.assertFalse(self.ask("save_transfer", prefix="a b", port="7074", ms="1")["ok"])
        self.assertFalse(self.ask("save_transfer", prefix="goe", port="0", ms="1")["ok"])
        other = os.path.join(fake.HOME, "config", "plugins", "anderes", "a.json")
        goe.write_json(other, {"udp": {"port": 7074}})
        r = self.ask("save_transfer", prefix="goe", port="7074", ms="127.0.0.1", udp=True)
        os.remove(other)
        self.assertIn("benutzt schon", r["error"])

    def test_udp(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        s.settimeout(3)
        self.u.poll()
        self.s.cfg["udp"] = {"enabled": True, "ms": "127.0.0.1", "port": s.getsockname()[1]}
        self.u.publish(True)
        got = {s.recv(999).decode() for _ in goe.LABELS}
        s.close()
        self.assertIn("goe power=11.018", got)
        self.assertIn("goe online=1", got)

    def test_publish_only_changes(self):
        sent = []
        self.s.mqtt = type("M", (), {"publish": lambda _s, k, v: sent.append(k)})()
        self.u.poll()
        self.assertEqual(set(sent), set(goe.LABELS))
        sent.clear()
        self.box.data["amp"] = 9
        self.u.poll()
        self.assertEqual(sent, ["amp"])

    def test_broken_config(self):
        with open(goe.CFG_FILE, "w") as f:
            f.write('{"interval": "x", "udp": {"port": "1"}, "mqtt": 5')
        self.assertEqual(goe.load_config(), goe.DEFAULTS)

    def test_templates(self):
        for kind in ("udp", "mqtt", "out"):
            d = xml.dom.minidom.parseString(self.ask("template", kind=kind, base="http://192.0.2.1")["xml"].encode())
            cmds = d.getElementsByTagName("VirtualOutCmd" if kind == "out" else "VirtualInUdpCmd")
            self.assertEqual(len(cmds), 6 if kind == "out" else len(goe.LABELS))
        self.assertEqual(cmds[2].getAttribute("CmdOn"), "/plugins/goe/trigger.php?key=%s&do=amp&value=<v>" % self.s.cfg["trigger_key"])

    def test_versions_match(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "plugin.cfg"), encoding="utf-8") as f:
            self.assertIn("VERSION=%s\n" % goe.VERSION, f.read())


if __name__ == "__main__":
    unittest.main()
