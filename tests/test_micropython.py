"""MicroPython compatibility check for elevator/core/."""
import ast
import os
import shutil
import subprocess
import sys

import unittest

CORE_DIR = os.path.join(os.path.dirname(__file__), "..", "elevator", "core")
ALLOWLIST = {"math", "json", "random"}
FORBIDDEN = {"dataclasses", "typing", "abc", "enum", "functools", "itertools"}


def problems_in(source_text):
    """Run MicroPython compatibility checks on source text. Returns list of problem strings."""
    tree = ast.parse(source_text)
    problems = []

    for node in ast.walk(tree):
        # Check imports
        if isinstance(node, ast.Import):
            mod_name = node.names[0].name
            if mod_name not in ALLOWLIST and not mod_name.startswith("elevator.core"):
                problems.append(f"import {mod_name}")
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                # Check if module starts with elevator.core (allows elevator.core.route, etc.)
                if not node.module.startswith("elevator.core") and node.module != "__future__":
                    problems.append(f"from {node.module} import ...")

        # Check forbidden future imports
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            problems.append("from __future__ import ...")

        # Check annotations on function definitions
        if isinstance(node, ast.FunctionDef):
            for arg in node.args.args:
                if arg.annotation:
                    problems.append(f"annotation on {node.name}.{arg.arg}")
            if node.returns and node.returns is not None:
                problems.append(f"return annotation on {node.name}")

        # Check annotated assignments
        if isinstance(node, ast.AnnAssign) and node.annotation:
            problems.append(f"annotated assignment")

    return problems


class TestMicroPythonCompatibility(unittest.TestCase):
    def setUp(self):
        self.core_files = []
        for root, _, files in os.walk(CORE_DIR):
            for name in files:
                if name.endswith(".py"):
                    self.core_files.append(os.path.join(root, name))

    def test_imports(self):
        """Every import must be in allowlist or start with elevator.core."""
        violations = []
        for filepath in self.core_files:
            with open(filepath) as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mod_name = node.names[0].name
                    if mod_name not in ALLOWLIST and not mod_name.startswith("elevator.core"):
                        violations.append(f"{filepath}:{node.lineno}: import {mod_name}")
                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        # Check if module starts with elevator.core (allows elevator.core.route, etc.)
                        if not node.module.startswith("elevator.core") and node.module != "__future__":
                            violations.append(f"{filepath}:{node.lineno}: from {node.module} import ...")
        self.assertEqual(len(violations), 0, f"Import violations: {violations}")

    def test_forbidden_names(self):
        """Fail if any file imports dataclasses, typing, abc, enum, functools, itertools, or uses from __future__."""
        forbidden_violations = []
        for filepath in self.core_files:
            with open(filepath) as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                    forbidden_violations.append(f"{filepath}:{node.lineno}: from __future__ import ...")
        self.assertEqual(len(forbidden_violations), 0, f"Forbidden imports: {forbidden_violations}")

    def test_annotations(self):
        """Fail if any function has argument or return annotations, or any annotated assignment."""
        annotation_violations = []
        for filepath in self.core_files:
            with open(filepath) as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    for arg in node.args.args:
                        if arg.annotation:
                            annotation_violations.append(f"{filepath}:{node.lineno}: annotation on {node.name}.{arg.arg}")
                    if node.returns and node.returns is not None:
                        annotation_violations.append(f"{filepath}:{node.lineno}: return annotation on {node.name}")
                elif isinstance(node, ast.AnnAssign) and node.annotation:
                    annotation_violations.append(f"{filepath}:{node.lineno}: annotated assignment")
        self.assertEqual(len(annotation_violations), 0, f"Annotation violations: {annotation_violations}")

    def test_problems_in_helper(self):
        """Test that problems_in helper correctly identifies issues."""
        # Should report problem for forbidden import
        self.assertGreater(len(problems_in("import os\n")), 0)
        # Should report problem for annotation
        self.assertGreater(len(problems_in("def f(x: int):\n    return x\n")), 0)
        # Should report no problems for valid code
        self.assertEqual(len(problems_in("import math\nfrom elevator.core.route import Stop\n")), 0)

    def test_real_files_pass(self):
        """The real files in elevator/core/ have no problems."""
        all_problems = []
        for filepath in self.core_files:
            with open(filepath) as f:
                source = f.read()
            problems = problems_in(source)
            if problems:
                all_problems.append(f"{filepath}:\n" + "\n".join(problems))
        self.assertEqual(len(all_problems), 0, "Real files have problems:\n" + "\n".join(all_problems))

    @unittest.skipUnless(shutil.which("micropython"), "micropython not installed")
    def test_runtime_check(self):
        """Run micropython with a small script that imports and uses elevator.core.allocators."""
        repo_root = os.path.dirname(os.path.dirname(CORE_DIR))
        config = {"seed": 1, "building": {
            "name": "T", "floors": {"min": 0, "max": 5}, "elevators": [{
                "id": "E1", "floors": {"min": 0, "max": 5}, "initial_floor": 0,
                "max_weight_kg": 1000, "max_persons": 10, "door_open_s": 2,
                "door_close_s": 2, "max_speed_floors_per_s": 1,
                "acceleration_floors_per_s2": 1,
                "boarding_time_s": {"mean": 1, "std": 0, "min": 0.5}
            }]}}
        request = {"request_id": "R1", "time_s": 0, "src": 0, "dst": 3}

        script = '''import sys
sys.path.insert(0, "%s")
from elevator.core.allocators import EtdAllocator
alloc = EtdAllocator()
alloc.configure(config)
alloc.on_state({"elevator_id": "E1", "time_s": 0.0, "floor": 0, "queue": []})
result = alloc.allocate(request)
print(result["elevator_id"])
''' % repo_root

        result = subprocess.run(["micropython", "-c", script], capture_output=True, text=True, cwd=repo_root)
        self.assertEqual(result.returncode, 0, f"micropython failed:\n{result.stderr}")
        self.assertIn("E1", result.stdout)


if __name__ == "__main__":
    unittest.main()
