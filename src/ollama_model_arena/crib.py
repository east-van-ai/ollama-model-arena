"""The Kiosk side of a boxed run: build the arena, start it with no network, tunnel Ollama.

The arena is the Crib: a container with `--network none`. It sees one
writable folder, the project folder, and reaches one service, Ollama,
through hello-127 over the runtime's exec pipe. Everything here runs on the
host and stays small enough to read in one sitting.
"""

import os
import re
import shutil
import subprocess
import sys
import time
from importlib import resources
from pathlib import Path
from urllib.parse import urlparse

from . import interrupts, project, suite
from .errors import Interrupted, ReadinessError, RuntimeFailure

# In the order they are tried: Apple Container first, since running it is deliberate.
RUNTIMES = {
    "container": ["container", "system", "status"],
    "docker": ["docker", "info"],
}
TUNNEL = "hello-127"
TUNNEL_FLOOR = (0, 2, 2)
IMAGE = "ollama-model-arena-crib"
PACKAGE = Path(__file__).resolve().parent
INSIDE_PACKAGE = "/opt/arena/ollama_model_arena"
INSIDE_HOST = "http://127.0.0.1:11434"
READY_SECONDS = 30
PROBE = (
    "import urllib.request,sys;"
    "urllib.request.urlopen('http://127.0.0.1:11434/api/version',timeout=5);"
    "sys.exit(0)"
)
# Exits 0 when every outside address is unreachable; 1, naming it, when one is reached.
OUTSIDE = (("1.1.1.1", 443), ("2606:4700:4700::1111", 443))
NETWORK_PROBE = (
    "import socket,sys\n"
    f"for host, port in {OUTSIDE!r}:\n"
    "    try:\n"
    "        socket.create_connection((host, port), timeout=3).close()\n"
    "    except OSError:\n"
    "        continue\n"
    "    print(f'reached {host}:{port}')\n"
    "    sys.exit(1)\n"
)
# Sends Ctrl-C to the arena inside: the process whose argv holds the inside module.
INTERRUPT = (
    "import os,signal\n"
    "for pid in filter(str.isdigit, os.listdir('/proc')):\n"
    "    try:\n"
    "        argv = open(f'/proc/{pid}/cmdline', 'rb').read().split(b'\\0')\n"
    "    except OSError:\n"
    "        continue\n"
    "    if b'ollama_model_arena.inside' in argv:\n"
    "        os.kill(int(pid), signal.SIGINT)\n"
)
SETTLE_SECONDS = 10
EXIT_INTERRUPTED = 130  # the inside arena's exit after Ctrl-C, as cli.py returns it


def ollama_port(host):
    """Return the port of a loopback --host, refusing any other address."""
    url = urlparse(host)
    if url.hostname not in ("localhost", "127.0.0.1"):
        raise ReadinessError(
            f"the arena reaches Ollama only on this machine's loopback, not {host}; "
            "--street-fighter runs without the arena"
        )
    return url.port or 11434


def boundary(runtime, path):
    """Return the line every boxed run prints first: what the arena may touch."""
    return (
        f"arena: {runtime}, no network (checked), writes only {project.folder(path)}, "
        "reaches only Ollama, through hello-127"
    )


def tunnel_needed():
    """Return what a boxed run needs of hello-127, as `hello-127 X.Y.Z or later`."""
    return f"{TUNNEL} {'.'.join(map(str, TUNNEL_FLOOR))} or later"


def tunnel_standing():
    """Return (ok, status) for hello-127 on PATH, never raising.

    STATUS says what was found: `found 0.2.2`, `found 0.2.1, too old`,
    `no readable version`, or `not on PATH`.
    """
    if not shutil.which(TUNNEL):
        return False, "not on PATH"
    try:
        done = subprocess.run(
            [TUNNEL, "--version"], check=False, capture_output=True, text=True
        )
    except OSError:
        return False, "no readable version"
    found = re.match(rf"{re.escape(TUNNEL)} (\d+)\.(\d+)\.(\d+)", done.stdout)
    if done.returncode or not found:
        return False, "no readable version"
    version = tuple(int(part) for part in found.groups())
    shown = ".".join(found.groups())
    if version < TUNNEL_FLOOR:
        return False, f"found {shown}, too old"
    return True, f"found {shown}"


