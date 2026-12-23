"use strict";
const DATA = JSON.parse(document.getElementById("data").textContent);
const STILL = matchMedia("(prefers-reduced-motion: reduce)").matches;
const $ = id => document.getElementById(id);
const round = Math.round;
const text = (x, y, cls, words) => `<text x="${x}" y="${y}" class="${cls}">${words}</text>`;
const bar = (x, y, w, h, fill) =>
  `<rect x="${x}" y="${y}" width="${Math.max(0, w)}" height="${h}" fill="var(--${fill})"/>`;
const count = n => ["no", "one", "two", "three", "four", "five", "six", "seven", "eight",
                    "nine"][n] || String(n);
const capital = s => s[0].toUpperCase() + s.slice(1);

// The example call --------------------------------------------------------------------------
const { src: FROM, dst: TO } = DATA.call;
const cars = DATA.elevators;
const pick = name => cars.find(c => c.id === DATA.picks[name]);
const nearest = pick("nearest"), eta = pick("eta"), etd = pick("etd");
const goingUp = nearest.onboard.filter(f => f !== nearest.floor).length;
const slowed = [...new Set(eta.waiting.map(w => w[1]))].join(" and ");

// Slides ------------------------------------------------------------------------------------
// on: the chosen elevator. show: the number under each one. ride: play the journey.
const SLIDES = [
  { name: "The question", label: "Smart elevator",
    headline: `You want floor ${TO}. Which elevator should come?`,
    body: ["The system must choose now, and it can't change its mind."] },
  { name: "Nearest: the rule", label: "Nearest", on: nearest, show: "distance",
    headline: "Picks the closest.",
    body: [`${nearest.id} is only ${nearest.distance} floors away.`] },
  { name: "Nearest: what happens", label: "Nearest", on: nearest, ride: true,
    headline: "But it's going the other way.",
    body: [`${nearest.id} takes ${count(goingUp)} people up first.`,
           `You wait ${round(nearest.wait)} seconds.`] },
  { name: "ETA: the rule", label: "ETA", on: eta, show: "wait",
    headline: "Picks the first to arrive.",
    body: [`${eta.id} can be here in ${round(eta.wait)} seconds.`] },
  { name: "ETA: what happens", label: "ETA", on: eta, ride: true, slows: true,
    headline: "But you slow others down.",
    body: [`${capital(count(eta.waiting.length))} people are going to floors ${slowed}.`,
           `Your stop costs them ${round(eta.delay)} seconds between them.`] },
  { name: "ETD: the rule", label: "ETD", on: etd, show: "cost",
    headline: "Counts everyone's time.",
    body: ["Your journey, plus the delay you cause other people.",
           `${etd.id} has the lowest total.`] },
  { name: "ETD: what happens", label: "ETD", on: etd, ride: true,
    headline: `It was stopping at ${TO} anyway.`,
    body: [`Sharing that stop costs the others only ${round(etd.delay)} seconds between them.`] },
  { name: "The whole rush", label: "All three", figure: "rush",
    headline: `Now repeat that for ${DATA.rush.calls} calls.`,
    body: ["The average time from call to arrival, over a 20-minute morning rush."] },
  { name: "The real board", label: "ESP32", figure: "board",
    headline: "The same code runs on a real board.",
    body: [`It answered ${DATA.board.calls.length} calls over Wi-Fi, in about ` +
           `${(DATA.board.mean_ms / 1000).toFixed(1)} seconds each.`,
           "Every answer matched the PC's."] },
  { name: "Results", label: "Results", figure: "traffic",
    headline: "ETD wins on every kind of traffic.",
    body: [`It beats ETA by ${DATA.gain.low}–${DATA.gain.high}% in ${count(DATA.gain.cases)} ` +
           "of ten cases, across two buildings."],
    note: "Chart: average seconds from call to arrival in the 13-floor office, " +
          "an hour of traffic, five seeds." }];

