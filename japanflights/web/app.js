"use strict";
const $ = (id) => document.getElementById(id);
let state = null;
let editing = false;
const SECONDS_PER_CHECK = 22.5;

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  return r.json();
}

function money(n) {
  const cur = (state && state.settings && state.settings.currency) || "USD";
  try { return new Intl.NumberFormat(undefined, { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(n); }
  catch { return "$" + n; }
}
function niceDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
}
function ago(iso) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return mins + " min ago";
  const h = Math.round(mins / 60);
  return h < 24 ? h + " hr ago" : Math.round(h / 24) + " days ago";
}
function duration(seconds) {
  const h = seconds / 3600;
  if (h < 1) return "under an hour";
  if (h < 1.5) return "about an hour";
  if (h < 48) return "about " + Math.round(h) + " hours";
  return "about " + Math.round(h / 24) + " days";
}
function axisLabel(iso, withTime) {
  const d = new Date(iso);
  return withTime
    ? d.toLocaleString(undefined, { weekday: "short", hour: "numeric" })
    : d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 3500);
}

// ---------- rendering ----------
function render() {
  const st = state.status;
  const btn = $("toggle");
  btn.disabled = false;
  btn.textContent = st.running ? "Pause searching" : "Start searching";
  btn.classList.toggle("stop", st.running);
  $("message").textContent = st.message;
  const total = st.total || state.trip_count;
  const pct = total ? Math.min(100, (st.checked / total) * 100) : 0;
  $("bar").style.width = pct + "%";
  $("progress-text").textContent = total
    ? `${st.checked} of ${total} flight combinations checked this round` : "";
  $("low").textContent = state.all_time_low != null ? money(state.all_time_low) : "—";
  $("autostart").checked = state.autostart;
  renderDeals();
  renderChart();
  if (!editing) renderForm();
}

function renderDeals() {
  const body = $("deals").querySelector("tbody");
  body.innerHTML = "";
  $("deals").hidden = state.deals.length === 0;
  $("deals-empty").hidden = state.deals.length > 0;
  state.deals.forEach((d, i) => {
    const tr = document.createElement("tr");
    if (i === 0) tr.className = "best";
    const cells = [
      [money(d.price), "price"], [niceDate(d.depart)], [niceDate(d.ret)], [d.nights],
      [`${d.origin} → ${d.destination}`], [d.airline],
      [d.stops === 0 ? "Nonstop" : d.stops + (d.stops === 1 ? " stop" : " stops")], [ago(d.checked_at), "muted"],
    ];
    for (const [text, cls] of cells) {
      const td = document.createElement("td"); td.textContent = text; if (cls) td.className = cls; tr.appendChild(td);
    }
    const td = document.createElement("td");
    const a = document.createElement("a");
    a.href = d.url; a.target = "_blank"; a.rel = "noopener"; a.className = "view"; a.textContent = "View";
    td.appendChild(a); tr.appendChild(td);
    body.appendChild(tr);
  });
}

function renderChart() {
  const pts = state.history;
  const box = $("chart");
  if (!pts.length) { box.innerHTML = '<div class="muted">The chart appears once some prices are in.</div>'; return; }
  const W = 900, H = 260, L = 70, R = 20, T = 20, B = 40;
  const prices = pts.map((p) => p.cheapest);
  let lo = Math.min(...prices), hi = Math.max(...prices);
  if (hi === lo) { lo -= 50; hi += 50; }
  const pad = (hi - lo) * 0.15; lo = Math.max(0, lo - pad); hi += pad;
  const x = (i) => pts.length === 1 ? (L + W - R) / 2 : L + (i * (W - L - R)) / (pts.length - 1);
  const y = (v) => T + ((hi - v) * (H - T - B)) / (hi - lo);
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Cheapest price per round of searching");
  const el = (tag, attrs, text) => {
    const e = document.createElementNS(ns, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    svg.appendChild(e); return e;
  };
  for (let k = 0; k <= 3; k++) {
    const v = lo + ((hi - lo) * k) / 3;
    el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "#ece6dc" });
    el("text", { x: L - 10, y: y(v) + 4, "text-anchor": "end", "font-size": 13, fill: "#6b7280" }, money(Math.round(v)));
  }
  if (pts.length > 1) {
    el("polyline", { points: pts.map((p, i) => `${x(i)},${y(p.cheapest)}`).join(" "),
      fill: "none", stroke: "#c8102e", "stroke-width": 2.5, "stroke-linejoin": "round" });
  }
  const labelEvery = Math.ceil(pts.length / 8);
  const span = new Date(pts[pts.length - 1].started_at) - new Date(pts[0].started_at);
  const sameDayish = span < 2 * 86400000;
  pts.forEach((p, i) => {
    const c = el("circle", { cx: x(i), cy: y(p.cheapest), r: 5, fill: p.finished ? "#c8102e" : "#fff",
      stroke: "#c8102e", "stroke-width": 2 });
    const t = document.createElementNS(ns, "title");
    t.textContent = `${money(p.cheapest)} — ${new Date(p.started_at).toLocaleString()}${p.finished ? "" : " (in progress)"}`;
    c.appendChild(t);
    if (i % labelEvery === 0 || i === pts.length - 1) {
      el("text", { x: x(i), y: H - 14, "text-anchor": pts.length > 1 && i === pts.length - 1 ? "end" : "middle", "font-size": 12, fill: "#6b7280" },
        axisLabel(p.started_at, sameDayish));
    }
  });
  box.innerHTML = ""; box.appendChild(svg);
}

