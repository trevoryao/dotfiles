#!/usr/bin/env python3
"""Exercise the installed plugin in native OMP without using a model."""
import errno
import fcntl
import os
from pathlib import Path
import pty
import select
import shutil
import signal
import struct
import subprocess
import tempfile
import termios
import time

with tempfile.TemporaryDirectory(prefix="omp-caffeinate-smoke-") as directory:
    profile = Path(directory)
    for name in ("config.yml", "models.yml"):
        shutil.copyfile(Path.home() / ".omp/agent" / name, profile / name)
    (profile / "mcp.json").write_text('{"mcpServers":{}}')
    pid, terminal = pty.fork()
    if pid == 0:
        os.environ.update(PI_CODING_AGENT_DIR=directory, TERM="xterm-256color")
        extension = Path.home() / ".omp/plugins/node_modules/pi-caffeinated/caffeinate.ts"
        os.execvp("omp", ["omp", "--no-session", "--no-extensions", "--extension", str(extension),
                          "--no-skills", "--no-rules", "--no-context-files", "--no-title",
                          "--no-lsp", "--tools", ""])
    os.set_blocking(terminal, False)
    fcntl.ioctl(terminal, termios.TIOCSWINSZ, struct.pack("HHHH", 44, 120, 0, 0))
    output = bytearray()

    def receive(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if not select.select([terminal], [], [], max(0, min(.05, end - time.monotonic())))[0]:
                continue
            try:
                chunk = os.read(terminal, 65536)
            except BlockingIOError:
                continue
            except OSError as error:
                if error.errno == errno.EIO:
                    return
                raise
            if not chunk:
                return
            output.extend(chunk)
            if b"\x1b[6n" in chunk:
                os.write(terminal, b"\x1b[1;1R")

    def awake_children():
        rows = [line.split(None, 2) for line in subprocess.check_output(
            ["ps", "-ax", "-o", "pid=,ppid=,comm="], text=True, timeout=2).splitlines()]
        family = {pid}
        while True:
            expanded = family | {int(child) for child, parent, _ in rows if int(parent) in family}
            if expanded == family:
                break
            family = expanded
        return {int(child) for child, _, command in rows
                if int(child) in family and Path(command).name == "caffeinate"}

    try:
        receive(1.2)
        os.write(terminal, b"/caff")
        receive(.35)
        assert b"Toggle caffeinate" in output, "Command missing from native completion"
        for index, escape in enumerate((b"\x1b[27u", b"\x1b[27;1:1u", b"\x1b")):
            output.clear()
            os.write(terminal, b"einate\r" if index == 0 else b"/caffeinate\r")
            receive(.7)
            assert b"Your Mac won't sleep." in output, "Native modal did not render"
            running = awake_children()
            assert len(running) == 1, "Expected one keep-awake child"
            os.write(terminal, b"x")
            receive(.1)
            assert awake_children() == running, "Ordinary input closed the modal"
            os.write(terminal, escape)
            receive(1.2)
            assert not awake_children(), f"Keep-awake child survived {escape!r}"
            print(f"PASS: modal rendering, ordinary input, and cleanup with {escape!r}", flush=True)
    finally:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        os.close(terminal)
        end = time.monotonic() + 1
        while time.monotonic() < end:
            if os.waitpid(pid, os.WNOHANG)[0]:
                break
            time.sleep(.05)
        else:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
