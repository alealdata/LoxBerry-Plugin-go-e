/* go-e Charger - web page of the plugin and page for the phone (there APPKEY is set) */
"use strict";
const PHONE = typeof APPKEY !== "undefined";
let D = null, dirty = false, BOX = 0;                    // BOX: number of the chosen charger
try { BOX = Number(localStorage.getItem("goe-box")) || 0; } catch (e) { /* not allowed: starts with the first one */ }
function choose(id) { BOX = id; try { localStorage.setItem("goe-box", id); } catch (e) { /* only for this visit */ } }
const root = document.getElementById("ge-root"), $ = id => document.getElementById(id);
const esc = s => String(s === undefined || s === null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
root.addEventListener("input", () => { dirty = true; });

function toast(text, bad) {
  const t = $("ge-toast");
  t.textContent = text; t.className = "show" + (bad ? " bad" : "");
  clearTimeout(t.h); t.h = setTimeout(() => { t.className = ""; }, bad ? 8000 : 3500);
}
async function api(action, data) {
  try {
    const r = await fetch(PHONE ? "api.php" : "ajax.php", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(Object.assign(PHONE ? { key: APPKEY, what: action } : { action }, BOX ? { box: BOX } : {}, data)) });
    const j = await r.json();
    if (!j.ok && action !== "get" && action !== "history") toast(j.error || "Das hat nicht geklappt", true);
    return j;
  } catch (e) { if (action !== "history" && (!PHONE || action !== "get")) toast("Keine Antwort vom LoxBerry", true); return { ok: false, lost: true }; }
}
// runs an action behind a button; the page is drawn again only if it worked, so that no input is lost
async function run(btn, action, data, text) {
  btn.disabled = true;
  const r = await api(action, data);
  btn.disabled = false;
  if (r.ok) { dirty = false; toast(r.text || text || "Gespeichert"); await load(); }
  return r;
}
const num = (v, d) => v === undefined ? "–" : Number(v).toLocaleString("de-AT", { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 });
const ago = s => s < 90 ? `vor ${Math.max(0, Math.round(s))}\u00a0s` : s < 5400 ? `vor ${Math.round(s / 60)}\u00a0min` : s < 172800 ? `vor ${Math.round(s / 3600)}\u00a0h` : `vor ${Math.round(s / 86400)} Tagen`;
const card = (title, body) => `<section class="ds-card">${title ? `<h2 class="ds-title">${title}</h2>` : ""}${body}</section>`;
const field = (label, input, hint) => `<label class="ds-field">${label}${input}${hint ? `<span class="ds-hint">${hint}</span>` : ""}</label>`;
const input = (id, value, more) => `<input class="ds-input" id="${id}" value="${esc(value)}" ${more || ""} data-role="none">`;
const check = (id, on, label, hint) => `<label class="ds-check"><input type="checkbox" data-role="none" id="${id}" ${on ? "checked" : ""}><span>${label}${hint ? `<br><span class="ds-hint">${hint}</span>` : ""}</span></label>`;
const button = (id, text, cls, more) => `<button type="button" data-role="none" class="ds-btn ${cls || ""}" id="${id}" ${more || ""}>${text}</button>`;
const val = id => $(id).value.trim();
const on = (id, fn) => { const e = $(id); if (e) e.onclick = () => fn(e); };

// ------------------------------------------------------------------ pictures (own drawings)
const ICON = {
  bolt: '<path d="M13 2 5 13.5h5.5L9 22l9-12.5h-6z"/>', plug: '<path d="M8 2v5H6v5a6 6 0 0 0 5 5.9V22h2v-4.100A6 6 0 0 0 18 12V7h-2V2h-2v5h-4V2z"/>', pause: '<path d="M7 5h4v14H7zM13 5h4v14h-4z"/>', check: '<path d="m9.500 17.500-5-5 1.800-1.800 3.200 3.200 8.200-8.200 1.800 1.800z"/>',
  alert: '<path d="M10.700 4h2.600v10h-2.600zM10.700 16.500h2.600v2.700h-2.600z"/>', power: '<path d="M11 3h2v9h-2z"/><path d="M7.500 6.300A8 8 0 1 0 16.500 6.300" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  leaf: '<path d="M20 4H11a7 7 0 0 0-5.600 11.200L3.500 19l1.500 1.500 3.300-2.100A7 7 0 0 0 20 13zM8.500 16.500 15 9.500l1 1-6.500 6.500z" fill-rule="evenodd"/>', basic: '<path d="M7 4h6a4 4 0 0 1 2.600 7A4.500 4.500 0 0 1 13.500 20H7zm2.400 2.300v4h3.400a2 2 0 0 0 0-4zm0 6.200v5.200h3.900a2.600 2.600 0 0 0 0-5.200z" fill-rule="evenodd"/>',
  clock: '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="13" r="8"/><path d="m8.500 13 2.500 2.500 4.500-4.500M3 6l3-3M21 6l-3-3"/></g>', gauge: '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 4a8 8 0 1 0 0 16"/><path d="M12 4a8 8 0 0 1 0 16" stroke-dasharray=".1 4.200"/><path d="m12 12-2.500-2.500"/></g>',
  battery: '<path d="M9 2h6v2h2v18H7V4h2zm0 4v6h6V6z" fill-rule="evenodd"/>', chevron: '<path d="m9 6 6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
};
const icon = (n, cls) => `<svg class="ge-i ${cls || ""}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">${ICON[n]}</svg>`;
// the wallbox; its LED ring shows the state. The delay keeps the ring turning steadily although the page is drawn again and again
const wallbox = state => `<svg class="ge-box ${state}" viewBox="0 0 120 220" aria-hidden="true"><path d="M52 0h16v14H52z" fill="#1c1f26"/><rect x="46" y="10" width="28" height="14" rx="4" fill="#2b2f38"/><rect x="8" y="22" width="104" height="184" rx="52" fill="#fff" stroke="#dcdce2"/>
  <circle cx="26" cy="104" r="8" fill="#2b2f38"/><circle cx="60" cy="146" r="33" fill="#23262d"/><circle cx="60" cy="146" r="25" fill="none" stroke="#3a3e48" stroke-width="2"/><g class="ge-ring" style="animation-delay:-${Date.now() % 4000}ms"><circle cx="60" cy="146" r="39" fill="none" stroke-width="5" stroke-linecap="round" stroke-dasharray=".1 10.110"/></g></svg>`;