// Motion: the simulator's kinematics, along the allocator's own predicted stops ---------------
const { v: SPEED, a: ACCEL, open: DOORS } = DATA.motion;
function moveTime(d) {
  return d >= SPEED * SPEED / ACCEL ? d / SPEED + SPEED / ACCEL : 2 * Math.sqrt(d / ACCEL);
}
function covered(d, t) {
  const total = moveTime(d), ramp = Math.min(SPEED / ACCEL, total / 2);
  if (t <= 0) return 0;
  if (t >= total) return d;
  if (t < ramp) return ACCEL * t * t / 2;
  if (t > total - ramp) return d - ACCEL * (total - t) * (total - t) / 2;
  return ACCEL * ramp * ramp / 2 + ACCEL * ramp * (t - ramp);
}
function floorAt(car, t) {
  let pos = car.floor;
  for (const [floor, opens] of car.stops) {
    const d = Math.abs(floor - pos), arrives = opens - DOORS, leaves = arrives - moveTime(d);
    if (t >= arrives) { pos = floor; continue; }
    // Already on its way when the call came: cover what is left at an even pace.
    const done = leaves < 0 ? d * Math.max(0, t) / arrives : covered(d, t - leaves);
    return pos + Math.sign(floor - pos) * done;
  }
  return pos;
}
const opensAt = (car, floor) => {
  const stop = car.stops.find(s => s[0] === floor);
  return stop ? stop[1] : Infinity;
};

// The building ------------------------------------------------------------------------------
const FLOOR = 58, GROUND = 816, CAR = 122, LEFT = 140, RIGHT = 1204, YOU = 40;
const yOf = f => GROUND - f * FLOOR;
const xOf = car => 275 + cars.indexOf(car) * 250;
const person = (x, y, h, fill) =>
  `<g transform="translate(${x} ${y}) scale(${h / 50})" fill="var(--${fill})" ` +
  'stroke="var(--ground)" stroke-width="2.5">' +
  '<path d="M-11 0V-17a11 11 0 0 1 22 0V0z"/><circle cy="-39" r="10"/></g>';

function buildBuilding() {
  let out = "";
  for (let f = 0; f <= 12; f++) {
    out += bar(LEFT, yOf(f) - (f ? 1 : 3), RIGHT - LEFT, f ? 2 : 6, f ? "line" : "ink") +
      text(LEFT - 20, yOf(f) - 18, "name end" + (f === TO ? " you" : ""), f);
  }
  for (const car of cars) {
    const x = xOf(car);
    out += `<g class="elevator" id="shaft-${car.id}">` +
      bar(x - CAR / 2 - 7, yOf(13), CAR + 14, FLOOR * 13 - 3, "shaft") +
      `<g id="car-${car.id}"></g></g>` + text(x, yOf(13) - 16, "name mid", car.id)
        .replace("<text", `<text id="name-${car.id}"`);
  }
  $("building").innerHTML = out + '<g id="values"></g><g id="you"></g>';
}

function drawCar(car, slide, t) {
  const x = xOf(car), y = yOf(floorAt(car, t)), chosen = slide.on === car;
  const riding = car.onboard.filter(f => t < opensAt(car, f));
  const waiting = {};
  for (const [src, dst] of car.waiting) {
    if (t < opensAt(car, src)) waiting[src] = (waiting[src] || 0) + 1;
    else if (t < opensAt(car, dst)) riding.push(dst);
  }
  const withYou = chosen && slide.ride && t >= opensAt(car, FROM) && t < opensAt(car, TO);
  const n = riding.length + (withYou ? 1 : 0), gap = Math.min(26, (CAR - 34) / Math.max(1, n - 1));
  const others = chosen && slide.slows && t >= opensAt(car, FROM) ? "delay" : "others";
  let out = `<rect x="${x - CAR / 2}" y="${y - FLOOR + 3}" width="${CAR}" height="${FLOOR - 6}" ` +
    `rx="4" fill="var(--shaft)" stroke="var(--${chosen ? "you" : "ink"})" ` +
    `stroke-width="${chosen ? 6 : 3}"/>`;
  for (let k = 0; k < n; k++) {
    out += person(x + (k - (n - 1) / 2) * gap, y - 6, 41, withYou && k === n - 1 ? "you" : others);
  }
  for (const floor in waiting) {
    for (let k = 0; k < waiting[floor]; k++) {
      out += person(x + CAR / 2 + 24 + k * 24, yOf(floor) - 3, 41, "others");
    }
  }
  if (!slide.ride) {  // standing still: an arrow shows where it is heading
    const next = car.stops.find(s => s[0] !== car.floor), up = next[0] > car.floor;
    out += `<path d="M${x - 13} ${up ? y - FLOOR - 12 : y + 12}h26l-13 ${up ? -17 : 17}z" ` +
      `fill="var(--${chosen ? "you" : "others"})"/>`;
  }
  $("car-" + car.id).innerHTML = out;
}

