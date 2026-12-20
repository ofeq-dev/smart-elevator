"""GUI: a self-contained HTML replay of one or more runs (no install, any browser).

Each run is drawn as a building: one shaft per elevator, the cars moving with
the contract's kinematics, doors open in green, the number on board, and the
people waiting on each floor coloured by the car they were assigned. Several
runs on the same requests are shown side by side, like the course video's race.
"""

import json

from .core.allocators import floors_of
from . import metrics


def run_data(name, sim):
    cars = []
    for c in sim.cars:
        cars.append({
            "id": c.id,
            "speed": c.timing.speed,
            "accel": c.timing.accel,
            "moves": [[round(m[0], 3), m[1], round(m[2], 3), m[3]] for m in c.moves],
        })
    stops = [[s["elevator_id"], s["floor"], round(s["arrive_s"], 3), round(s["time_s"], 3),
              round(s["depart_s"], 3) if s["depart_s"] is not None else None] for s in sim.stops]
    # A person left behind by a full car calls again; that earlier attempt
    # ends when the new one starts. t0 is when the person first called.
    by_origin = {}
    for p in sim.passengers.values():
        by_origin.setdefault(p.origin, []).append(p)
    people = []
    for attempts in by_origin.values():
        attempts.sort(key=lambda q: q.t)
        t0 = attempts[0].t
        for i, p in enumerate(attempts):
            failed = p.failed and i + 1 < len(attempts)
            pick = attempts[i + 1].t if failed else p.pick_t
            people.append([p.id, round(p.t, 3), p.src, p.dst, p.car,
                           round(pick, 3) if pick is not None else None,
                           round(p.drop_t, 3) if p.drop_t is not None else None,
                           1 if failed else 0, round(t0, 3)])
    return {"name": name, "cars": cars, "stops": stops, "people": people,
            "summary": metrics.summarize(sim.rows, sim.stops)}


def write_html(path, config, sims):
    b = config["building"]
    floors = floors_of(b["floors"])
    data = {
        "building": b["name"],
        "floors": floors,
        "lobby": b.get("metadata", {}).get("lobby_floor"),
        "elevators": [e["id"] for e in b["elevators"]],
        "runs": [run_data(name, sim) for name, sim in sims.items()],
    }
    end = 0.0
    for r in data["runs"]:
        for p in r["people"]:
            if p[6] is not None:
                end = max(end, p[6])
        for s in r["stops"]:
            if s[4] is not None:
                end = max(end, s[4])
    data["end"] = end
    html = TEMPLATE.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")))
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Elevator replay</title>
<style>
:root { --bg:#fbfbfa; --fg:#1d1f21; --muted:#6b7075; --line:#d9dbdd; --shaft:#eef0f2;
        --car:#2f6fdb; --open:#1f9d55; --panel:#ffffff; color-scheme: light; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#16181b; --fg:#e6e7e8; --muted:#9aa0a6; --line:#33373c; --shaft:#22252a;
          --car:#5b93f0; --open:#3cc47c; --panel:#1d2024; color-scheme: dark; }
}
* { box-sizing: border-box; }
body { margin:0; padding:16px; background:var(--bg); color:var(--fg);
       font:14px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif; }
header { display:flex; flex-wrap:wrap; gap:12px; align-items:baseline; margin-bottom:12px; }
h1 { font-size:18px; margin:0; }
.muted { color:var(--muted); }
.controls { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:12px;
            position:sticky; top:0; background:var(--bg); padding:8px 0; z-index:1; }
button, select { font:inherit; padding:4px 10px; border:1px solid var(--line);
                 background:var(--panel); color:var(--fg); border-radius:6px; cursor:pointer; }
input[type=range] { flex:1; min-width:160px; }
.clock { font-variant-numeric: tabular-nums; min-width:90px; }
.runs { display:flex; flex-wrap:wrap; gap:16px; }
.run { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:10px; flex:1; min-width:260px; }
.run h2 { font-size:15px; margin:0 0 6px; }
.stats { display:grid; grid-template-columns:repeat(4, auto); gap:2px 14px; font-variant-numeric:tabular-nums; margin-bottom:8px; }
.stats b { font-weight:600; }
canvas { width:100%; display:block; }
table { border-collapse:collapse; margin-top:16px; font-variant-numeric:tabular-nums; }
th, td { padding:4px 10px; border-bottom:1px solid var(--line); text-align:right; }
th:first-child, td:first-child { text-align:left; }
.wrap { overflow-x:auto; }
</style>
</head>
<body>
<header>
  <h1 id="title">Elevator replay</h1>
  <span class="muted" id="sub"></span>