// ------------------------------------------------------------------ charger
let open = "";                                            // the row that is unfolded
const HEAD = { 0: ["alert", "bad", "Status unbekannt", ""], 1: ["plug", "idle", "Bereit zum Laden", "ready"], 2: ["bolt", "good", "Auto wird geladen", "busy"], 3: ["pause", "wait", "Wartet auf das Auto", "wait"], 4: ["check", "idle", "Auto angesteckt", "wait"], 5: ["alert", "bad", "Fehler", "bad"] };
const PHASE = { 0: "Automatische Phase", 1: "1 Phase", 2: "3 Phasen" };
const big = (label, value, unit, cls) => `<div class="ge-val"><span class="${cls || ""}">${label}</span><b>${value}${unit ? ` <small>${unit}</small>` : ""}</b></div>`;
const seg = (items) => `<div class="ge-seg">${items.map(([id, text, active]) => `<button type="button" data-role="none" id="${id}" class="${active ? "on" : ""}" aria-pressed="${active}">${text}</button>`).join("")}</div>`;
const row = (key, pic, label, value, body) => `<section class="ds-card ge-fold"><button type="button" data-role="none" class="ge-row" id="r-${key}" aria-expanded="${open === key}"><span class="ge-disc">${icon(pic)}</span><span class="ge-rowt"><span>${label}</span><b>${value}</b></span>${icon("chevron", "ge-chev")}</button>${open === key ? `<div class="ge-body">${body}</div>` : ""}</section>`;
const title = () => esc(D.title);
const topbar = right => `<header class="ge-top"><b>${title()}</b><span>${right || ""}</span></header>`;
const problem = () => D.error ? `<div class="ge-warn"><b>${esc(D.error)}.</b>${D.data_ts ? ` Letzte Werte: ${ago(D.now - D.data_ts)}.` : ""}</div>` : "";