def check_tunnel():
    """Refuse a boxed run unless hello-127 is on PATH and new enough."""
    ok, status = tunnel_standing()
    if not ok:
        raise ReadinessError(
            f"the arena needs {tunnel_needed()} on PATH: {status}; "
            "--street-fighter runs without the arena"
        )


def needs_on_path():
    """Return the "needs on PATH:" section for run's page, with what was found."""
    return f"needs on PATH:\n  {tunnel_needed()}  {tunnel_standing()[1]}"


def runtime_standing(name):
    """Return `running`, `not running`, or `not on PATH` for NAME, never raising."""
    if not shutil.which(name):
        return "not on PATH"
    try:
        done = subprocess.run(RUNTIMES[name], check=False, capture_output=True)
    except OSError:
        return "not running"
    return "not running" if done.returncode else "running"


def pick_runtime():
    """Return the first runtime that is running, or refuse naming what was found."""
    found = []
    for name in RUNTIMES:
        status = runtime_standing(name)
        if status == "running":
            return name
        found.append(f"{name} {status}")
    raise ReadinessError(
        f"the arena needs Apple Container or Docker running: {', '.join(found)}; "
        "--street-fighter runs without the arena"
    )


def image_tag(version):
    """Return the image tag for this arena version."""
    return f"{IMAGE}:{version.replace(' ', '-').replace('(', '').replace(')', '')}"


def build_command(runtime, tag, context):
    """Return the command building the arena image from the shipped Dockerfile."""
    # No -q: Apple Container 1.6.0 hangs on it; call() captures the output anyway.
    return [runtime, "build", "-t", tag, str(context)]


def run_command(runtime, name, tag, path, suite_value):
    """Return the command starting the arena: no network, and only its mounts.

    The installed package is mounted read-only, so the arena runs exactly the
    host's code, and the host's local time read-only. The project folder is
    mounted read-write at its own path, and a folder suite read-only at its own.
    """
    command = [runtime, "run", "-d", "--rm", "--name", name, "--network", "none"]
    command += ["-v", f"{PACKAGE}:{INSIDE_PACKAGE}:ro", "-e", "PYTHONPATH=/opt/arena"]
    command += ["-v", "/etc/localtime:/etc/localtime:ro"]  # report times in local time
    target = project.folder(path).resolve()
    command += ["-v", f"{target}:{target}"]
    if suite.is_folder(suite_value):
        folder = Path(suite_value).resolve()
        command += ["-v", f"{folder}:{folder}:ro"]
    return [*command, tag, "sleep", "infinity"]


def tunnel_command(runtime, name, port):
    """Return the hello-127 command carrying Ollama into the arena."""
    spec = f"11434:127.0.0.1:{port}"
    return [TUNNEL, "tunnel", runtime, name, "--out", spec]


def inside_args(path, parsed):
    """Return the arena's own command line for inside the box.

    Paths become absolute, since the box mounts them at the same place.
    """
    args = [str(Path(path).resolve()), "--models", *parsed.models]
    suite_value = parsed.suite
    if suite.is_folder(suite_value):
        suite_value = f"{Path(suite_value).resolve()}/"
    args += ["--suite", suite_value, "--repeats", str(parsed.repeats)]
    args += ["--temperature", str(parsed.temperature), "--num-ctx", str(parsed.num_ctx)]
    args += ["--max-turns", str(parsed.max_turns)]
    args += ["--report-tokens", str(parsed.report_tokens), "--host", INSIDE_HOST]
    if parsed.seed is not None:
        args += ["--seed", str(parsed.seed)]
    if parsed.weights:
        args += ["--weights", ",".join(f"{k}={v}" for k, v in parsed.weights.items())]
    return args


def exec_command(runtime, name, args, version):
    """Return the command running the arena inside the box."""
    env = [
        "-e",
        f"OLLAMA_MODEL_ARENA_VERSION={version}",
        "-e",
        f"OLLAMA_MODEL_ARENA_RUNTIME={runtime}",
    ]
    return [
        runtime,
        "exec",
        *env,
        name,
        "python",
        "-m",
        "ollama_model_arena.inside",
        "run",
        *args,
    ]


