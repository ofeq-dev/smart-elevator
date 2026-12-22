"""The GUI: one self-contained HTML page that replays finished runs side by side (ADR 0001).

Each method gets a building section: shafts, cars moving between floors, doors, waiting
Passengers on the landings, and notches marking where each car's riders are going. The page
needs no network and no install.
"""
import json

from elevator.core.capacity import capacity
from elevator.core.floors import served_floors

COLORS = ["#9A7B4F", "#4F6D8F", "#0F7B6C", "#7A4F8F", "#8F4F5E", "#5E7A3A"]
METHOD_COLORS = {"nearest": "#9A7B4F", "eta": "#4F6D8F", "etd": "#0F7B6C"}


def _passengers(rows):
    """One entry per Passenger: first Request to final Drop-off (ADR 0003)."""
    journeys = {}
    for r in rows:
        pid = r["request_id"].split(".")[0]
        j = journeys.setdefault(pid, {"id": pid, "src": r["src"], "dst": r["dst"], "t0": None,
                                      "pick": None, "drop": None, "eid": None, "requests": 0})
        if r["event"] == "ASSIGN":
            j["requests"] += 1
            if j["t0"] is None or r["time_s"] < j["t0"]:
                j["t0"] = r["time_s"]
        elif r["event"] == "PICKUP":
            j["pick"], j["eid"] = r["time_s"], r["elevator_id"]
        elif r["event"] == "DROPOFF":
            j["drop"] = r["time_s"]
    return sorted(journeys.values(), key=lambda j: (j["t0"], j["id"]))


def _color(name, i):
    return METHOD_COLORS.get(name.lower(), COLORS[i % len(COLORS)])


def build_payload(config, runs):
    """The data the page replays. runs: list of (method name, Run)."""
    building = config["building"]
    floors = sorted(served_floors(building["floors"]))
    elevators = []
    for e in building["elevators"]:
        elevators.append({
            "id": e["id"], "floors": sorted(served_floors(e["floors"])),
            "initial": e["initial_floor"], "v": e["max_speed_floors_per_s"],
            "a": e["acceleration_floors_per_s2"], "doorOpen": e["door_open_s"],
            "doorClose": e["door_close_s"], "capacity": capacity(e)})
    out_runs = []
    end = 0.0
    for i, (name, run) in enumerate(runs):
        traces = {}
        for eid, trace in run.trace.items():
            traces[eid] = {
                "moves": [[m["start_s"], m["end_s"], m["from"], m["to"]] for m in trace["moves"]],
                "stops": [{"floor": s["floor"], "arrive": s["arrive_s"], "open": s["open_s"],
                           "close": s["close_s"], "boarded": s["boarded"],
                           "alighted": s["alighted"], "left": s["left_behind"]}
                          for s in trace["stops"]]}
            for s in trace["stops"]:
                end = max(end, s["close_s"])
        passengers = _passengers(run.rows)
        for p in passengers:
            end = max(end, p["drop"] or 0.0)
        out_runs.append({"name": name, "color": _color(name, i), "passengers": passengers,
                         "elevators": traces})
    metadata = building.get("metadata", {})
    return {"building": {"name": building["name"], "floors": floors,
                         "lobby": metadata.get("lobby_floor", 0)},
            "elevators": elevators, "end": end, "runs": out_runs}


def write_html(path, config, runs):
    """Write the replay page for one or more (method name, Run) pairs."""
    data = json.dumps(build_payload(config, runs), separators=(",", ":"), ensure_ascii=False)
    data = data.replace("</", "<\\/")
    title = "Elevator race: %s" % config["building"]["name"]
    page = PAGE.replace("__TITLE__", _escape(title)).replace("__DATA__", data)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)


def _escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root {
  --paper: #E6EAE8;
  --sheet: #F3F5F4;
  --ink: #23313E;
  --ink-soft: #5B6A76;
  --rule: #C3CCCA;
  --well: #D9DFDD;
  --signage: "Bahnschrift", "DIN Alternate", "DIN 2014", "Barlow", "Roboto Condensed",
             "Arial Narrow", sans-serif;
}
* { box-sizing: border-box; }
html, body { margin: 0; background: var(--paper); color: var(--ink); }
body { font: 15px/1.45 var(--signage); padding: 20px clamp(16px, 3vw, 40px) 32px; }
header { display: flex; flex-wrap: wrap; align-items: end; gap: 12px 32px;
         justify-content: space-between; margin-bottom: 18px; }
h1 { font-size: 30px; line-height: 1.1; font-weight: 600; margin: 0; letter-spacing: -0.01em; }
.sub { color: var(--ink-soft); margin: 4px 0 0; }
.controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
button, select {
  font: inherit; color: var(--ink); background: var(--sheet); border: 1px solid var(--rule);
  border-radius: 6px; padding: 6px 12px; cursor: pointer; min-height: 36px;
}
button:hover, select:hover { border-color: var(--ink-soft); }
button:focus-visible, select:focus-visible, input:focus-visible {
  outline: 2px solid var(--ink); outline-offset: 2px; }
