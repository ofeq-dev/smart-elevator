"""Builds the presentation page: python3 -m presentation.build --out <file>

One self-contained HTML file. Every number in it comes from the simulator, the allocators,
docs/RESULTS.md or the recorded board run.
"""
import argparse
import base64
import json
import os
import re

from elevator import contract_io, generator, metrics
from elevator.core.allocators import EtaAllocator, EtdAllocator, NearestAllocator
from elevator.simulator import simulate

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLE = "R280"  # one of the calls where the three methods choose three different Elevators
MEDIA = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
         ".mp4": "video/mp4", ".webm": "video/webm"}


def _read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def _base64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


# -- the example call --------------------------------------------------------------------


def _weigh(allocator, elevator_id, request):
    """What each method sees when it considers one Elevator for the Request."""
    model = allocator.models[elevator_id]
    rid, now = request["request_id"], request["time_s"]
    plan, prediction = model.with_request(request)
    before = model.predict(model.plan).dropoff
    wait = prediction.pickup[rid] - now
    return {
        "id": elevator_id, "floor": model.state["floor"],
        "onboard": [dst for _, dst in model.onboard],
        "waiting": [[src, dst] for _, src, dst in model.waiting],
        "stops": [[s.floor, round(t - now, 2)] for s, t in zip(plan, prediction.open_at)],
        "distance": NearestAllocator.cost(allocator, elevator_id, request),
        "eta": EtaAllocator.cost(allocator, elevator_id, request, plan, prediction),
        "cost": round(allocator.cost(elevator_id, request, plan, prediction), 2),
        "wait": round(wait, 2),
        "ride": round(prediction.dropoff[rid] - prediction.pickup[rid], 2),
        "delay": round(sum(prediction.dropoff[k] - t for k, t in before.items()), 2)}


def example_call(config, requests):
    """The example Request, each Elevator's costs for it, and each method's choice, all from
    the same moment of the ETD run."""
    allocator = EtdAllocator()
    allocate = allocator.allocate
    seen = {}

    def watch(request):
        if request["request_id"] == EXAMPLE:
            seen["call"] = request
            seen["elevators"] = [_weigh(allocator, e, request)
                                 for e in allocator.candidates(request)]
        return allocate(request)

    allocator.allocate = watch
    simulate(config, requests, allocator)
    seen["picks"] = {name: min(seen["elevators"], key=lambda e: e[key])["id"]
                     for name, key in (("nearest", "distance"), ("eta", "eta"),
                                       ("etd", "cost"))}
    return seen


# -- the other slides --------------------------------------------------------------------


def rush(config, requests):
    """Mean Journey time of each method on the same Requests."""
    means = {}
    for name, allocator in (("nearest", NearestAllocator()), ("eta", EtaAllocator()),
                            ("etd", EtdAllocator())):
        rows = simulate(config, requests, allocator).rows
        means[name] = round(metrics.score(rows)["journey_mean"], 2)
    return {"calls": len(requests), "means": means}


def board():
    """The recorded ESP32 run."""
    calls = json.loads(_read(HERE, "data", "board-run.json"))["calls"]
    return {"calls": [{"src": c["request"]["src"], "dst": c["request"]["dst"],
                       "elevator_id": c["elevator_id"], "latency_ms": c["latency_ms"],
                       "sent_s": c["sent_s"]} for c in calls],
            "mean_ms": round(sum(c["latency_ms"] for c in calls) / len(calls), 1)}


def results():
    """The Journey time tables of docs/RESULTS.md: the office rows, and ETD's gain over ETA
    in both buildings."""
    text = _read(ROOT, "docs", "RESULTS.md")
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        means = [re.match(r"\**([\d.]+) ± ", c) for c in cells[1:4]]
        if len(cells) == 5 and all(means):
            rows.append([cells[0].split(" (")[0]] + [float(m.group(1)) for m in means])
    if len(rows) != 10:
        raise ValueError("expected 10 rows in docs/RESULTS.md, found %d" % len(rows))
    gains = sorted(round(100 * (1 - etd / eta)) for _, _, eta, etd in rows)
    strong = [g for g in gains if g >= 10]
    return {"traffic": rows[5:],
            "gain": {"low": strong[0], "high": strong[-1], "cases": len(strong),
                     "of": len(gains)}}


def collect():
    """Everything the page shows."""
    config = contract_io.load_config(os.path.join(ROOT, "scenarios", "office.config.json"))
    requests = generator.generate(config, "up_peak", 1200, rate_pct=12.0)
    spec = config["building"]["elevators"][0]
    data = example_call(config, requests)
    data["motion"] = {"v": spec["max_speed_floors_per_s"],
                      "a": spec["acceleration_floors_per_s2"], "open": spec["door_open_s"]}
    data["rush"] = rush(config, requests)
    data["board"] = board()
    data.update(results())
    return data


# -- the page ----------------------------------------------------------------------------


def media_tag(folder):
    """The optional photo or clip of the board, embedded; empty if there is none."""
    for ext in sorted(MEDIA):
        path = os.path.join(folder, "board" + ext)
        if os.path.exists(path):
            source = 'src="data:%s;base64,%s"' % (MEDIA[ext], _base64(path))
            if MEDIA[ext].startswith("video"):
                return "<video %s autoplay muted loop playsinline></video>" % source
            return '<img %s alt="The ESP32 board">' % source
    return ""


def render(data, media):
    """The finished HTML. The data goes in last, so nothing inside it is replaced."""
    page = _read(HERE, "page.html")
    page = page.replace("__STYLE__", _read(HERE, "page.css"))
    page = page.replace("__SCRIPT__", _read(HERE, "page.js"))
    for mark, name in (("__CONDENSED__", "SofiaSansCondensed"),
                       ("__EXTRACONDENSED__", "SofiaSansExtraCondensed")):
        font = _base64(os.path.join(HERE, "fonts", name + ".woff2"))
        page = page.replace(mark, "data:font/woff2;base64," + font)
    page = page.replace("__MEDIA__", media)
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return page.replace("__DATA__", text.replace("</", "<\\/"))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m presentation.build",
                                     description="Build the presentation page.")
    parser.add_argument("--out", required=True, help="where to write the HTML file")
    args = parser.parse_args(argv)
    page = render(collect(), media_tag(os.path.join(HERE, "media")))
    folder = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(folder, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(page)
    print("presentation -> %s" % args.out)


if __name__ == "__main__":
    main()
