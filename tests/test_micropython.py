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


if __name__ == "__main__":
    unittest.main()
