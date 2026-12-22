"""Deploy helper: the board's file list and mpremote commands."""
import os
import subprocess


def board_files(root):
    """Return a list of (local_path, board_path) tuples for files to copy to the ESP32."""
    result = [("elevator/__init__.py", "elevator/__init__.py")]
    core_dir = os.path.join(root, "elevator", "core")
    for name in sorted(os.listdir(core_dir)):
        if name.endswith(".py"):
            result.append(("elevator/core/" + name, "elevator/core/" + name))
    result.append(("firmware/server.py", "server.py"))
    result.append(("firmware/wifi_secrets.py", "wifi_secrets.py"))
    result.append(("firmware/main.py", "main.py"))
    return result


def missing(root):
    """Return the list of local paths from board_files(root) that don't exist under root."""
    return [local for local, _ in board_files(root) if not os.path.exists(os.path.join(root, local))]


def commands(port, root):
    """Build three mpremote commands: create directories, copy files, then reset."""
    base = ["mpremote", "connect", port]
    cmd1 = base + ["mkdir", ":elevator"]
    cmd2 = base + ["mkdir", ":elevator/core"]
    cmd3 = list(base)
    for local, board in board_files(root):
        cmd3.append("cp")
        cmd3.append(local)
        cmd3.append(":" + board)
        cmd3.append("+")
    cmd3.append("reset")
    return [cmd1, cmd2, cmd3]


def run(cmds, root, runner=subprocess.run):
    """Run each command; mkdir may fail because the folder already exists."""
    for argv in cmds:
        runner(argv, cwd=root, check=("mkdir" not in argv))