function overview() {
  if (!D.ready && PHONE) { root.innerHTML = `<div class="ge-hero"><div><h1 class="ge-lead">Noch keine Wallbox</h1><p class="ge-sub">Trage zuerst im LoxBerry-Plugin den Zugang zur Wallbox ein.</p></div>${wallbox("")}</div>`; return; }
  if (!D.ready) {
    root.innerHTML = `<div class="ge-hero"><div><h1 class="ge-lead">Wallbox verbinden</h1><p class="ge-sub">Dafür brauchst du die Seriennummer und das API-Token der go-e-Cloud.</p></div>${wallbox("")}</div>
      <a class="ge-pill go" data-ajax="false" href="index.php?tab=settings">${icon("plug")}Lader hinzufügen</a>`
      + card("Woher kommt das Token?", `<p>Es steht in der go-e App unter „Internet“, „Erweiterte Einstellungen“. Dort muss auch die Cloud-API eingeschaltet sein.</p>
      <p>Verwaltet ein Anbieter wie die Energie AG deine Wallbox, muss er die Cloud-API einschalten und dir das Token geben. Einen Text für die Anfrage findest du in der <a href="index.php?tab=help" data-ajax="false">Hilfe</a>.</p>`);
    return;
  }
  const s = D.share, v = D.values, seen = D.data_ts > 0, c = D.last_cmd, live = seen && v.online;
  const [pic, tone, text, ring] = !seen ? ["alert", "idle", "Keine Daten", ""] : !v.online ? ["alert", "bad", "Nicht erreichbar", ""] : HEAD[v.car] || HEAD[0];
  let h = topbar(seen ? "Stand " + ago(D.now - D.data_ts) : "") + problem()
    + `<div class="ge-hero"><div><span class="ge-state ${tone}">${icon(pic)}</span><h1 class="ge-lead">${text}</h1>${live && D.text.reason ? `<p class="ge-sub">${esc(D.text.reason)}</p>` : ""}
      ${seen ? `<div class="ge-vals">${big("Energie", num(v.session_kwh, 2), "kWh")}${big("Leistung", num(v.power, 2), "kW")}${D.price && v.connected ? big("Kosten", num(v.session_eur, 2), "€") : ""}</div>` : ""}</div>${wallbox(ring)}</div>`
    + (v.error ? `<div class="ge-warn"><b>Fehler ${v.error}:</b> ${esc(D.text.error || "siehe go-e App")}</div>` : "");
  if (s && s.used > s.total) h += `<div class="ge-warn"><b>Stromgrenze überschritten:</b> ${s.used} statt ${s.total} A.${s.missing.length ? ` Nicht erreichbar: ${s.missing.map(esc).join(", ")}.` : " Das Plugin senkt den Ladestrom gerade."}</div>`;
  if (D.config.control && seen) {
    const stop = v.mode === 2 || v.mode !== 1 && v.charging, amp = Math.min(Math.max(s && s.wish || v.amp || 6, 6), D.max_amp);
    const mode = (n, pic, name, hint) => `<button type="button" data-role="none" id="m-${n}" class="${v.logic === n ? "on" : ""}" aria-pressed="${v.logic === n}"><b>${name}</b>${icon(pic)}<span>${hint}</span></button>`;
    h += `<button type="button" data-role="none" class="ge-pill ${stop ? "stop" : "go"}" id="c-main">${icon("power")}${stop ? "Stopp" : "Start"}</button>`
      + (v.mode ? `<div class="ge-note">${v.mode === 2 ? "Das Laden ist erzwungen." : "Das Laden ist gestoppt."} Der Lademodus wirkt erst wieder mit der Automatik. ${button("c-auto", "Automatik einschalten", "off")}</div>` : "")
      + `<section class="ge-modes">${mode(4, "leaf", "Eco", "Umweltfreundlich und günstig")}${mode(3, "basic", "Basic", "Ohne besondere Vorgaben")}${mode(5, "clock", "Daily Trip", "Energie zur bestimmten Zeit")}</section>`
      + row("speed", "gauge", "Ladegeschwindigkeit", `${num(v.amp)} ${s && s.wish > v.amp ? `von ${s.wish} ` : ""}Ampere & ${PHASE[v.phase_mode] || "Phase unbekannt"}`, `<label for="c-amp">${s ? "Gewünschter Ladestrom" : "Ladestrom"}: <b><span id="c-ampv">${amp}</span> Ampere</b></label><input type="range" data-role="none" id="c-amp" min="6" max="${D.max_amp}" step="1" value="${amp}">
          ${seg([["p-0", "Automatisch", v.phase_mode === 0], ["p-1", "1-phasig", v.phase_mode === 1], ["p-3", "3-phasig", v.phase_mode === 2]])}
          ${s ? `<p class="ds-hint">Alle Lader teilen sich ${s.total} A. ${s.wish > v.amp ? "Darum lädt dieser gerade mit weniger als gewünscht." : ""}</p>` : ""}<p class="ds-hint">Erlaubt sind gerade ${num(v.amp_allowed)} A. Vorgaben des Betreibers (OCPP, Lastmanagement) gehen vor.</p>`)
      + row("limit", "battery", "Energielimit", v.limit_kwh ? num(v.limit_kwh, v.limit_kwh % 1 ? 1 : 0) + " kWh" : "Kein Limit", `<label for="c-lim">Laden beenden nach … kWh (0 = kein Limit)</label><div class="ge-btns">${input("c-lim", num(v.limit_kwh || 0, v.limit_kwh % 1 ? 1 : 0), 'inputmode="decimal" style="width:120px"')}${button("c-limgo", "Setzen")}</div>`)
      + (c ? `<p class="${c.state === "failed" ? "ge-warn" : "ge-last"}">${esc(c.text)} (${esc(c.source)}, ${ago(D.now - c.ts)}): ${c.state === "sent" ? "gesendet" : c.state === "shared" ? "übernommen, die Stromgrenze verteilt" : c.state === "waiting" ? "wird gesendet …" : "nicht ausgeführt. " + esc(c.error)}</p>` : "");
  }
  root.innerHTML = h;
  const cmd = (b, d, value) => run(b, "command", { do: d, value });
  on("c-main", b => cmd(b, b.classList.contains("stop") ? "stop" : "start"));
  on("c-auto", b => cmd(b, "auto"));
  for (const n of [3, 4, 5]) on("m-" + n, b => cmd(b, "logic", n));
  for (const n of [0, 1, 3]) on("p-" + n, b => cmd(b, "phases", n));
  on("c-limgo", b => cmd(b, "limit", val("c-lim")));
  for (const k of ["speed", "limit"]) on("r-" + k, () => { open = open === k ? "" : k; dirty = false; draw().then(() => $("r-" + k).focus()); });
  const a = $("c-amp");
  if (a) { a.oninput = () => { $("c-ampv").textContent = a.value; }; a.onchange = () => cmd(a, "amp", a.value); }
}

