"""Charge history: one entry per time that the car was plugged in, with energy and costs. Standard library only.

The energy comes from "wh", the counter of the charger since plugging in. Every step of it is multiplied with the price of that moment.
"""
import time

MIN_WH = 100                    # less is no charge: plugged in and out again
KEEP = 3000                     # entries
STEP_MAX_S = 600                # a longer time between two answers is not counted as charging time


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and 0 <= v < 1e12 else None


class History:
    def __init__(self, data=None):
        data = data if isinstance(data, dict) else {}
        self.rows = [r for r in data.get("rows") or [] if isinstance(r, dict) and num(r.get("start")) and num(r.get("end")) and num(r.get("kwh")) is not None]
        o = data.get("open")
        self.open = o if isinstance(o, dict) and all(num(o.get(k)) is not None for k in ("start", "seen", "wh", "last", "eur", "unpriced", "secs")) else None
        self.free_wh = None                                   # the counter while no car was there: may stay until the next charge starts
        self.dirty = False

    def data(self):
        return {"rows": self.rows, "open": self.open}

    def close(self, end):
        o, self.open, self.dirty = self.open, None, True
        if o and o["wh"] >= MIN_WH:
            self.rows = (self.rows + [entry(o, end)])[-KEEP:]

    def update(self, raw, now, ct):
        """one answer of the charger; ct: price per kWh or None"""
        car, wh = raw.get("car"), num(raw.get("wh"))
        if car == 1:
            if self.open:
                if wh is not None and wh >= self.open["last"]:
                    self.add(wh - self.open["last"], ct)      # charged since the last answer
                self.close(now)
            self.free_wh = wh
            return
        if car not in (2, 3, 4) or wh is None:
            return                                            # error or unknown: wait
        o = self.open
        if o and wh < o["last"] and o["wh"]:
            self.close(o["seen"])                             # the counter started again: another car, seen too late
            o = None
        if not o:
            stale = self.free_wh is not None and wh == self.free_wh
            o = self.open = {"start": now, "late": self.free_wh is None, "seen": now, "wh": 0, "last": wh if stale else 0, "eur": 0, "unpriced": 0, "secs": 0, "charging": False}
            self.dirty = True
        self.add(wh - o["last"] if wh >= o["last"] else wh, ct)
        o["last"] = wh
        if o.get("charging") and now - o["seen"] <= STEP_MAX_S:
            o["secs"] += now - o["seen"]
        o["seen"] = now
        o["charging"] = car == 2

    def add(self, wh, ct):
        o = self.open
        o["wh"] += wh
        if ct is None:
            o["unpriced"] += wh
        else:
            o["eur"] += wh / 1000 * ct / 100

    def current(self):
        return dict(entry(self.open, self.open["seen"]), open=True) if self.open else None

    def months(self, now, count=12):
        """newest first: month, number, energy, costs"""
        out = {}
        for r in self.rows + ([self.current()] if self.open else []):
            m = out.setdefault(time.strftime("%Y-%m", time.localtime(r["start"])), {"n": 0, "kwh": 0, "eur": None})
            m["n"] += 1
            m["kwh"] = round(m["kwh"] + r["kwh"], 2)
            if r.get("eur") is not None:
                m["eur"] = round((m["eur"] or 0) + r["eur"], 2)
            else:
                m["part"] = True                              # a price was missing: the sum is too low
        this = out.setdefault(time.strftime("%Y-%m", time.localtime(now)), {"n": 0, "kwh": 0, "eur": None})
        return this, [dict(out[k], month=k) for k in sorted(out, reverse=True)][:count]


def total(lists, count=12):
    """the months of several chargers added up, newest first"""
    out = {}
    for m in (m for months in lists for m in months):
        t = out.setdefault(m["month"], {"month": m["month"], "n": 0, "kwh": 0, "eur": None})
        t["n"] += m["n"]
        t["kwh"] = round(t["kwh"] + m["kwh"], 2)
        if m["eur"] is not None:
            t["eur"] = round((t["eur"] or 0) + m["eur"], 2)
        if m.get("part"):
            t["part"] = True
    return [out[k] for k in sorted(out, reverse=True)][:count]


def entry(o, end):
    """costs are None if the price was not known for the whole charge"""
    return {"start": int(o["start"]), "end": int(end), "kwh": round(o["wh"] / 1000, 2), "eur": round(o["eur"], 2) if o["unpriced"] < MIN_WH else None, "secs": int(o["secs"]), "late": bool(o.get("late"))}