#play { min-width: 92px; font-weight: 600; }
.clock { font-variant-numeric: tabular-nums; font-size: 22px; min-width: 88px; text-align: right; }
.race { display: grid; gap: 16px;
        grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); }
.panel { background: var(--sheet); border: 1px solid var(--rule); border-radius: 10px;
         padding: 14px 14px 10px; border-top: 5px solid var(--method); }
.panel h2 { margin: 0; font-size: 20px; font-weight: 600; color: var(--method); }
.stats { display: grid; grid-template-columns: auto auto auto; gap: 2px 18px; margin: 8px 0 10px;
         font-variant-numeric: tabular-nums; }
.stat b { display: block; font-size: 24px; font-weight: 600; line-height: 1.1; }
.stat span { color: var(--ink-soft); font-size: 13px; }
.stat.lead b { font-size: 30px; }
canvas { display: block; width: 100%; }
.timeline { margin-top: 18px; display: flex; align-items: center; gap: 14px; }
.timeline input { flex: 1; accent-color: var(--ink); min-width: 0; }
.legend { color: var(--ink-soft); font-size: 13px; margin-top: 10px; display: flex;
          flex-wrap: wrap; gap: 6px 20px; }
.legend i { display: inline-block; vertical-align: middle; margin-right: 6px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--ink); }
.notch { width: 12px; height: 3px; background: var(--ink); }
.car { width: 12px; height: 14px; border: 2px solid var(--ink); border-radius: 2px; }
.winner { font-size: 13px; margin-left: 8px; padding: 1px 8px; border-radius: 99px;
          background: var(--method); color: #fff; font-weight: 600; vertical-align: middle; }
@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto; } }
</style>
</head>
<body>
<header>
  <div>
    <h1 id="title"></h1>
    <p class="sub" id="subtitle"></p>
  </div>
  <div class="controls">
    <button id="play" type="button" aria-label="Play">Play</button>
    <label>Speed
      <select id="speed">
        <option value="1">1×</option><option value="4">4×</option>
        <option value="16" selected>16×</option><option value="64">64×</option>
      </select>
    </label>
    <button id="restart" type="button">Restart</button>
    <span class="clock" id="clock" aria-live="off">0:00</span>
  </div>
</header>
<main class="race" id="race"></main>
<div class="timeline">
  <input type="range" id="scrub" min="0" max="1000" value="0" step="1"
         aria-label="Time in the run">
</div>
<p class="legend">
  <span><i class="car"></i>Elevator, with its load</span>
  <span><i class="dot"></i>Passenger waiting on a landing</span>
  <span><i class="notch"></i>Where riders are going</span>
  <span>Journey time runs from a Passenger's first call to arrival.</span>
</p>
<script type="application/json" id="replay-data">__DATA__</script>
<script>
"use strict";
const DATA = JSON.parse(document.getElementById("replay-data").textContent);
const floors = DATA.building.floors;
const lowest = floors[0], highest = floors[floors.length - 1];
const nFloors = highest - lowest + 1;
const END = Math.max(DATA.end, 1);

document.getElementById("title").textContent =
  DATA.runs.length > 1 ? "Elevator race" : "Elevator replay: " + DATA.runs[0].name;
const nReq = DATA.runs.length ? DATA.runs[0].passengers.length : 0;
document.getElementById("subtitle").textContent =
  DATA.building.name + ", " + nFloors + " floors, " + DATA.elevators.length +
  " elevators, " + nReq + " passengers, the same calls for every method";