// ------------------------------------------------------------------ history
const day = t => new Date(t * 1000).toLocaleDateString("de-AT", { weekday: "short", day: "numeric", month: "numeric", year: "numeric" });
const clock = t => new Date(t * 1000).toLocaleTimeString("de-AT", { hour: "2-digit", minute: "2-digit" });
const month = m => new Date(m + "-15T12:00:00").toLocaleDateString("de-AT", { month: "long", year: "numeric" });
const euro = x => x === null || x === undefined ? "–" : num(x, 2) + " €";
async function history_() {
  const h = await api("history");
  if (TAB !== "history") return;
  if (!h.ok) { root.innerHTML = `<h1 class="ge-lead">Verlauf</h1>` + card("", "<p>Der Verlauf ist gerade nicht abrufbar.</p>"); return; }
  const m = h.months[0], a = h.all, t = a && a.months[0], cost = x => (x.part && x.eur !== null ? "mind. " : "") + euro(x.eur);
  root.innerHTML = `<h1 class="ge-lead">Verlauf</h1>`
    + (a ? `<section class="ds-card ge-total"><h2 class="ds-title">Alle Lader, ${month(t.month)}</h2><div class="ge-vals">${big(t.part && t.eur !== null ? "Kosten mindestens" : "Kosten", t.eur === null ? "–" : num(t.eur, 2), t.eur === null ? "" : "€", "c-teal")}${big("Energie", num(t.kwh, 1), "kWh", "c-blue")}${big("Ladungen", t.n, "")}</div>
      ${a.chargers.map(x => `<div class="ge-charge"><div><b>${esc(x.title)}</b><span>${x.n === 1 ? "1 Ladung" : x.n + " Ladungen"}</span></div><div><b>${cost(x)}</b><span>${num(x.kwh, 1)} kWh</span></div></div>`).join("")}</section>` : "")
    + card((a ? title() + ", " : "") + month(m.month), `<div class="ge-vals">${big(m.part && m.eur !== null ? "Kosten mindestens" : "Kosten", m.eur === null ? "–" : num(m.eur, 2), m.eur === null ? "" : "€", "c-teal")}${big("Energie", num(m.kwh, 1), "kWh", "c-blue")}${big("Ladungen", m.n, "")}</div>
      ${h.price === null ? `<p class="ds-hint">Für die Kosten fehlt der Strompreis. ${PHONE ? "Trage ihn im LoxBerry-Plugin unter „Einstellungen“ ein." : '<a data-ajax="false" href="index.php?tab=settings">Strompreis eintragen</a>'}</p>` : `<p class="ds-hint">Aktueller Strompreis: ${num(h.price, 1)} ct/kWh</p>`}`)
    + card("Ladungen", h.rows.length ? h.rows.map(r => `<div class="ge-charge"><div><b>${day(r.start)}</b><span>${r.late ? "vor " : ""}${clock(r.start)} bis ${r.open ? "jetzt" : (day(r.end) === day(r.start) ? "" : day(r.end) + ", ") + clock(r.end)}${r.secs >= 60 ? `, Ladezeit ${Math.floor(r.secs / 3600)}:${String(Math.floor(r.secs % 3600 / 60)).padStart(2, "0")} h` : ""}</span></div><div><b>${euro(r.eur)}</b><span>${num(r.kwh, 1)} kWh</span></div></div>`).join("")
      : "<p>Noch keine Ladung aufgezeichnet. Der Verlauf beginnt mit dem nächsten Anstecken.</p>")
    + (h.months.length > 1 ? months(a ? "Monate, " + title() : "Monate", h.months) : "") + (a && a.months.length > 1 ? months("Monate, alle Lader", a.months) : "");
  function months(head, list) { return card(head, `<div class="ge-scroll"><table class="ge-months"><tr><th>Monat</th><th>Anzahl</th><th>Energie</th><th>Kosten</th></tr>${list.map(x => `<tr><td>${new Date(x.month + "-15T12:00:00").toLocaleDateString("de-AT", { month: "short", year: "numeric" })}</td><td>${x.n}</td><td>${num(x.kwh, 1)} kWh</td><td>${cost(x)}</td></tr>`).join("")}</table></div>`); }
}

// ------------------------------------------------------------------ information
function info() {
  const v = D.values, b = D.box;
  if (!D.data_ts) { root.innerHTML = `<h1 class="ge-lead">Informationen</h1>${problem()}` + card("", "<p>Noch keine Daten von der Wallbox.</p>"); return; }
  const line = (k, x) => x ? `<div class="ge-line"><span>${k}</span><span>${esc(x)}</span></div>` : "";
  root.innerHTML = `<h1 class="ge-lead">Informationen</h1>${problem()}`
    + card("Energie", `<div class="ge-vals">${big("Seit Anstecken", num(v.session_kwh, 2), "kWh", "c-blue")}${big("Zählerstand", num(v.total_kwh), "kWh", "c-teal")}${big("Leistung", num(v.power, 2), "kW", "c-violet")}</div>`)
    + card("Phasen", `<div class="ge-scroll"><table><tr><th></th><th>Strom</th><th>Spannung</th><th>Leistung</th></tr>${[1, 2, 3].map(i => `<tr><th>L${i}</th><td>${num(v["current_l" + i], 1)} A</td><td>${num(v["voltage_l" + i])} V</td><td>${num(v["power_l" + i], 2)} kW</td></tr>`).join("")}</table></div>`)
    + card("Ladestrom", `<div class="ge-vals">${big("Eingestellt", num(v.amp), "A", "c-blue")}${big("Erlaubt", num(v.amp_allowed), "A", "c-teal")}${big("Höchstwert", num(v.amp_max), "A")}</div>`)
    + card("Gerät", line("Name", b.name) + line("Modell", b.type) + line("Firmware", b.firmware) + line("Temperatur", v.temperature === undefined ? "" : num(v.temperature, 1) + " °C") + line("OCPP", b.ocpp ? "Eingeschaltet" : "Aus") + line("Zustand", D.text.reason) + line("Stand", ago(D.now - D.data_ts)));
}