// ---------- form ----------
const KNOWN = ["HND", "NRT", "KIX"];
function renderForm() {
  const s = state.settings;
  $("form").hidden = !!s && !editing;
  $("edit").hidden = !s || editing;
  $("cancel").hidden = !s || !editing;
  if (s && !editing) {
    $("summary").textContent = `${s.origins.join(", ")} → ${s.destinations.join(", ")} · leave from ${niceDate(s.earliest_depart)}, back by ${niceDate(s.latest_return)} · ${s.min_nights}–${s.max_nights} nights · ${s.adults} traveller${s.adults > 1 ? "s" : ""}` + (s.alert_price ? ` · alert below ${money(s.alert_price)}` : "");
  } else {
    $("summary").textContent = s ? "" : "Tell me about the trip, then press Save trip.";
  }
}

function fillForm(s) {
  $("origins").value = s.origins.join(", ");
  document.querySelectorAll("input[name=dest]").forEach((c) => (c.checked = s.destinations.includes(c.value)));
  $("other-dest").value = s.destinations.filter((d) => !KNOWN.includes(d)).join(", ");
  $("earliest").value = s.earliest_depart; $("latest").value = s.latest_return;
  $("min-n").value = s.min_nights; $("max-n").value = s.max_nights; $("adults").value = s.adults;
  $("currency").value = s.currency; $("cabin").value = s.cabin; $("alert").value = s.alert_price ?? "";
}

function readForm() {
  const split = (v) => v.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean);
  const dests = [...document.querySelectorAll("input[name=dest]:checked")].map((c) => c.value)
    .concat(split($("other-dest").value));
  return {
    origins: split($("origins").value), destinations: [...new Set(dests.map((d) => d.toUpperCase()))],
    earliest_depart: $("earliest").value || null, latest_return: $("latest").value || null,
    min_nights: Number($("min-n").value) || 1, max_nights: Number($("max-n").value) || 1,
    adults: Number($("adults").value) || 1, currency: $("currency").value, cabin: $("cabin").value,
    alert_price: $("alert").value,
  };
}

function countTrips(s) {
  if (!s.earliest_depart || !s.latest_return) return 0;
  const day = 86400000;
  const a = Date.parse(s.earliest_depart), b = Date.parse(s.latest_return);
  let n = 0;
  for (let t = a; t <= b; t += day)
    for (let k = s.min_nights; k <= s.max_nights; k++) if (t + k * day <= b) n++;
  return n * Math.max(1, s.origins.length) * Math.max(1, s.destinations.length);
}

function updateEstimate() {
  const n = countTrips(readForm());
  $("estimate").textContent = n
    ? `This will check ${n.toLocaleString()} flight combinations. One full round takes ${duration(n * SECONDS_PER_CHECK)}, then it starts again.`
    : "";
}

$("form").addEventListener("input", updateEstimate);
$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await api("/api/settings", readForm());
  const ul = $("problems");
  ul.innerHTML = "";
  if (!res.ok) {
    res.problems.forEach((p) => { const li = document.createElement("li"); li.textContent = p; ul.appendChild(li); });
    ul.hidden = false; return;
  }
  ul.hidden = true; editing = false;
  await refresh();
  toast("Trip saved!" + (state.status.running ? " Searching with the new details." : " Press Start searching."));
});
$("edit").addEventListener("click", () => {
  editing = true; fillForm(state.settings); renderForm(); updateEstimate(); $("origins").focus();
});
$("cancel").addEventListener("click", () => { editing = false; $("problems").hidden = true; renderForm(); });

$("toggle").addEventListener("click", async () => {
  if (state.status.running) { await api("/api/stop", {}); }
  else {
    const res = await api("/api/start", {});
    if (!res.ok) { toast(res.problems[0]); if (!state.settings) $("origins").focus(); }
  }
  refresh();
});
$("autostart").addEventListener("change", async (e) => {
  await api("/api/autostart", { enabled: e.target.checked });
  toast(e.target.checked ? "It will start by itself when your computer turns on." : "It won't start by itself anymore.");
});

async function refresh() {
  try {
    state = await api("/api/state");
    render();
  } catch {
    $("message").textContent = "The app isn't running. Open Japan Flight Finder again to keep searching.";
    $("toggle").disabled = true;
  }
}

refresh();
setInterval(refresh, 5000);