// Kinematics: the contract's motion model, as in the simulator.
function travelTime(d, v, a) {
  d = Math.abs(d);
  if (d === 0) return 0;
  return d >= v * v / a ? d / v + v / a : 2 * Math.sqrt(d / a);
}
function distanceAt(d, v, a, tau) {
  d = Math.abs(d);
  const total = travelTime(d, v, a);
  if (tau <= 0) return 0;
  if (tau >= total) return d;
  if (d >= v * v / a) {
    const ramp = v / a;
    if (tau < ramp) return 0.5 * a * tau * tau;
    if (tau <= total - ramp) return v * tau - v * v / (2 * a);
  } else if (tau < total / 2) return 0.5 * a * tau * tau;
  const left = total - tau;
  return d - 0.5 * a * left * left;
}
function lastAtOrBefore(list, t, key) {  // binary search on a sorted list
  let lo = 0, hi = list.length - 1, found = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (key(list[mid]) <= t) { found = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return found;
}

function carAt(spec, trace, t) {
  const moves = trace.moves;
  let pos = spec.initial;
  const i = lastAtOrBefore(moves, t, m => m[0]);
  if (i >= 0) {
    const [start, end, from, to] = moves[i];
    if (t < end) pos = from + Math.sign(to - from) * distanceAt(to - from, spec.v, spec.a, t - start);
    else pos = to;
  }
  let doors = 0;
  const j = lastAtOrBefore(trace.stops, t, s => s.arrive);
  if (j >= 0) {
    const s = trace.stops[j];
    if (t < s.close) {
      if (t < s.open) doors = (t - s.arrive) / Math.max(s.open - s.arrive, 1e-6);
      else if (t > s.close - spec.doorClose) doors = (s.close - t) / Math.max(spec.doorClose, 1e-6);
      else doors = 1;
    }
  }
  return { pos, doors: Math.max(0, Math.min(1, doors)) };
}

// Per-run state at time t.
function snapshot(run, t) {
  let served = 0, total = 0, waiting = 0;
  const waitingAt = new Map(), riders = new Map();
  for (const p of run.passengers) {
    if (p.t0 > t) continue;
    if (p.drop !== null && p.drop <= t) { served++; total += p.drop - p.t0; continue; }
    if (p.pick === null || p.pick > t) {
      waiting++;
      waitingAt.set(p.src, (waitingAt.get(p.src) || 0) + 1);
    } else {
      if (!riders.has(p.eid)) riders.set(p.eid, []);
      riders.get(p.eid).push(p.dst);
    }
  }
  return { served, waiting, mean: served ? total / served : null, waitingAt, riders };
}
function finalMean(run) {
  const done = run.passengers.filter(p => p.drop !== null);
  return done.length ? done.reduce((s, p) => s + p.drop - p.t0, 0) / done.length : Infinity;
}
const best = DATA.runs.length > 1
  ? DATA.runs.reduce((a, b) => (finalMean(b) < finalMean(a) ? b : a)) : null;

// Panels
const race = document.getElementById("race");
const panels = DATA.runs.map(run => {
  const el = document.createElement("section");
  el.className = "panel";
  el.style.setProperty("--method", run.color);
  el.innerHTML =
    '<h2></h2>' +
    '<div class="stats">' +
    '<div class="stat lead"><b data-k="mean">–</b><span>mean journey, s</span></div>' +
    '<div class="stat"><b data-k="served">0</b><span>arrived</span></div>' +
    '<div class="stat"><b data-k="waiting">0</b><span>waiting</span></div>' +
    '</div><canvas role="img"></canvas>';
  el.querySelector("h2").textContent = run.name;
  el.querySelector("canvas").setAttribute("aria-label",
    "Building section for " + run.name + ": elevators moving between floors");
  race.appendChild(el);
  return { run, el, canvas: el.querySelector("canvas"),
           mean: el.querySelector('[data-k="mean"]'), served: el.querySelector('[data-k="served"]'),
           waiting: el.querySelector('[data-k="waiting"]'), h2: el.querySelector("h2") };
});

function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
const INK = css("--ink"), SOFT = css("--ink-soft"), RULE = css("--rule"), WELL = css("--well");
const FONT = css("--signage");

function draw(panel, t) {
  const { run, canvas } = panel;
  const dpr = window.devicePixelRatio || 1;
  const width = canvas.clientWidth;
  const rowH = Math.max(14, Math.min(30, Math.floor(560 / nFloors)));
  const height = rowH * nFloors + 26;
  if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.height = height + "px";
  }
  const g = canvas.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, width, height);

  const snap = snapshot(run, t);
  const labelW = 30, landingW = Math.max(54, Math.min(110, width * 0.26));
  const shaftsX = labelW + landingW;
  const shaftW = (width - shaftsX - 4) / DATA.elevators.length;
  const yOf = f => 4 + (highest - f) * rowH;  // top of the floor's row

  // Floors: lines and numbers
  g.font = "13px " + FONT;
  g.textBaseline = "middle";
  for (let f = lowest; f <= highest; f++) {
    const y = yOf(f);
    g.strokeStyle = RULE; g.lineWidth = 1;
    g.beginPath(); g.moveTo(labelW, y + rowH + 0.5); g.lineTo(width, y + rowH + 0.5); g.stroke();
    g.fillStyle = f === DATA.building.lobby ? INK : SOFT;
    g.font = (f === DATA.building.lobby ? "600 13px " : "13px ") + FONT;
    g.textAlign = "right";
    g.fillText(String(f), labelW - 8, y + rowH / 2);
    // Waiting passengers on the landing
    const n = snap.waitingAt.get(f) || 0;
    if (n) {
      const r = Math.min(3.5, rowH / 5), step = r * 2 + 2;
      const fit = Math.max(1, Math.floor((landingW - 26) / step));
      g.fillStyle = INK;
      for (let k = 0; k < Math.min(n, fit); k++) {
        g.beginPath();
        g.arc(shaftsX - 8 - k * step, y + rowH / 2, r, 0, Math.PI * 2);
        g.fill();
      }
      if (n > fit) {
        g.textAlign = "left";
        g.font = "600 12px " + FONT;
        g.fillText("+" + (n - fit), labelW + 2, y + rowH / 2);
      }
    }
  }

  // Shafts, rider destinations, cars
  DATA.elevators.forEach((spec, i) => {
    const x = shaftsX + i * shaftW + shaftW * 0.18, w = shaftW * 0.64;
    const served = new Set(spec.floors);
    g.fillStyle = WELL;
    for (let f = lowest; f <= highest; f++) {
      if (served.has(f)) g.fillRect(x, yOf(f) + 1, w, rowH - 1);
    }
    for (const dst of snap.riders.get(spec.id) || []) {
      g.fillStyle = run.color;
      g.fillRect(x - 5, yOf(dst) + rowH / 2 - 1.5, 5, 3);
      g.fillRect(x + w, yOf(dst) + rowH / 2 - 1.5, 5, 3);
    }
    const trace = run.elevators[spec.id] || { moves: [], stops: [] };
    const car = carAt(spec, trace, t);
    const cy = 4 + (highest - car.pos) * rowH;
    const load = (snap.riders.get(spec.id) || []).length;
    g.fillStyle = run.color;
    g.fillRect(x, cy + 1, w, rowH - 1);
    if (car.doors > 0) {  // the doors part from the middle
      const gap = (w - 4) * car.doors;
      g.fillStyle = "#F3F5F4";
      g.fillRect(x + w / 2 - gap / 2, cy + 3, gap, rowH - 5);
    }
    if (load && rowH >= 14) {
      g.fillStyle = car.doors > 0.5 ? INK : "#fff";
      g.font = "600 " + Math.min(14, rowH - 3) + "px " + FONT;
      g.textAlign = "center";
      g.fillText(String(load), x + w / 2, cy + rowH / 2 + 0.5);
    }
    g.fillStyle = SOFT;
    g.font = "12px " + FONT;
    g.textAlign = "center";
    g.fillText(spec.id, x + w / 2, 4 + nFloors * rowH + 12);
  });

  panel.mean.textContent = snap.mean === null ? "–" : snap.mean.toFixed(1);
  panel.served.textContent = snap.served + "/" + run.passengers.length;
  panel.waiting.textContent = String(snap.waiting);
  const done = t >= END;
  const badge = panel.h2.querySelector(".winner");
  if (done && best === run && !badge) {
    const b = document.createElement("span");
    b.className = "winner"; b.textContent = "fastest";
    panel.h2.appendChild(b);
  } else if (!done && badge) badge.remove();
}