// ------------------------------------------------------------------ Loxone
function loxone() {
  const c = D.config, m = c.mqtt, u = c.udp, nr = D.box_id > 1 ? D.box_id : 0, pre = m.prefix + (nr ? "/" + nr : ""), url = `${D.base}/plugins/${FOLDER}/trigger.php?key=${c.trigger_key}${nr ? "&box=" + nr : ""}&do=`;
  const ms = Object.assign({}, MINISERVERS); if (!(u.ms in ms)) ms[u.ms] = u.ms;
  root.innerHTML = `<h1 class="ge-lead">Loxone</h1>`
    + card("Übertragung", `${check("t-mqtt", m.enabled, "MQTT", D.mqtt.connected ? "Verbunden" : m.enabled ? esc(D.mqtt.error || "Nicht verbunden") : "")}
      <div class="ge-grid">${field("MQTT-Thema", input("t-prefix", m.prefix))}</div>
      ${check("t-udp", u.enabled, "UDP direkt an den Miniserver", esc(D.udp_error))}
      <div class="ge-grid">${field("Miniserver", `<select class="ds-input" id="t-ms" data-role="none">${Object.keys(ms).map(k => `<option value="${esc(k)}" ${k === u.ms ? "selected" : ""}>${esc(ms[k])}</option>`).join("")}</select>`)}${field("UDP-Port", input("t-port", u.port, 'inputmode="numeric"'))}</div>
      <div class="ge-btns">${button("t-save", "Speichern")}</div>`)
    + card("Vorlagen für Loxone Config", `<p>Werte kommen über einen der beiden Wege an, nimm also nur eine der ersten zwei Vorlagen. In Loxone Config bei „Virtuelle Eingänge“ oder „Virtuelle Ausgänge“ über „Vorlage importieren“ einspielen.${D.chargers.length > 1 ? " Jeder Lader hat eigene Vorlagen, oben schaltest du um." : ""}</p>
      <div class="ge-btns"><a class="ds-btn" data-ajax="false" download href="ajax.php?action=template&amp;kind=mqtt&amp;box=${D.box_id}">Werte über MQTT</a><a class="ds-btn" data-ajax="false" download href="ajax.php?action=template&amp;kind=udp&amp;box=${D.box_id}">Werte über UDP</a><a class="ds-btn" data-ajax="false" download href="ajax.php?action=template&amp;kind=out&amp;box=${D.box_id}">Befehle</a></div>`)
    + card("Aktuelle Werte", `<div class="ge-scroll"><table><tr><th>Bedeutung</th><th>MQTT-Thema</th><th>Wert</th></tr>${Object.entries(D.labels).map(([k, t]) => `<tr><td>${esc(t)}</td><td><code>${esc(pre)}/${k}</code></td><td>${k in D.values ? esc(D.values[k]) : "–"}</td></tr>`).join("")}</table></div>`)
    + card("Befehle", `<div class="ge-scroll"><table><tr><th>Befehl</th><th>Adresse</th></tr>${[["Laden starten", "start"], ["Laden stoppen", "stop"], ["Automatik der Wallbox", "auto"], ["Ladestrom in A", "amp&value=10"], ["Phasen: 1, 3 oder 0", "phases&value=3"], ["Energielimit in kWh", "limit&value=20"], ["Lademodus: 3 Basic, 4 Eco, 5 Daily Trip", "logic&value=4"]].map(([t, d]) => `<tr><td>${t}</td><td><code>${esc(url + d)}</code></td></tr>`).join("")}</table></div>
      <p>Über MQTT: <code>${esc(pre)}/cmd/amp</code> mit dem Wert als Inhalt, ebenso <code>start</code>, <code>stop</code>, <code>auto</code>, <code>phases</code>, <code>limit</code> und <code>logic</code>.</p>
      <p class="ds-hint">Wer den Schlüssel in der Adresse kennt, kann im Heimnetz deine Wallbox steuern.</p><div class="ge-btns">${button("t-key", "Neuen Schlüssel erzeugen", "off")}</div>`);
  on("t-save", b => run(b, "save_transfer", { mqtt: $("t-mqtt").checked, prefix: val("t-prefix"), udp: $("t-udp").checked, ms: $("t-ms").value, port: val("t-port") }));
  on("t-key", b => { if (confirm("Neuen Schlüssel erzeugen? Die Befehle in Loxone gehen erst wieder, wenn du die Vorlage neu importiert hast.")) run(b, "new_key", {}, "Neuer Schlüssel gilt"); });
}

