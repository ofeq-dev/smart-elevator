import ast
import os
import statistics
import unittest

from elevator import generator
from elevator.core import allocators, route
from elevator.simulator import Simulation
from tests.helpers import ROOT, office_config, one_car, req, with_cars


class ContractInterface(unittest.TestCase):
    def test_response_shape_and_floors(self):
        cfg = with_cars(one_car(), 2)
        cfg["building"]["elevators"][1]["floors"] = [0, 5, 6, 7, 8, 9]
        for name in allocators.METHODS:
            al = allocators.make(name)
            al.configure(cfg)
            for e in cfg["building"]["elevators"]:
                al.on_state({"elevator_id": e["id"], "time_s": 0.0, "floor": 0, "queue": []})
            resp = al.allocate(req("R1", 0.0, 0, 3))  # only E1 stops at 3
            self.assertEqual(resp, {"request_id": "R1", "elevator_id": "E1"})


class PaperExample(unittest.TestCase):
    """Smith & Peters (2002) section 3.3 in miniature: ETA takes the closest car
    even though it is full of people it would delay; ETD takes the free one."""

    def test_eta_vs_etd(self):
        cfg = with_cars(one_car(max_persons=20, max_weight_kg=2000), 2)
        # E1 is moving down past floor 8 with 8 people bound for the lobby.
        # E2 is idle at the lobby. A new passenger at 5 wants the lobby.
        # E1 passes floor 5, so ETA takes it (earliest pickup). But the extra
        # stop delays all 8 riders, so ETD sends E2, like Fred in the paper.
        group = ["G%d" % i for i in range(8)]
        results = {}
        for name in ("eta", "etd"):
            al = allocators.make(name)
            al.configure(cfg)
            for rid in group:
                al.trips[rid] = (9, 0)
                al.by_id["E1"].onboard.append(rid)
            al.by_id["E1"].plan = [route.Stop(0, [], list(group))]
            al.on_state({"elevator_id": "E1", "time_s": 100.0, "floor": 8, "queue": [0], "persons": 8})
            al.on_state({"elevator_id": "E2", "time_s": 100.0, "floor": 0, "queue": [], "persons": 0})
            results[name] = al.allocate(req("Fred", 100.0, 5, 0))["elevator_id"]
        self.assertEqual(results["eta"], "E1")
        self.assertEqual(results["etd"], "E2")


class PredictionAccuracy(unittest.TestCase):
    """The allocator's view of the cars (from contract reports only) must stay
    close to what the simulator actually does."""

    def test_pickup_prediction_error_is_small(self):
        cfg = office_config()
        t = {"duration_s": 900, "segments": [{"from_s": 0, "to_s": 900, "rate_pct_pop_per_5min": 12, "mix": "down_peak"}]}
        reqs = generator.generate(cfg, t)
        for name in ("eta", "etd"):
            al = allocators.make(name)
            pred = {}
            orig = al.allocate

            def wrapped(r, orig=orig, al=al, pred=pred):
                resp = orig(r)
                car = al.by_id[resp["elevator_id"]]
                pred[r["request_id"]] = route.predict(car.plan, car.anchor(r["time_s"]), car.timing).pick[r["request_id"]]
                return resp
            al.allocate = wrapped
            sim = Simulation(cfg, reqs, al).run()
            errs = [p.pick_t - pred[p.id] for p in sim.passengers.values() if p.pick_t is not None and p.id in pred]
            with self.subTest(method=name):
                self.assertLess(abs(statistics.mean(errs)), 5.0)
                self.assertLess(statistics.pstdev(errs), 10.0)


class MicroPythonCompatible(unittest.TestCase):
    """elevator/core must run on MicroPython: only ``math`` and package-relative imports."""

    def test_imports(self):
        core = os.path.join(ROOT, "elevator", "core")
        for name in os.listdir(core):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(core, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                with self.subTest(file=name):
                    if isinstance(node, ast.Import):
                        self.assertEqual([a.name for a in node.names], ["math"])
                    if isinstance(node, ast.ImportFrom):
                        self.assertEqual(node.level, 1, "only relative imports in core")
                    self.assertNotIsInstance(node, ast.JoinedStr)  # keep to %-formatting


if __name__ == "__main__":
    unittest.main()