def call(command, failure):
    """Run a command to completion, raising `failure` with its stderr when it fails."""
    try:
        done = subprocess.run(command, check=False, capture_output=True, text=True)
    except FileNotFoundError:
        raise ReadinessError(
            f"{command[0]} is not on PATH; --street-fighter runs without the arena"
        ) from None
    if done.returncode:
        message = f"{' '.join(command[:2])} failed: {done.stderr.strip()}"
        if failure is ReadinessError:
            message += "; --street-fighter runs without the arena"
        raise failure(message)
    return done.stdout


def wait_until_ready(runtime, name, tunnel):
    """Wait until Ollama answers inside the box, or the tunnel dies, or time runs out."""
    deadline = time.monotonic() + READY_SECONDS
    while time.monotonic() < deadline:
        if tunnel.poll() is not None:
            raise RuntimeFailure(f"the tunnel stopped: {tunnel.stderr.read().strip()}")
        probe = subprocess.run(
            [runtime, "exec", name, "python", "-c", PROBE],
            check=False,
            capture_output=True,
        )
        if probe.returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeFailure(f"Ollama did not answer inside the arena in {READY_SECONDS}s")


def check_no_network(runtime, name):
    """Refuse the run unless the box fails to reach every outside address."""
    probe = subprocess.run(
        [runtime, "exec", name, "python", "-c", NETWORK_PROBE],
        check=False,
        capture_output=True,
        text=True,
    )
    if probe.returncode:
        found = probe.stdout.strip() or probe.stderr.strip() or "no detail"
        raise ReadinessError(
            f"the arena reached the network ({found}), so the run stops; "
            "--street-fighter runs without the arena"
        )


def run(path, parsed, version):
    """Run the arena boxed, and return its exit code. Clean up on every exit."""
    check_tunnel()
    port = ollama_port(parsed.host)
    runtime = pick_runtime()
    tag = image_tag(version)
    name = f"ollama-model-arena-{os.getpid()}"

    with resources.as_file(resources.files(__package__) / "crib") as context:
        call(build_command(runtime, tag, context), ReadinessError)
    tunnel = None
    try:
        call(run_command(runtime, name, tag, path, parsed.suite), ReadinessError)
        tunnel = subprocess.Popen(
            tunnel_command(runtime, name, port),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            process_group=0,  # out of reach of Ctrl-C, which the host handles
        )
        wait_until_ready(runtime, name, tunnel)
        check_no_network(runtime, name)
        print(boundary(runtime, path), file=sys.stderr)
        args = inside_args(path, parsed)
        arena = subprocess.Popen(
            exec_command(runtime, name, args, version), process_group=0
        )
        try:
            return arena.wait()
        except KeyboardInterrupt:
            raise Interrupted(
                reported=pass_interrupt_inside(runtime, name, arena)
            ) from None
    finally:
        with interrupts.sheltered():
            if tunnel is not None:
                tunnel.terminate()
                tunnel.wait()
            subprocess.run(
                [runtime, "rm", "-f", name], check=False, capture_output=True
            )


def pass_interrupt_inside(runtime, name, arena):
    """Pass Ctrl-C to the arena inside, and wait for it to keep its run.

    The tunnel and the exec client run in their own process group, so Ctrl-C
    reaches the host alone: a tunnel it killed would cut Ollama off mid-case.
    A second exec sends the signal on, since no exec client passes it.
    Return True when the arena exited 130, having said so itself. A second
    Ctrl-C, or SETTLE_SECONDS gone by, stops the wait.
    """
    try:
        subprocess.run(
            [runtime, "exec", name, "python", "-c", INTERRUPT],
            check=False,
            capture_output=True,
            timeout=SETTLE_SECONDS,
        )
        return arena.wait(timeout=SETTLE_SECONDS) == EXIT_INTERRUPTED
    except KeyboardInterrupt, subprocess.TimeoutExpired:
        arena.kill()
        return False
