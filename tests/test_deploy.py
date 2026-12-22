"""Deploying the firmware to the ESP32 with mpremote (elevator/deploy.py), tested without a board."""
import os
import subprocess
import sys
import tempfile
import unittest

from elevator import deploy

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CORE = ["allocators.py", "capacity.py", "floors.py", "kinematics.py", "model.py", "route.py",
        "service.py"]


def fake_repo(d, secrets=True, core=CORE):
    """A repo-shaped folder with empty files, plus junk that must never be copied."""
    paths = ["elevator/__init__.py", "elevator/simulator.py", "elevator/core/__pycache__/x.pyc",
             "firmware/server.py", "firmware/main.py", "firmware/wifi_secrets.example.py"]
    paths += ["elevator/core/" + f for f in core]
    if secrets:
        paths.append("firmware/wifi_secrets.py")
    for p in paths:
        full = os.path.join(d, p)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, "w").close()
    return d


def expected_files(core=CORE):
    return ([("elevator/__init__.py", "elevator/__init__.py")]
            + [("elevator/core/" + f, "elevator/core/" + f) for f in sorted(core)]
            + [("firmware/server.py", "server.py"),
               ("firmware/wifi_secrets.py", "wifi_secrets.py"),
               ("firmware/main.py", "main.py")])


class Recorder:
    def __init__(self, fail_mkdir=False, fail_copy=False):
        self.calls = []
        self.fail_mkdir = fail_mkdir
        self.fail_copy = fail_copy

    def __call__(self, argv, cwd=None, check=False):
        self.calls.append((argv, cwd, check))
        failing = self.fail_mkdir if "mkdir" in argv else self.fail_copy
        if failing and check:
            raise subprocess.CalledProcessError(1, argv)
        return subprocess.CompletedProcess(argv, 1 if failing else 0)


class BoardFilesTest(unittest.TestCase):
    def test_exactly_the_core_the_server_main_and_secrets_with_main_last(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(deploy.board_files(fake_repo(d)), expected_files())

    def test_core_files_are_found_not_hard_coded(self):
        core = ["a.py", "z.py", "m.py"]
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(deploy.board_files(fake_repo(d, core=core)), expected_files(core))

    def test_the_real_repo_lists_every_core_module(self):
        local = [p for p, _ in deploy.board_files(ROOT)]
        for f in os.listdir(os.path.join(ROOT, "elevator", "core")):
            if f.endswith(".py"):
                self.assertIn("elevator/core/" + f, local)
        self.assertNotIn("elevator/simulator.py", local)

    def test_missing_names_the_secrets_file_when_absent(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(deploy.missing(fake_repo(d, secrets=False)),
                             ["firmware/wifi_secrets.py"])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(deploy.missing(fake_repo(d)), [])


class CommandsTest(unittest.TestCase):
    def test_makes_both_folders_then_copies_everything_and_resets_in_one_session(self):
        with tempfile.TemporaryDirectory() as d:
            cmds = deploy.commands("/dev/ttyUSB0", fake_repo(d))
        base = ["mpremote", "connect", "/dev/ttyUSB0"]
        self.assertEqual(cmds[0], base + ["mkdir", ":elevator"])
        self.assertEqual(cmds[1], base + ["mkdir", ":elevator/core"])
        copy = base[:]
        for local, board in expected_files():
            copy += ["cp", local, ":" + board, "+"]
        copy += ["reset"]
        self.assertEqual(cmds[2], copy)
        self.assertEqual(len(cmds), 3)


class RunTest(unittest.TestCase):
    def test_runs_every_command_in_the_repo_root(self):
        cmds = [["mpremote", "connect", "p", "mkdir", ":elevator"], ["mpremote", "cp", "x"]]
        rec = Recorder()
        deploy.run(cmds, "/repo", runner=rec)
        self.assertEqual([c[0] for c in rec.calls], cmds)
        self.assertEqual({c[1] for c in rec.calls}, {"/repo"})

    def test_mkdir_may_fail_because_the_folder_already_exists(self):
        cmds = [["mpremote", "connect", "p", "mkdir", ":elevator"], ["mpremote", "cp", "x"]]
        rec = Recorder(fail_mkdir=True)
        deploy.run(cmds, "/repo", runner=rec)  # no exception
        self.assertEqual(len(rec.calls), 2)
        self.assertFalse(rec.calls[0][2])
        self.assertTrue(rec.calls[1][2])

    def test_a_failed_copy_raises(self):
        rec = Recorder(fail_copy=True)
        with self.assertRaises(subprocess.CalledProcessError):
            deploy.run([["mpremote", "cp", "x"]], "/repo", runner=rec)


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "elevator"] + list(args), cwd=ROOT,
                          capture_output=True, text=True)


class DeployCommandTest(unittest.TestCase):
    def test_dry_run_prints_the_commands_and_touches_nothing(self):
        result = run_cli("deploy", "--port", "/dev/ttyUSB7", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.strip().splitlines()
        self.assertEqual(lines[0], "mpremote connect /dev/ttyUSB7 mkdir :elevator")
        self.assertEqual(lines[1], "mpremote connect /dev/ttyUSB7 mkdir :elevator/core")
        self.assertTrue(lines[2].startswith("mpremote connect /dev/ttyUSB7 cp elevator/__init__.py"))
        self.assertTrue(lines[2].endswith("cp firmware/main.py :main.py + reset"))

    def test_port_is_required(self):
        self.assertNotEqual(run_cli("deploy", "--dry-run").returncode, 0)


if __name__ == "__main__":
    unittest.main()
