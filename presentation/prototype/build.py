"""PROTOTYPE, throwaway. Three designs in one file, ?variant=A|B|C:
python3 -m presentation.prototype.build out/designs.html"""
import base64, json, os, sys
from elevator import contract_io, generator
from elevator.simulator import simulate
from elevator.methods import make_allocator
from presentation.prototype.data import payload

here = os.path.dirname(__file__)

def busy_answers():
    """ETD's real answer to a lobby call for each floor, at the call in the up-peak run where
    the answers vary the most."""
    config = contract_io.load_config("scenarios/office.config.json")
    best = [None]
    ask = make_allocator("etd")
    real = ask.allocate
    def allocate(request):
        out = {}
        for f in range(1, 13):
            probe = dict(request, request_id="Q", src=0, dst=f)
            costs = []
            for e in ask.candidates(probe):
                plan, pred = ask.models[e].with_request(probe)
                costs.append((ask.cost(e, probe, plan, pred), e))
            out[f] = min(costs, key=lambda c: c[0])[1]
        n = min(list(out.values()).count(e) for e in ask.elevators)
        if best[0] is None or n > best[0][0]:
            best[0] = (n, request["time_s"], out)
        return real(request)
    ask.allocate = allocate
    simulate(config, generator.generate(config, "up_peak", 1200, rate_pct=12.0), ask)
    return best[0]

p, _, _ = payload()
p["firstAt"], p["first"] = busy_answers()[1:]
html = open(os.path.join(here, sys.argv[2] if len(sys.argv) > 2 else "designs.html"), encoding="utf-8").read()
for name in ("gabarito", "overpass", "sofia", "sofiax"):
    data = base64.b64encode(open(os.path.join(here, "fonts", name + ".woff2"), "rb").read()).decode()
    html = html.replace("__%s__" % name.upper(), "data:font/woff2;base64," + data)
html = html.replace("__DATA__", json.dumps(p, separators=(",", ":")))
open(sys.argv[1], "w", encoding="utf-8").write(html)
print(p["firstAt"], p["first"], len(html))