function drawYou(slide, t) {
  const car = slide.ride ? slide.on : null;
  if (car && t >= opensAt(car, FROM)) {
    $("you").innerHTML = t < opensAt(car, TO) ? ""
      : person(xOf(car) + CAR / 2 + 30, yOf(TO) - 3, 64, "you");
  } else {
    $("you").innerHTML = person(YOU, yOf(FROM) - 3, 64, "you") +
      text(YOU, yOf(FROM) - 81, "name mid you", "You");
  }
}

function value(car, slide, t) {
  const x = xOf(car), chosen = slide.on === car ? " you" : "";
  const number = (big, small) => text(x, GROUND + 82, "big mid" + chosen, big) +
    text(x, GROUND + 124, "small mid", small);
  if (slide.ride) {
    if (!chosen) return "";
    const picked = opensAt(car, FROM), arrived = opensAt(car, TO);
    if (t < picked) return number(round(t) + " s", "waiting");
    if (t < arrived) return number(round(t - picked) + " s", "riding");
    return number(round(arrived) + " s", "from call to arrival");
  }
  if (slide.show === "distance") return number(car.distance, "floors away");
  if (slide.show === "wait") return number(round(car.wait) + " s", "to reach you");
  if (slide.show !== "cost") return "";
  const scale = 2.8, left = x - CAR / 2, own = (car.wait + car.ride) * scale;
  return `<g opacity="${chosen ? 1 : .55}">` + bar(left, GROUND + 26, own, 34, "you") +
    bar(left + own, GROUND + 26, car.delay * scale, 34, "delay") + "</g>" +
    text(left, GROUND + 126, "big" + chosen, round(car.cost) + " s");
}

function drawBuilding(slide, t) {
  for (const car of cars) {
    drawCar(car, slide, slide.on === car ? t : 0);  // only the chosen one moves
    const dim = slide.on && slide.on !== car ? (slide.show ? .6 : .28) : 1;
    $("shaft-" + car.id).style.opacity = dim;
    $("name-" + car.id).classList.toggle("you", slide.on === car);
  }
  $("values").innerHTML = cars.map(car => value(car, slide, t)).join("");
  drawYou(slide, t);
}

// The other figures -------------------------------------------------------------------------
function buildRush() {
  const means = DATA.rush.means, scale = 680 / means.nearest;
  $("rush").innerHTML = [["Nearest", "nearest"], ["ETA", "eta"], ["ETD", "etd"]].map(([name, key], i) => {
    const y = 170 + i * 200, w = means[key] * scale, you = key === "etd" ? " you" : "";
    return text(330, y + 86, "big end" + you, name) + bar(360, y, w, 124, you ? "you" : "others") +
      text(360 + w + 22, y + 86, "big" + you, round(means[key]) + " s");
  }).join("");
}

function buildTraffic() {
  const scale = 600 / Math.max(...DATA.traffic.map(r => r[2]));
  $("traffic").innerHTML = text(1204, 70, "small end", "Nearest") +
    DATA.traffic.map(([name, near, eta, etd], i) => {
      const y = 96 + i * 158;
      return text(260, y + 72, "row end", name) + bar(290, y, eta * scale, 56, "others") +
        bar(290, y + 60, etd * scale, 56, "you") +
        text(306, y + 40, "row", i ? "" : "ETA") + text(306, y + 100, "row white", i ? "" : "ETD") +
        text(302 + eta * scale, y + 42, "row", eta.toFixed(1)) +
        text(302 + etd * scale, y + 102, "row you", etd.toFixed(1)) +
        text(1204, y + 72, "row end", near.toFixed(1)).replace("<text", '<text opacity=".75"');
    }).join("");
}