// Playback
let t = 0, playing = false, last = null;
const playBtn = document.getElementById("play"), speedSel = document.getElementById("speed");
const scrub = document.getElementById("scrub"), clock = document.getElementById("clock");
function fmt(s) {
  s = Math.floor(s);
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = s % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(sec).padStart(2, "0");
}
function render() {
  panels.forEach(p => draw(p, t));
  clock.textContent = fmt(t);
  scrub.value = String(Math.round((t / END) * 1000));
}
function setPlaying(on) {
  playing = on && t < END;
  playBtn.textContent = playing ? "Pause" : (t >= END ? "Replay" : "Play");
  playBtn.setAttribute("aria-label", playBtn.textContent);
  last = null;
  if (playing) requestAnimationFrame(tick);
}
function tick(now) {
  if (!playing) return;
  if (last !== null) t = Math.min(END, t + ((now - last) / 1000) * Number(speedSel.value));
  last = now;
  render();
  if (t >= END) { setPlaying(false); return; }
  requestAnimationFrame(tick);
}
playBtn.addEventListener("click", () => {
  if (t >= END) t = 0;
  setPlaying(!playing);
});
document.getElementById("restart").addEventListener("click", () => { t = 0; render(); setPlaying(true); });
scrub.addEventListener("input", () => { t = (Number(scrub.value) / 1000) * END; render(); setPlaying(playing); });
document.addEventListener("keydown", e => {
  if (e.target.tagName === "SELECT" || e.target.tagName === "INPUT") return;
  if (e.key === " ") { e.preventDefault(); playBtn.click(); }
  if (e.key === "ArrowRight") { t = Math.min(END, t + 10); render(); }
  if (e.key === "ArrowLeft") { t = Math.max(0, t - 10); render(); }
});
window.addEventListener("resize", render);
render();
setPlaying(!window.matchMedia("(prefers-reduced-motion: reduce)").matches);
</script>
</body>
</html>
"""
