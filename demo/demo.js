// plays the service of the plugin: two invented chargers, one second is one minute
const SPEED = 60, PRICE = { mode: "mqtt", ct: 0, topic: "solarweb/gesamt_ct" };
const now = () => Date.now() / 1000;
const rows = (seed, list) => list.map(([d, h, hours, kwh, ct]) => { const t = new Date(); t.setDate(t.getDate() - d); t.setHours(h, seed, 0, 0); const s = Math.floor(t / 1000); return { start: s, end: s + hours * 3600, kwh, eur: Math.round(kwh * ct) / 100, secs: Math.round(kwh / 9.6 * 3600), late: false }; });
const sim = (car, wh, more) => Object.assign({ car, wh, frc: 0, lmo: 4, amp: 16, psm: 0, dwo: 0, eto: 1846000, offline: false, eur: wh / 1000 * .189, start: now() - wh / 11000 * 3600, seen: now(), cmd: null }, more);
const S = {
  price: PRICE, control: true, app: { enabled: false, control: true, key: "d3m0d3m0d3m0d3m0d3m0d3m0d3m0d3m0" }, mqtt: { enabled: true, prefix: "goe" }, udp: { enabled: false, ms: "1", port: 7074 }, limit: { enabled: true, amp: 20 }, interval: 15, interval_idle: 60, trigger_key: "d3m0d3m0d3m0d3m0d3m0d3m0", stopped: false,
  chargers: [
    { id: 1, name: "Garage", mode: "cloud", serial: "000001", address: "", has_token: true, sim: sim(2, 8430), rows: rows(12, [[2, 19, 11, 34.2, 17.8], [5, 21, 9, 22.6, 16.1], [9, 18, 12, 41.7, 18.4], [14, 13, 4, 12.9, 14.2], [23, 20, 10, 38.1, 17.2], [34, 19, 11, 29.4, 19.3], [47, 22, 8, 18.8, 16.6]]) },
    { id: 2, name: "Carport", mode: "local", serial: "", address: "192.168.1.50", has_token: false, sim: sim(1, 0, { lmo: 3, eto: 512000 }), rows: rows(40, [[1, 17, 3, 9.8, 21.4], [6, 8, 5, 14.3, 15.2], [12, 18, 3, 11.1, 20.8], [29, 17, 4, 16.5, 19.9]]) }
  ]
};
const CENT = 18.9;
function step(c) {
  const m = c.sim, t = now(), dt = (t - m.seen) * SPEED; m.seen = t;
  if (m.car !== 2 || m.offline) return;
  const add = power(m) * dt / 3.6, room = m.dwo ? Math.max(0, m.dwo - m.wh) : 1e9, wh = Math.min(add, room, Math.max(0, 52000 - m.wh));
  m.wh += wh; m.eto += wh; m.eur += wh / 1000 * CENT / 100;
  if (wh < add) m.car = 4;
}
// the same split as bin/share.py
function fill(budget, list) {
  list.forEach(m => { m.amp = 6; budget -= 6; });
  for (; budget > 0; budget--) { const low = list.filter(m => m.amp < m.wish).sort((a, b) => a.amp - b.amp)[0]; if (!low) break; low.amp++; }
  return budget;
}
function balance() {
  const all = S.chargers.map(c => c.sim); all.forEach(m => { m.wish = m.wish || m.amp; });
  if (!S.limit.enabled || !S.control) { if (S.control) all.forEach(m => { m.amp = m.wish; }); return; }
  const on = all.filter(m => !m.offline);
  fill(fill(S.limit.amp - all.filter(m => m.offline).reduce((a, m) => a + m.amp, 0), on.filter(m => m.car === 2)), on.filter(m => m.car !== 2));
}
const phases = m => m.psm === 1 ? 1 : 3;
const power = m => m.car === 2 ? phases(m) * 230 * (m.amp - .2) / 1000 : 0;
function values(c) {
  const m = c.sim, p = power(m), n = phases(m), on = i => m.car === 2 && i <= n, h = history(c), month = h.months[0], v = {};
  const all = { online: +!m.offline, car: m.car, connected: +(m.car > 1), charging: +(m.car === 2), allowed: +(m.frc !== 1), power: p, phases: m.car === 2 ? n : 0, session_kwh: m.wh / 1000, total_kwh: m.eto / 1000, session_eur: m.car > 1 ? m.eur : 0, month_kwh: month.kwh, month_eur: month.eur || 0,
    amp: m.amp, amp_allowed: m.frc === 1 ? 0 : 16, amp_max: 16, mode: m.frc, logic: m.lmo, phase_mode: m.psm, limit_kwh: m.dwo / 1000, temperature: 31.5, error: 0, reason: reason(m), age: 2, cmd_failed: 0 };
  [1, 2, 3].forEach(i => { all["power_l" + i] = on(i) ? p / n : 0; all["current_l" + i] = on(i) ? m.amp - .2 : 0; all["voltage_l" + i] = 229 + i; });
  for (const k in DEMO.labels) if (k in all) v[k] = Math.round(all[k] * 1000) / 1000;
  return v;
}
const reason = m => m.frc === 1 ? 4 : m.frc === 2 ? 3 : m.dwo && m.wh >= m.dwo ? 6 : m.lmo === 4 ? 7 : m.lmo === 5 ? 10 : 15;
function history(c) {
  const m = c.sim, all = (m.car > 1 && m.wh >= 100 ? [{ start: m.start, end: now(), kwh: m.wh / 1000, eur: m.eur, secs: m.wh / 11000 * 3600, late: false, open: true }] : []).concat(c.rows), by = {};
  const key = t => { const d = new Date(t * 1000); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0"); };
  by[key(now())] = { month: key(now()), n: 0, kwh: 0, eur: null };
  all.forEach(r => { const k = key(r.start), x = by[k] = by[k] || { month: k, n: 0, kwh: 0, eur: null }; x.n++; x.kwh += r.kwh; x.eur = (x.eur || 0) + r.eur; });
  return { ok: true, rows: all, months: Object.values(by).sort((a, b) => a.month < b.month ? 1 : -1), price: CENT };
}
function total() {
  const by = {}, every = S.chargers.map(c => [c, history(c).months]);
  every.forEach(([, ms]) => ms.forEach(x => { const t = by[x.month] = by[x.month] || { month: x.month, n: 0, kwh: 0, eur: null }; t.n += x.n; t.kwh += x.kwh; if (x.eur !== null) t.eur = (t.eur || 0) + x.eur; }));
  return { months: Object.values(by).sort((a, b) => a.month < b.month ? 1 : -1), chargers: every.map(([c, ms]) => Object.assign({}, ms[0], { id: c.id, title: title(c) })) };
}
const bad = error => ({ ok: false, error }), nope = () => bad("Das geht in der Demo nicht");
const find = id => S.chargers.find(c => c.id === Number(id));
const chosen = q => find(q.box) || S.chargers[0];
const title = c => c.name || (c.id === 1 ? "Wallbox" : "Wallbox " + c.id);
function finish(m, rowsOf) { if (m.car > 1 && m.wh >= 100) rowsOf.unshift({ start: m.start, end: now(), kwh: m.wh / 1000, eur: m.eur, secs: m.wh / 11000 * 3600, late: false }); }
const ACT = {
  get: q => {
    const c = chosen(q), m = c && c.sim, v = c ? values(c) : {};
    return { ok: true, version: S.stopped ? "" : DEMO.version, stopped: S.stopped, now: now(), base: "http://192.168.1.20", ready: !!c, box_id: c ? c.id : 0, title: c ? title(c) : "Wallbox", max_chargers: DEMO.max,
      config: { interval: S.interval, interval_idle: S.interval_idle, control: S.control, limit: S.limit, trigger_key: S.trigger_key, app: S.app, price: S.price, mqtt: S.mqtt, udp: S.udp },
      chargers: S.chargers.map(b => ({ id: b.id, name: b.name, mode: b.mode, serial: b.serial, address: b.address, has_token: b.has_token, title: title(b), online: !b.sim.offline, error: b.sim.offline ? "Der Zugang stimmt, aber die Wallbox liefert der Cloud gerade keine Daten" : "", car: DEMO.car[b.sim.car] })),
      values: v, error: m && m.offline ? "Der Zugang stimmt, aber die Wallbox liefert der Cloud gerade keine Daten" : "", data_ts: c ? now() - (m.offline ? 900 : 2) : 0, last_cmd: m ? m.cmd : null, max_amp: 16,
      text: { car: c ? DEMO.car[m.car] : "", error: "", reason: c ? DEMO.reason[v.reason] : "" }, box: { name: c ? title(c) : "", type: "go-eCharger", firmware: "60.4", ocpp: !!c && c.id === 1 },
      mqtt: { connected: S.mqtt.enabled, error: "" }, udp_error: "", labels: DEMO.labels, share: m && S.limit.enabled && S.control ? { total: S.limit.amp, wish: m.wish, used: S.chargers.filter(b => b.sim.car === 2 || b.sim.offline).reduce((a, b) => a + b.sim.amp, 0), missing: S.chargers.filter(b => b.sim.offline).map(title) } : null, price: S.price.mode === "mqtt" ? CENT : S.price.ct || null, price_hint: "solarweb/gesamt_ct" };
  },
  history: q => { const c = chosen(q); if (c && S.chargers.length > 1) return Object.assign(history(c), { all: total() }); return c ? history(c) : { ok: true, rows: [], months: [{ month: "2026-12", n: 0, kwh: 0, eur: null }], price: CENT }; },
  command: q => {
    const c = chosen(q), m = c && c.sim, x = Number(String(q.value || "0").replace(",", "."));
    if (!S.control) return bad("Steuern ist in den Einstellungen ausgeschaltet");
    if (!m || m.offline) return bad("Die Wallbox ist nicht erreichbar");
    const run = () => { if (m.car > 1) m.car = m.frc === 1 || m.dwo && m.wh >= m.dwo || m.wh >= 52000 ? 4 : 2; };
    const text = { start: () => { m.frc = 2; return "Laden starten"; }, stop: () => { m.frc = 1; return "Laden stoppen"; }, auto: () => { m.frc = 0; return "Automatik der Wallbox"; }, amp: () => { m.wish = Math.min(16, Math.max(6, x)); return `Ladestrom ${m.wish} A`; },
      phases: () => { m.psm = { 0: 0, 1: 1, 3: 2 }[x]; return ["Phasen automatisch", "1-phasig laden", "3-phasig laden"][m.psm]; }, limit: () => { m.dwo = x > 0 && x <= 200 ? x * 1000 : 0; return m.dwo ? `Energielimit ${String(x).replace(".", ",")} kWh` : "Energielimit aus"; }, logic: () => { m.lmo = x; return "Lademodus " + { 3: "Basic", 4: "Eco", 5: "Daily Trip" }[x]; } }[q.do]();
    run(); m.cmd = { ts: now(), text, source: "Webseite", state: "sent", error: "" };
    return { ok: true, text };
  },
  save_charger: q => {
    const old = q.id ? find(q.id) : null, serial = String(q.serial || "").replace(/\s/g, "");
    if (q.mode === "local" ? !/^[A-Za-z0-9][\w.\-]*(:\d+)?$/.test(q.address || "") : false) return bad("Adresse der Wallbox fehlt oder ist ungültig");
    if (q.mode !== "local" && !/^\d{1,10}$/.test(serial)) return bad("Seriennummer fehlt (Ziffern, steht auf der Wallbox)");
    if (q.mode !== "local" && !q.token && !(old && old.has_token)) return bad("API-Token fehlt. In der Demo geht jeder Text, bitte kein echtes Token");
    const entry = { name: String(q.name || "").trim(), mode: q.mode, serial: q.mode === "local" ? "" : serial.padStart(6, "0"), address: q.mode === "local" ? q.address : "", has_token: q.mode !== "local" };
    if (S.chargers.some(b => b !== old && b.mode === entry.mode && b.serial === entry.serial && b.address === entry.address)) return bad("Dieser Lader ist schon eingetragen");
    if (!old && S.limit.enabled && S.limit.amp < 6 * (S.chargers.length + 1)) return bad(`Für einen weiteren Lader muss die gemeinsame Stromgrenze mindestens ${6 * (S.chargers.length + 1)} A sein`);
    if (old) { Object.assign(old, entry); return { ok: true, id: old.id }; }
    let id = 1; while (find(id)) id++;
    S.chargers.push(Object.assign({ id, sim: sim(1, 0, { eto: 0 }), rows: [] }, entry)); S.chargers.sort((a, b) => a.id - b.id);
    return { ok: true, id };
  },
  delete_charger: q => { S.chargers = S.chargers.filter(b => b.id !== Number(q.id)); return { ok: true }; },
  save_settings: q => { Object.assign(S, { interval: Number(q.interval) || 15, interval_idle: Number(q.interval_idle) || 60, control: q.control }); return { ok: true }; },
  save_limit: q => {
    const a = Number(q.amp), low = 6 * Math.max(1, S.chargers.length);
    if (!(a >= low && a <= 250) || a % 1) return bad(`Stromgrenze: ganze Ampere von ${low} bis 250. Jeder Lader braucht mindestens 6 A`);
    if (q.enabled && !S.control) return bad("Schalte dafür zuerst „Wallbox steuern“ ein");
    S.limit = { enabled: q.enabled, amp: a }; return { ok: true };
  },
  save_price: q => { S.price = { mode: q.mode, ct: Number(String(q.ct).replace(",", ".")) || 0, topic: q.topic || "" }; return { ok: true }; },
  save_app: q => { S.app = Object.assign({}, S.app, { enabled: q.enabled, control: q.control }); return { ok: true }; },
  save_transfer: q => { S.mqtt = { enabled: q.mqtt, prefix: q.prefix || "goe" }; S.udp = { enabled: q.udp, ms: q.ms, port: Number(q.port) || 7074 }; return { ok: true }; },
  app_qr: () => ({ ok: true, svg: "" }), log: () => ({ ok: true, log: "Protokoll der Demo: Dienst gestartet, Wallbox antwortet" })
};
window.fetch = async (url, o) => {
  const q = JSON.parse(o.body); S.chargers.forEach(step); balance();
  const a = (Object.prototype.hasOwnProperty.call(ACT, q.action) ? ACT[q.action] : nope)(q);
  balance();
  await new Promise(r => setTimeout(r, 80));
  return { json: async () => JSON.parse(JSON.stringify(a)) };
};
function startDemo() {
  const scenes = [["Auto lädt", m => { if (m.car < 2 || m.wh >= 52000) Object.assign(m, sim(2, 0, { lmo: m.lmo, amp: m.amp, psm: m.psm, eto: m.eto, wish: m.wish })); m.car = 2; m.frc = 0; m.dwo = 0; }], ["Auto angesteckt", m => { if (m.car < 2) Object.assign(m, sim(4, 21400, { lmo: m.lmo, eto: m.eto })); m.car = 4; m.frc = 0; }],
    ["Kein Auto", (m, c) => { finish(m, c.rows); m.car = 1; m.wh = 0; m.eur = 0; }], ["Nicht erreichbar", m => { m.offline = true; }]];
  const box = document.getElementById("dm-scene"), cur = () => { const c = find(BOX) || S.chargers[0]; return !c ? -1 : c.sim.offline ? 3 : c.sim.car === 2 ? 0 : c.sim.car === 1 ? 2 : 1; };
  const mark = () => box.querySelectorAll("button").forEach((b, i) => { b.setAttribute("aria-pressed", i === cur()); b.disabled = !S.chargers.length; });
  scenes.forEach(([name, fn], i) => { const b = document.createElement("button"); b.type = "button"; b.textContent = name; b.onclick = () => { const c = find(BOX) || S.chargers[0]; if (!c) return; if (i !== 3) c.sim.offline = false; c.sim.seen = now(); fn(c.sim, c); go("overview"); load(); mark(); }; box.append(b); });
  mark(); setInterval(mark, 500);
  document.addEventListener("click", e => {
    const a = e.target.closest("#ge-app a"); if (!a) return;
    const href = a.getAttribute("href"), tab = a.dataset.tab || (href.match(/^index\.php\?tab=(\w+)/) || [])[1];
    if (/^https:/.test(href)) return;
    e.preventDefault();
    if (tab === "help") location.href = "energie-ag.html"; else if (tab) go(tab); else toast("Das geht in der Demo nicht", true);
  }, true);
}