// Replays the board's answers in the order and at the pace they came back.
function drawBoard(t) {
  const calls = DATA.board.calls, back = calls.filter(c => c.sent_s + c.latency_ms / 1000 <= t);
  const last = back[back.length - 1], base = 800, scale = .3;
  let out = "";
  if (last) {
    out = text(180, 130, "row", `Call ${back.length} of ${calls.length}`) +
      text(180, 200, "big", `Floor ${last.src} to ${last.dst}`) +
      text(180, 262, "small", `answered in ${round(last.latency_ms)} ms`) +
      text(760, 270, "huge", last.elevator_id);
  }
  const mean = base - DATA.board.mean_ms * scale;
  back.forEach((c, i) => {
    const h = c.latency_ms * scale;
    out += bar(180 + i * 17, base - h, 12, h, c === last ? "you" : "others");
  });
  $("board").innerHTML = out + bar(180, base, 1024, 4, "ink") + bar(180, mean, 1024, 2, "ink") +
    text(1204, mean - 14, "small end", `average ${round(DATA.board.mean_ms)} ms`) +
    text(180, base + 50, "small", "One bar per answer. Taller bars took longer.");
}

// Moving through the slides -----------------------------------------------------------------
const RIDE_SPEED = 9, BOARD_SPEED = 3;
const boardEnd = Math.max(...DATA.board.calls.map(c => c.sent_s + c.latency_ms / 1000));
let at = 0, t = 0, end = 0, playing = false, before = 0;

function draw() {
  const slide = SLIDES[at];
  if (!slide.figure) drawBuilding(slide, t);
  if (slide.figure === "board") drawBoard(t);
}

function show(i) {
  at = Math.max(0, Math.min(SLIDES.length - 1, i));
  const slide = SLIDES[at], figure = slide.figure || "building";
  $("label").textContent = slide.label;
  $("headline").textContent = slide.headline;
  let body = slide.body.map(p => `<p>${p}</p>`).join("");
  if (slide.show === "cost") {
    body += '<p class="note"><span style="color:var(--you)">■</span> Your journey &nbsp; ' +
      '<span style="color:var(--delay)">■</span> Delay to others</p>';
  }
  if (slide.note) body += `<p class="note">${slide.note}</p>`;
  $("body").innerHTML = body;
  for (const id of ["building", "rush", "board", "traffic"]) $(id).toggleAttribute("hidden", id !== figure);
  $(figure).setAttribute("aria-label", slide.headline + " " + slide.body.join(" "));
  $("media").hidden = figure !== "board" || !$("media").firstElementChild;
  $("more").hidden = at !== SLIDES.length - 1;
  $("back").disabled = at === 0;
  $("next").disabled = at === SLIDES.length - 1;
  [...$("dots").children].forEach((dot, k) => {
    if (k === at) dot.setAttribute("aria-current", "step"); else dot.removeAttribute("aria-current");
  });
  end = slide.ride ? opensAt(slide.on, TO) + .1 : figure === "board" ? boardEnd : 0;
  t = STILL ? end : 0;
  playing = end > 0 && !STILL;
  history.replaceState(null, "", "#" + (at + 1));
  draw();
}

function frame(now) {
  if (playing) {
    const speed = SLIDES[at].ride ? RIDE_SPEED : BOARD_SPEED;
    t = Math.min(end, t + Math.min(.05, (now - before) / 1000) * speed);
    draw();
    if (t >= end) playing = false;
  }
  before = now;
  requestAnimationFrame(frame);
}

const fromHash = () => (parseInt(location.hash.slice(1), 10) || 1) - 1;

SLIDES.forEach((slide, i) => {
  const dot = document.createElement("button");
  dot.type = "button";
  dot.title = slide.name;
  dot.setAttribute("aria-label", `Slide ${i + 1}: ${slide.name}`);
  dot.addEventListener("click", () => show(i));
  $("dots").append(dot);
});
$("back").addEventListener("click", () => show(at - 1));
$("next").addEventListener("click", () => show(at + 1));
$("figure").addEventListener("click", () => { if (at < SLIDES.length - 1) show(at + 1); });
addEventListener("hashchange", () => show(fromHash()));
addEventListener("keydown", e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const onControl = e.target.closest && e.target.closest("button, a");
  const step = { ArrowRight: 1, PageDown: 1, " ": onControl ? 0 : 1, ArrowLeft: -1, PageUp: -1 }[e.key];
  if (!step) return;
  e.preventDefault();
  if (SLIDES[at + step]) show(at + step);
});

buildBuilding();
buildRush();
buildTraffic();
show(fromHash());
requestAnimationFrame(frame);
