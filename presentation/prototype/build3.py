"""PROTOTYPE. One real call, three answers: python3 -m presentation.prototype.build3 out/one-call.html"""
import base64, json, os, sys
from presentation.prototype.data import payload
from presentation.prototype.find_call import scan
here = os.path.dirname(__file__)
r, cars = [x for x in scan() if x[0]["request_id"] == "R280"][0]
for c in cars:
    c["delays"] = {k: round(v, 2) for k, v in c["delays"].items() if abs(v) > .01}
    print(c["id"], {k: round(c[k], 2) for k in ("dist", "wait", "ride", "delay", "cost")}, c["delays"], c["onboard"], c["waiting"], [(f, round(t - r["time_s"], 1)) for f, t in c["after"]])
    c["after"] = [[f, round(t - r["time_s"], 2)] for f, t in c["after"]]
    del c["before"]
p, _, _ = payload()
means = {q["name"]: sum(x[4] - x[2] for x in q["passengers"]) / len(q["passengers"]) for q in p["runs"]}
data = {"call": r, "cars": cars, "means": means, "calls": len(p["runs"][0]["passengers"])}
html = open(os.path.join(here, "v3.html"), encoding="utf-8").read()
for name in ("sofia", "sofiax"):
    b = base64.b64encode(open(os.path.join(here, "fonts", name + ".woff2"), "rb").read()).decode()
    html = html.replace("__%s__" % name.upper(), "data:font/woff2;base64," + b)
open(sys.argv[1], "w", encoding="utf-8").write(html.replace("__DATA__", json.dumps(data)))
