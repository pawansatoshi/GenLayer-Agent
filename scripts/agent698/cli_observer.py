"""Bound reviewed subprocess output and duration without forwarding untrusted logs."""

import os
import selectors
import signal
import subprocess
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class ProcessResult:
    exit_code: int
    output: str
    duration_ms: int


def run(command, *, timeout, env=None, limit=2_000_000):
    started = time.monotonic()
    # A process group ensures interrupted diagnostic helpers cannot survive the runner command.
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          stdin=subprocess.DEVNULL, start_new_session=True, env=env) as process:
        data = bytearray()
        try:
            with selectors.DefaultSelector() as stream:
                stream.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = timeout - (time.monotonic() - started)
                    if remaining <= 0 or not stream.select(remaining):
                        raise subprocess.TimeoutExpired(command[0], timeout)
                    chunk = os.read(process.stdout.fileno(), 65_536)
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > limit:
                        raise ValueError("process_output_limit")
            code = process.wait(timeout=max(0.1, timeout - (time.monotonic() - started)))
            return ProcessResult(code, data.decode("utf-8", errors="replace"), round((time.monotonic() - started)*1000))
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