</header>
<div class="controls">
  <button id="play">Play</button>
  <select id="speed">
    <option>1</option><option>2</option><option selected>5</option><option>10</option><option>20</option><option>50</option>
  </select><span class="muted">× speed</span>
  <input type="range" id="slider" min="0" max="1000" value="0" step="1">
  <span class="clock" id="clock">0.0 s</span>
</div>
<div class="runs" id="runs"></div>
<div class="wrap"><table id="final"></table></div>
<p class="muted">Green outline: doors open. Number in a car: people on board. Dots on a floor: people waiting, coloured by their assigned car.
Total = request until the doors open at the destination (contract section 12).</p>
<script>
const D = /*DATA*/null;
const COLORS = ["#2f6fdb","#d9480f","#9c36b5","#0c8599","#c2255c","#e67700","#5f3dc4","#495057"];
const floors = D.floors, F = floors.length, fmin = floors[0];
document.getElementById("title").textContent = D.building;
document.getElementById("sub").textContent = D.runs.map(r => r.name).join(" vs ") + " · " +
  D.runs[0].people.filter(p => !p[0].includes("~")).length + " requests · " + D.elevators.length + " elevators";

function dist(d, v, a, tau) {
  d = Math.abs(d); if (tau <= 0 || d === 0) return 0;
  const tri = d < v*v/a, T = tri ? 2*Math.sqrt(d/a) : d/v + v/a;
  if (tau >= T) return d;
  if (!tri) { const ta = v/a;
    if (tau < ta) return 0.5*a*tau*tau;
    if (tau < T - ta) return 0.5*v*ta + v*(tau - ta);
  } else if (tau < T/2) return 0.5*a*tau*tau;
  const r = T - tau; return d - 0.5*a*r*r;
}

const views = D.runs.map((run, k) => {
  const el = document.createElement("div"); el.className = "run";
  el.innerHTML = `<h2>${run.name}</h2><div class="stats"></div><canvas></canvas>`;
  document.getElementById("runs").appendChild(el);
  const carIdx = {}; run.cars.forEach((c, i) => carIdx[c.id] = i);
  return { run, el, canvas: el.querySelector("canvas"), stats: el.querySelector(".stats"), carIdx };
});