// ------------------------------------------------------------------ settings
let edit = null;                                          // charger whose form is open: number, 0 for a new one, null for none
function chargerForm() {
  const c = D.chargers.find(b => b.id === edit) || { name: "", mode: "cloud", serial: "", address: "" };
  return `<div class="ge-form"><h3>${edit ? "Lader bearbeiten" : "Neuer Lader"}</h3>
    <div class="ge-grid">${field("Name", input("a-name", c.name, 'maxlength="40" placeholder="zum Beispiel Garage"'), "Leer lassen für den Namen aus der go-e App")}${field("Verbindung", `<select class="ds-input" id="a-mode" data-role="none"><option value="cloud">go-e-Cloud</option><option value="local" ${c.mode === "local" ? "selected" : ""}>Lokal im Heimnetz</option></select>`)}</div>
    <div id="a-cloud" class="ge-grid">${field("Seriennummer", input("a-serial", c.serial, 'inputmode="numeric" autocomplete="off"'), "6 Ziffern, mit führenden Nullen")}${field("API-Token", input("a-token", "", `type="password" autocomplete="new-password" placeholder="${c.has_token ? "gespeichert, leer lassen zum Behalten" : ""}"`), "go-e App: Internet, Erweiterte Einstellungen")}</div>
    <div id="a-local" class="ge-grid">${field("Adresse der Wallbox", input("a-addr", c.address, 'placeholder="192.168.1.50"'), "Die lokale HTTP-API v2 muss in der go-e App erlaubt sein")}</div>
    <div class="ge-btns">${button("a-save", "Prüfen und speichern")}${button("a-any", "Trotzdem speichern", "off", "hidden")}${D.chargers.length ? button("a-no", "Abbrechen", "off") : ""}</div>
    <p class="ds-hint">Das Token bleibt auf dem LoxBerry und geht nur verschlüsselt an die go-e-Cloud.${location.protocol === "https:" ? "" : " Diese Seite ist gerade nicht verschlüsselt: Gib es nur im eigenen Netz ein."}</p></div>`;
}
const chargerCard = () => card("Meine Lader", D.chargers.map(b => `<div class="ge-charge"><div><b>${esc(b.title)}</b><span>Lader ${b.id}, ${b.mode === "local" ? "lokal " + esc(b.address) : "Cloud " + esc(b.serial)}</span><span>${b.online ? esc(b.car || "Erreichbar") : esc(b.error || "Noch keine Daten")}</span></div>
    <div class="ge-btns"><button type="button" data-role="none" class="ds-btn off" data-edit="${b.id}" aria-label="${esc(b.title)} bearbeiten">Bearbeiten</button><button type="button" data-role="none" class="ds-btn off ge-del" data-del="${b.id}" aria-label="${esc(b.title)} löschen">Löschen</button></div></div>`).join("")
  + (edit !== null ? chargerForm() : D.chargers.length < D.max_chargers ? `<div class="ge-btns">${button("a-new", "Lader hinzufügen")}</div>` : `<p class="ds-hint">Mehr als ${D.max_chargers} Lader gehen nicht.</p>`));
function bindChargers() {
  const show = to => { edit = to; dirty = false; settings(); const f = $("a-name"); if (f) f.focus(); };
  root.querySelectorAll("[data-edit]").forEach(b => { b.onclick = () => show(Number(b.dataset.edit)); });
  root.querySelectorAll("[data-del]").forEach(b => { b.onclick = async () => {
    const c = D.chargers.find(x => x.id === Number(b.dataset.del));
    if (!confirm(`„${c.title}“ löschen? Zugang und Ladeverlauf dieses Laders werden vom LoxBerry entfernt und lassen sich nicht wiederherstellen. Die Wallbox selbst bleibt unverändert${D.config.limit.enabled ? " und behält den zuletzt gesetzten Ladestrom" : ""}.`)) return;
    edit = null; await run(b, "delete_charger", { id: c.id }, "Lader gelöscht");
  }; });
  on("a-new", () => show(0)); on("a-no", () => show(null));
  const mode = $("a-mode");
  if (!mode) return;
  const kind = () => { const l = mode.value === "local"; $("a-cloud").style.display = l ? "none" : ""; $("a-local").style.display = l ? "" : "none"; };
  mode.onchange = kind; kind();
  const save = async (b, force) => {
    const data = { id: edit, name: val("a-name"), mode: mode.value, serial: val("a-serial"), token: val("a-token"), address: val("a-addr"), anyway: force };
    b.disabled = true;
    const r = await api("save_charger", data);
    b.disabled = false;
    if (r.ok) { edit = null; dirty = false; choose(r.id); toast(force ? "Gespeichert" : "Verbunden"); await load(); } else if (r.anyway) $("a-any").hidden = false;
  };
  on("a-save", b => save(b, false)); on("a-any", b => save(b, true));
}
function settings() {
  const c = D.config;
  if (!D.chargers.length) edit = 0;
  root.innerHTML = `<h1 class="ge-lead">Einstellungen</h1>`
    + chargerCard()
    + card("Abfrage und Steuerung", `<div class="ge-grid">${field("Mit angestecktem Auto alle … Sekunden", input("s-int", c.interval, 'inputmode="numeric"'), "5 bis 300")}${field("Ohne Auto alle … Sekunden", input("s-idle", c.interval_idle, 'inputmode="numeric"'), "5 bis 900")}</div>
      ${check("s-ctl", c.control, "Wallbox steuern", "Ausgeschaltet liest das Plugin nur und nimmt keine Befehle an.")}<div class="ge-btns">${button("s-save", "Speichern")}</div>`)
    + limitCard() + priceCard() + phoneCard() + serviceCard();
  bindChargers();
  on("s-save", b => run(b, "save_settings", { interval: val("s-int"), interval_idle: val("s-idle"), control: $("s-ctl").checked }));
  on("l-save", b => run(b, "save_limit", { enabled: $("l-on").checked, amp: val("l-amp") }));
  bindPrice();
  bindPhone();
  bindService();
}
const limitCard = () => { const l = D.config.limit, n = D.chargers.length; return n < 2 && !l.enabled ? "" : card("Gemeinsame Stromgrenze", `<p>Laden mehrere Autos gleichzeitig, teilt das Plugin den Ladestrom auf. Zusammen bleiben die Lader je Phase unter der Grenze.</p>
  ${check("l-on", l.enabled, "Ladestrom aufteilen", l.enabled && !D.config.control ? "Wirkt gerade nicht, weil „Wallbox steuern“ ausgeschaltet ist." : "")}
  <div class="ge-grid">${field("Grenze für alle Lader in Ampere", input("l-amp", l.amp, 'inputmode="numeric"'), `Mindestens ${6 * n} A, das sind 6 A je Lader`)}</div>
  <p class="ds-hint">Der übrige Verbrauch im Haus ist nicht eingerechnet, wähle die Grenze also entsprechend niedriger. Das Aufteilen dauert bis zu einer Minute und ersetzt weder Sicherungen noch ein vorgeschriebenes Lastmanagement.</p>
  <div class="ge-btns">${button("l-save", "Speichern")}</div>`); };
