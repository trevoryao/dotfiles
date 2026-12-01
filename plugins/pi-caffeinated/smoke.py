#!/usr/bin/env python3
"""Check native artwork colors, centering, resizing, and keep-awake cleanup."""
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import termios
import time

EXTENSION = Path(__file__).resolve().with_name("caffeinate.ts")
COLOR_MUG = re.compile(rb"\x1b\[(?:38;(?:5;\d+|2;\d+;\d+;\d+)|3[0-7]|9[0-7])m[^\x1b\r\n]*\.--'--------\|")

with tempfile.TemporaryDirectory(prefix="caffeinate-") as directory:
    home = Path(directory)
    agent = home / ".omp/agent"
    agent.mkdir(parents=True)
    (agent / "config.yml").write_text(
        "setupVersion: 3\nstartup:\n  setupWizard: false\n  checkUpdate: false\n"
        "memory:\n  backend: off\ntheme:\n  dark: dark-github\n"
    )
    endpoint = home / "ui.sock"
    terminal, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 44, 120, 0, 0))
    process = subprocess.Popen(
        [sys.argv[1] if len(sys.argv) > 1 else "omp", "--prepaint", "off",
         "--model", "anthropic/claude-sonnet-4-5", "--no-session", "--no-title",
         "--no-extensions", "--no-skills", "--no-rules", "--extension", str(EXTENSION)],
        cwd=directory,
        env={"HOME": str(Path.home()), "PATH": os.environ["PATH"], "TERM": "xterm-256color",
             "LANG": "en_US.UTF-8", "PI_CONFIG_DIR": str(home / ".omp"),
             "PI_CODING_AGENT_DIR": str(agent), "OMP_TUI_DEBUG": str(endpoint),
             "ANTHROPIC_API_KEY": "smoke-test-no-model-requests"},
        stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
    )
    os.close(slave)
    output = bytearray()

    def receive(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if not select.select([terminal], [], [], .02)[0]:
                continue
            try:
                chunk = os.read(terminal, 65536)
            except OSError as error:
                if error.errno == errno.EIO:
                    break
                raise
            if not chunk:
                break
            output.extend(chunk)
            if b"\x1b[6n" in chunk:
                os.write(terminal, b"\x1b[1;1R")

    def debug(op):
        if not endpoint.exists():
            return {}
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(2)
            connection.connect(str(endpoint))
            connection.sendall(json.dumps({"op": op}).encode() + b"\n")
            response = bytearray()
            while b"\n" not in response:
                chunk = connection.recv(65536)
                assert chunk, "Native debug connection closed"
                response.extend(chunk)
        return json.loads(response)

    def expect(description, predicate):
        end = time.monotonic() + 8
        while time.monotonic() < end:
            receive(.05)
            if predicate():
                return
        raise AssertionError(f"{description}: {debug('text')}")

    def awake_children():
        native_pid = debug("info").get("pid", process.pid)
        rows = [line.split(None, 2) for line in subprocess.check_output(
            ["ps", "-ax", "-o", "pid=,ppid=,comm="], text=True, timeout=2).splitlines()]
        return {int(child) for child, parent, command in rows
                if int(parent) == native_pid and Path(command).name == "caffeinate"}

    def centered(columns, rows):
        frame = debug("text")
        lines = frame.get("lines", [])
        borders = [index for index, line in enumerate(lines)
                   if re.fullmatch(r"\s*[+╭╰]─+[+╮╯]\s*", line)]
        if not frame.get("alt_screen") or len(lines) != rows or len(borders) != 2:
            return False
        top, bottom = borders
        border = lines[top]
        left = len(border) - len(border.lstrip())
        right = columns - left - len(border.strip())
        return abs(top - (rows - bottom - 1)) <= 1 and abs(left - right) <= 1

    try:
        expect("Composer not ready", lambda: debug("info").get("focused") == "editor")
        os.write(terminal, b"/caff")
        expect("Command missing from completion",
               lambda: "Toggle caffeinate" in "\n".join(debug("text").get("lines", [])))
        for index, escape in enumerate((b"\x1b[27u", b"\x1b[27;1:1u", b"\x1b")):
            output.clear()
            os.write(terminal, b"einate\r" if index == 0 else b"/caffeinate\r")
            expect("Modal not centered at 120x44", lambda: centered(120, 44))
            expect("Coffee mug has no foreground color", lambda: COLOR_MUG.search(output))
            expect("Expected one keep-awake child", lambda: len(awake_children()) == 1)
            running = awake_children()
            before = debug("text")["lines"]
            expect("Artwork animation did not advance", lambda: debug("text")["lines"] != before)
            os.write(terminal, b"x")
            receive(.1)
            assert awake_children() == running, "Ordinary input closed the modal"
            if index == 0:
                for columns, rows in ((60, 44), (24, 16), (120, 44)):
                    fcntl.ioctl(terminal, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
                    os.kill(debug("info")["pid"], signal.SIGWINCH)
                    expect(f"Modal not centered after resize to {columns}x{rows}",
                           lambda: centered(columns, rows))
                print("PASS: colored, animated, centered artwork; wide, compact, and tiny resizing", flush=True)
            os.write(terminal, escape)
            expect("Modal did not close", lambda: debug("info").get("overlays") == 0)
            expect("Keep-awake child survived Escape", lambda: not awake_children())
            print(f"PASS: ordinary input and keep-awake cleanup with {escape!r}", flush=True)
        os.write(terminal, b"/caffeinate\r")
        expect("Shutdown case did not start keep-awake", lambda: len(awake_children()) == 1)
        running = awake_children()
        os.kill(debug("info")["pid"], signal.SIGTERM)
        expect("OMP did not stop", lambda: process.poll() is not None)
        for child in running:
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                continue
            raise AssertionError("Keep-awake child survived OMP shutdown")
        print("PASS: keep-awake cleanup on OMP shutdown", flush=True)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        os.close(terminal)