function draw(t) {
  document.getElementById("clock").textContent = t.toFixed(1) + " s";
  for (const v of views) {
    const run = v.run, cv = v.canvas, nc = run.cars.length;
    const W = cv.clientWidth, rowH = Math.max(14, Math.min(34, 520 / F)), H = rowH * F + 24;
    const dpr = window.devicePixelRatio || 1;
    if (cv.width !== W*dpr || cv.height !== H*dpr) { cv.width = W*dpr; cv.height = H*dpr; cv.style.height = H + "px"; }
    const g = cv.getContext("2d"); g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,W,H);
    const css = getComputedStyle(document.documentElement);
    const col = n => css.getPropertyValue(n).trim();
    const labelW = 34, waitW = Math.max(60, W*0.28), shaftW = (W - labelW - waitW) / nc;
    const y = f => 5 + (floors[F-1] - f) * rowH;
    g.font = "11px system-ui, sans-serif"; g.textBaseline = "middle";
    for (const f of floors) {
      g.fillStyle = col("--muted"); g.fillText(String(f) + (f === D.lobby ? "L" : ""), 4, y(f) + rowH/2);
      g.strokeStyle = col("--line"); g.beginPath(); g.moveTo(labelW, y(f)+rowH); g.lineTo(W, y(f)+rowH); g.stroke();
    }
    // waiting people
    const waiting = {};
    let done = 0, sumTotal = 0, sumWait = 0, onTheWay = 0;
    const load = new Array(nc).fill(0);
    for (const p of run.people) {
      const [id, tr, src, dst, car, pk, dp, failed, t0] = p;
      if (tr > t) continue;
      if (failed) { if (t < pk) (waiting[src] = waiting[src] || []).push(car); continue; }
      if (pk === null || t < pk) { (waiting[src] = waiting[src] || []).push(car); }
      else if (dp === null || t < dp) { if (car in v.carIdx) load[v.carIdx[car]]++; onTheWay++; }
      else { done++; sumTotal += dp - t0; sumWait += pk - t0; }
    }
    for (const f in waiting) {
      const list = waiting[f], r = Math.min(4, rowH/5);
      list.forEach((car, i) => {
        const per = Math.floor((waitW - 10) / (2*r + 2)), row = Math.floor(i / per);
        if (row > 1) return;
        g.fillStyle = COLORS[(v.carIdx[car] ?? 0) % COLORS.length];
        g.beginPath(); g.arc(labelW + 6 + (i % per) * (2*r+2), y(+f) + rowH/2 + (row ? r+1 : -(r+1)) * (rowH > 18 ? 1 : 0), r, 0, 7); g.fill();
      });
      if (list.length > 0) { g.fillStyle = col("--muted"); g.fillText(list.length, labelW + waitW - 20, y(+f) + rowH/2); }
    }
    // shafts and cars
    run.cars.forEach((car, i) => {
      const x = labelW + waitW + i*shaftW;
      g.fillStyle = col("--shaft"); g.fillRect(x + 3, 5, shaftW - 6, rowH*F);
      let pos = car.initial;
      let moving = false;
      for (const m of car.moves) {
        if (t < m[0]) break;
        if (t <= m[2]) { const s = Math.sign(m[3]-m[1]); pos = m[1] + s*dist(m[3]-m[1], car.speed, car.accel, t-m[0]); moving = true; break; }
        pos = m[3];
      }
      let open = false;
      if (!moving) for (const s of run.stops) if (s[0] === car.id && s[3] <= t && (s[4] === null || t < s[4] - 0.0001)) { open = true; break; }
      const cy = 5 + (floors[F-1] - pos) * rowH;
      g.fillStyle = COLORS[i % COLORS.length];
      g.fillRect(x + 6, cy + 2, shaftW - 12, rowH - 4);
      if (open) { g.strokeStyle = col("--open"); g.lineWidth = 3; g.strokeRect(x + 4.5, cy + 0.5, shaftW - 9, rowH - 1); g.lineWidth = 1; }
      g.fillStyle = "#fff"; g.textAlign = "center";
      g.fillText(load[i], x + shaftW/2, cy + rowH/2);
      g.fillStyle = col("--muted"); g.fillText(car.id, x + shaftW/2, H - 8);
      g.textAlign = "left";
    });
    v.stats.innerHTML =
      `<span>arrived</span><b>${done}</b><span>riding</span><b>${onTheWay}</b>` +
      `<span>mean total</span><b>${done ? (sumTotal/done).toFixed(1) : "–"} s</b>` +
      `<span>mean wait</span><b>${done ? (sumWait/done).toFixed(1) : "–"} s</b>`;
  }
}

// initial floor of each car: first move's start, else first stop
for (const v of views) for (const car of v.run.cars) {
  car.initial = car.moves.length ? car.moves[0][1] : (v.run.stops.find(s => s[0] === car.id) || [0, floors[0]])[1];
}

const rows = [["method","served","wait","ride","total","p90","max","stops"]];
for (const r of D.runs) { const s = r.summary;
  rows.push([r.name, s.served, s.mean_wait.toFixed(1), s.mean_ride.toFixed(1), s.mean_total.toFixed(1),
             s.p90_total.toFixed(1), s.max_total.toFixed(1), s.stops]); }
document.getElementById("final").innerHTML = rows.map((r, i) =>
  "<tr>" + r.map(c => i ? `<td>${c}</td>` : `<th>${c}</th>`).join("") + "</tr>").join("");

let t = 0, playing = false, last = null;
const slider = document.getElementById("slider"), btn = document.getElementById("play");
slider.addEventListener("input", () => { t = D.end * slider.value / 1000; draw(t); });
btn.addEventListener("click", () => { playing = !playing; btn.textContent = playing ? "Pause" : "Play"; last = null; if (playing) requestAnimationFrame(tick); });
function tick(now) {
  if (!playing) return;
  if (last !== null) t = Math.min(D.end, t + (now - last) / 1000 * +document.getElementById("speed").value);
  last = now; slider.value = D.end ? Math.round(1000 * t / D.end) : 0; draw(t);
  if (t >= D.end) { playing = false; btn.textContent = "Play"; return; }
  requestAnimationFrame(tick);
}
window.addEventListener("resize", () => draw(t));
draw(0);
</script>
</body>
</html>
"""