const priceCard = () => { const p = D.config.price, hint = D.price_hint, m = p.mode === "mqtt"; return card("Stromkosten", `<div class="ge-grid">${field("Preis", `<select class="ds-input" id="k-mode" data-role="none"><option value="fixed">Fester Preis</option><option value="mqtt" ${m ? "selected" : ""}>Aus einem anderen Plugin (MQTT)</option></select>`)}
    ${field(`<span id="k-ctl">Cent je kWh</span>`, input("k-ct", p.ct ? String(p.ct).replace(".", ",") : "", 'inputmode="decimal"'), `<span id="k-cth"></span>`)}</div>
  <div id="k-mqtt">${field("MQTT-Thema mit dem Preis in ct/kWh", input("k-topic", p.topic || hint, 'autocapitalize="off" spellcheck="false"'), hint ? "Vorgeschlagen ist der Gesamtpreis aus deinem Strommanager" : "")}</div>
  <p class="ds-hint">${D.price === null ? "Gerade ist kein Preis bekannt." : `Gerade gelten ${num(D.price, 1)} ct/kWh.`} Gerechnet wird mit dem Preis im Moment des Ladens, auch wenn der Strom von der eigenen PV-Anlage kommt.</p>
  <div class="ge-btns">${button("k-save", "Speichern")}</div>`); };
function bindPrice() {
  const show = () => { const m = $("k-mode").value === "mqtt"; $("k-mqtt").style.display = m ? "" : "none"; $("k-ctl").textContent = m ? "Ersatzpreis in Cent je kWh" : "Cent je kWh"; $("k-cth").textContent = m ? "Gilt, wenn das andere Plugin keinen Preis liefert" : "Mit Netzkosten, Abgaben und Steuer"; };
  $("k-mode").onchange = show; show();
  on("k-save", b => run(b, "save_price", { mode: $("k-mode").value, ct: val("k-ct"), topic: $("k-mode").value === "mqtt" ? val("k-topic") : "" }));
}
const appLink = () => `${D.base}/plugins/${FOLDER}/app.php?k=${D.config.app.key}`;
const phoneCard = () => { const a = D.config.app; return card("Handy-Seite", `<p>Eine eigene Seite für das Handy, ohne LoxBerry-Anmeldung. Sie zeigt „Ladegerät“, „Verlauf“ und „Info“, aber keine Einstellungen.</p>
  ${check("h-on", a.enabled, "Handy-Seite einschalten")}${check("h-ctl", a.control, "Darf die Wallbox steuern", "Ausgeschaltet kann man nur ansehen.")}
  <div class="ge-btns">${button("h-save", "Speichern")}</div>
  ${a.enabled ? `<div class="ge-share"><img id="h-qr" alt="QR-Code des Links" hidden><div><p>Mit der Kamera des Handys scannen oder den Link öffnen:</p><p><a id="h-link" data-ajax="false" target="_blank" rel="noopener" href="${esc(appLink())}">${esc(appLink())}</a></p>
    <div class="ge-btns">${button("h-copy", "Link kopieren", "off")}${button("h-new", "Neuen Link erzeugen", "off")}</div></div></div>
  <p class="ds-hint">Der Link gilt im Heimnetz, unterwegs per VPN. Wer ihn kennt, kann die Seite benutzen: Gib ihn nur Leuten in deinem Haushalt. Mit „Neuen Link erzeugen“ wird der alte ungültig.</p>` : ""}`); };
