"""The allocation core (elevator/core/) must also run on the ESP32 under MicroPython."""
import ast
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CORE = os.path.join(ROOT, "elevator", "core")
ALLOWED = {"math", "json", "random"}  # plus elevator.core.*
FORBIDDEN = {"dataclasses", "typing", "abc", "enum", "functools", "itertools", "__future__"}


def _allowed(module, extra=()):
    return (module in ALLOWED or module in extra or module == "elevator.core"
            or module.startswith("elevator.core."))


def problems_in(source, name="<source>", extra_allowed=()):
    """Constructs MicroPython lacks or our core rules forbid, as 'name:line: problem'."""
    found = []
    for node in ast.walk(ast.parse(source)):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Import):
            modules = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        else:
            modules = []
        for m in modules:
            if m.split(".")[0] in FORBIDDEN:
                found.append("%s:%d: %s is not available on MicroPython" % (name, line, m))
            elif not _allowed(m, extra_allowed):
                found.append("%s:%d: import %s (allowed: %s, elevator.core.*)"
                             % (name, line, m, ", ".join(sorted(ALLOWED))))
        if isinstance(node, (ast.FunctionDef, ast.Lambda)):
            args = node.args.args + node.args.kwonlyargs
            if any(a.annotation is not None for a in args) or getattr(node, "returns", None):
                found.append("%s:%d: annotations in %s" % (name, line, getattr(node, "name", "lambda")))
        if isinstance(node, ast.AnnAssign):
            found.append("%s:%d: annotated assignment" % (name, line))
    return found


def core_files():
    return sorted(os.path.join(CORE, f) for f in os.listdir(CORE) if f.endswith(".py"))


class CheckerTest(unittest.TestCase):
    """The checker itself can fail."""

    def test_flags_disallowed_and_forbidden_imports(self):
        self.assertTrue(problems_in("import os\n"))
        self.assertTrue(problems_in("import math, os\n"))  # every name, not just the first
        self.assertTrue(problems_in("from dataclasses import dataclass\n"))
        self.assertTrue(problems_in("from __future__ import annotations\n"))

    def test_flags_annotations(self):
        self.assertTrue(problems_in("def f(x: int):\n    return x\n"))
        self.assertTrue(problems_in("def f(x) -> int:\n    return x\n"))
        self.assertTrue(problems_in("x: int = 1\n"))

    def test_accepts_plain_core_code(self):
        self.assertEqual(problems_in("import math\nfrom elevator.core.route import Stop\n"), [])


class CoreTest(unittest.TestCase):
    def test_core_uses_only_what_micropython_has(self):
        found = []
        for path in core_files():
            with open(path, encoding="utf-8") as f:
                found += problems_in(f.read(), os.path.relpath(path, ROOT))
        self.assertEqual(found, [], "\n".join(found))

    @unittest.skipUnless(shutil.which("micropython"), "micropython not installed")
    def test_etd_allocates_under_micropython(self):
        config = {"seed": 1, "building": {"name": "T", "floors": {"min": 0, "max": 5},
                  "elevators": [{"id": "E1", "floors": {"min": 0, "max": 5}, "initial_floor": 0,
                                 "max_weight_kg": 1000, "max_persons": 10, "door_open_s": 2,
                                 "door_close_s": 2, "max_speed_floors_per_s": 1,
                                 "acceleration_floors_per_s2": 1,
                                 "boarding_time_s": {"mean": 1, "std": 0, "min": 0.5}}]}}
        script = "\n".join([
            "import json",
            "from elevator.core.allocators import EtdAllocator",
            "a = EtdAllocator()",
            "a.configure(json.loads(%r))" % json.dumps(config),
            "a.on_state({'elevator_id': 'E1', 'time_s': 0.0, 'floor': 0, 'queue': []})",
            "print(a.allocate({'request_id': 'R1', 'time_s': 0, 'src': 0, 'dst': 3})"
            "['elevator_id'])"])
        result = subprocess.run(["micropython", "-c", script], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "E1")


class Recorder:
    """Wraps an Allocator and writes every message it gets as a protocol line."""

    def __init__(self, inner, out):
        self.inner, self.out = inner, out

    def configure(self, config):
        self.out.append(json.dumps({"config": config}))
        self.inner.configure(config)

    def on_state(self, state):
        self.out.append(json.dumps({"state": state}))
        self.inner.on_state(state)

    def allocate(self, request):
        self.out.append(json.dumps({"request": request}))
        return self.inner.allocate(request)


REPLAY = """
import sys, gc
from elevator.core.service import AllocatorService
from elevator.core.allocators import EtdAllocator
svc = AllocatorService(EtdAllocator())
n = 0
with open(sys.argv[1]) as f:
    for line in f:
        if svc.handle(line) is not None:
            n += 1
            if n % 100 == 0:
                gc.collect()
                print(gc.mem_alloc())
"""


class MemoryTest(unittest.TestCase):
    """The ESP32 has about 100 KB of heap, so the core must not keep per-Request history."""

    @unittest.skipUnless(shutil.which("micropython"), "micropython not installed")
    def test_a_long_run_fits_a_small_heap_and_the_live_heap_stays_flat(self):
        import tempfile
        from elevator.core.allocators import EtdAllocator
        from elevator.simulator import simulate
        from tests.test_collective_control import busy_requests
        from tests.helpers import config, elevator
        cfg = config(*[elevator("E%d" % i, floors={"min": 0, "max": 12}, max_persons=8)
                       for i in range(1, 5)], floors={"min": 0, "max": 12}, seed=2)
        lines = []
        simulate(cfg, busy_requests(800, list(range(13)), seed=9, gap=4.0),
                 Recorder(EtdAllocator(), lines))
        with tempfile.TemporaryDirectory() as d:
            stream, script = os.path.join(d, "stream.jsonl"), os.path.join(d, "replay.py")
            with open(stream, "w") as f:
                f.write("\n".join(lines) + "\n")
            with open(script, "w") as f:
                f.write(REPLAY)
            env = dict(os.environ, MICROPYPATH=":.frozen:" + ROOT)
            result = subprocess.run(["micropython", "-X", "heapsize=96K", script, stream],
                                    cwd=ROOT, env=env, capture_output=True, text=True,
                                    timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr[-500:])
        live = [int(x) for x in result.stdout.split()]
        self.assertEqual(len(live), 8)
        # After warm-up, the live heap must not climb with the number of Requests.
        self.assertLess(live[-1], live[1] + 4000, live)


if __name__ == "__main__":
    unittest.main()