function bindPhone() {
  on("h-save", b => run(b, "save_app", { enabled: $("h-on").checked, control: $("h-ctl").checked }));
  on("h-new", b => { if (confirm("Neuen Link erzeugen? Der alte geht dann auf keinem Handy mehr.")) run(b, "new_app_key", {}, "Neuer Link gilt"); });
  on("h-copy", () => {                                     // navigator.clipboard is missing without https
    const t = document.createElement("textarea"); t.value = appLink(); t.style.cssText = "position:fixed;opacity:0"; document.body.append(t); t.select();
    const ok = document.execCommand("copy"); t.remove(); toast(ok ? "Link kopiert" : "Kopieren geht hier nicht, bitte den Link markieren", !ok);
  });
  if (D.config.app.enabled) api("app_qr").then(r => { const i = $("h-qr"); if (r.svg && i) { i.src = "data:image/svg+xml;base64," + r.svg; i.hidden = false; } });
}
const serviceCard = () => card("Dienst", `<p class="ds-label">${D.version ? "Version " + esc(D.version) + ", läuft" : D.stopped ? "Angehalten" : "Läuft nicht"}</p><div class="ge-btns">${button("v-re", D.version ? "Dienst neu starten" : "Dienst starten", "off")}${D.version ? button("v-stop", "Dienst anhalten", "off") : ""}${button("v-log", "Protokoll", "off")}</div><pre class="ge-log" id="v-out" hidden></pre>`);
function bindService() {
  on("v-re", b => run(b, "service", { what: "restart" }, "Dienst gestartet"));
  on("v-stop", b => run(b, "service", { what: "stop" }, "Dienst angehalten"));
  on("v-log", async () => { const r = await api("log"), o = $("v-out"); if (r.ok) { o.hidden = false; o.textContent = r.log || "(leer)"; o.scrollTop = o.scrollHeight; } });
}

async function load() {
  D = await api("get");
  if (D.ok && D.box_id !== BOX) choose(D.box_id);
  await draw();
}
async function draw() {
  if (PHONE && !D.ok) {
    const [head, text] = D.gone ? ["Link ungültig", "Dieser Link gilt nicht mehr. Hol dir im LoxBerry-Plugin unter „Einstellungen“ den aktuellen."] : D.updating ? ["Update läuft", "Das Plugin wird gerade aktualisiert. Die Seite kommt von selbst wieder."]
      : D.lost ? ["Keine Verbindung", "Der LoxBerry ist nicht erreichbar. Bist du im WLAN zu Hause oder per VPN verbunden?"] : ["Dienst läuft nicht", "Starte ihn im LoxBerry-Plugin unter „Einstellungen“."];
    root.innerHTML = `<div class="ge-hero"><div><h1 class="ge-lead">${head}</h1><p class="ge-sub">${text}</p></div>${wallbox("")}</div>`;
    return;
  }
  if (!D.ok) {
    root.innerHTML = `<h1 class="ge-lead">${D.updating ? "Das Plugin wird gerade aktualisiert" : D.stopped ? "Der Dienst ist angehalten" : "Der Dienst läuft nicht"}</h1>` + (D.updating ? "" : serviceCard());
    bindService();
    return;
  }
  await ({ overview, history: history_, info, loxone, settings })[TAB]();
  // more than one charger: a switch below the head of the page
  root.querySelectorAll(".ge-boxes").forEach(x => x.remove());
  if (D.chargers.length > 1 && TAB !== "settings") {
    (root.querySelector(":scope > .ge-total") || root.querySelector(":scope > .ge-top") || root.firstElementChild).insertAdjacentHTML("afterend", `<div class="ge-seg ge-boxes" role="group" aria-label="Lader">${D.chargers.map(b => `<button type="button" data-role="none" data-box="${b.id}" class="${b.id === D.box_id ? "on" : ""}" aria-pressed="${b.id === D.box_id}">${esc(b.title)}</button>`).join("")}</div>`);
    root.querySelectorAll("[data-box]").forEach(b => { b.onclick = () => { choose(Number(b.dataset.box)); open = ""; dirty = false; load(); }; });
  }
}
if (TAB !== "help") {
  load();
  // refreshes by itself, but never while somebody is typing. The settings page stays as it is
  setInterval(() => { const f = document.activeElement; if (TAB !== "settings" && TAB !== "help" && !dirty && !document.hidden && !(f && root.contains(f) && /INPUT|SELECT/.test(f.tagName))) load(); }, 4000);
}
if (PHONE) {
  document.querySelectorAll(".ge-tab").forEach(t => { t.onclick = e => { e.preventDefault(); go(t.dataset.tab); }; });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !dirty) load(); });      // back from another app: fresh values at once
}
// other page without loading: phone and demo
function go(tab) {
  TAB = tab; dirty = false;
  document.querySelectorAll(".ge-tab").forEach(x => { const on = x.dataset.tab === tab; x.classList.toggle("on", on); if (on) x.setAttribute("aria-current", "page"); else x.removeAttribute("aria-current"); });
  if (D) draw();
  scrollTo(0, 0);
}
