"""The Kiosk side of a boxed run: build the arena, start it with no network, tunnel Ollama.

The arena is the Crib: a container with `--network none`. It sees one
writable folder, the project folder, and reaches one service, Ollama,
through hello-127 over the runtime's exec pipe. Everything here runs on the
host and stays small enough to read in one sitting.
"""

import os
import subprocess
import sys
import time
from importlib import resources
from pathlib import Path
from urllib.parse import urlparse

from . import project, suite
from .errors import ReadinessError, RuntimeFailure

RUNTIMES = ("docker", "container")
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
    target = project.folder(path)
    writes = f"writes only {target}" if target.is_dir() else "writes nothing"
    return (
        f"arena: {runtime}, no network, {writes}, reaches only Ollama, "
        "through hello-127"
    )


def tunnel_program():
    """Return the hello-127 command installed beside this Python."""
    beside = Path(sys.executable).parent / "hello-127"
    return str(beside) if beside.exists() else "hello-127"


def image_tag(version):
    """Return the image tag for this arena version."""
    return f"{IMAGE}:{version.replace(' ', '-').replace('(', '').replace(')', '')}"


def build_command(runtime, tag, context):
    """Return the command building the arena image from the shipped Dockerfile."""
    return [runtime, "build", "-q", "-t", tag, str(context)]


def run_command(runtime, name, tag, path, suite_value):
    """Return the command starting the arena: no network, two mounts at most.

    The installed package is mounted read-only, so the arena runs exactly the
    host's code, and the host's local time read-only. The project folder, when it exists, is mounted read-write at
    the same path, and a folder suite read-only at the same path.
    """
    command = [runtime, "run", "-d", "--rm", "--name", name, "--network", "none"]
    command += ["-v", f"{PACKAGE}:{INSIDE_PACKAGE}:ro", "-e", "PYTHONPATH=/opt/arena"]
    command += ["-v", "/etc/localtime:/etc/localtime:ro"]  # report times in local time
    target = project.folder(path).resolve()
    if target.is_dir():
        command += ["-v", f"{target}:{target}"]
    if suite.is_folder(suite_value):
        folder = Path(suite_value).resolve()
        command += ["-v", f"{folder}:{folder}:ro"]
    return [*command, tag, "sleep", "infinity"]


def tunnel_command(runtime, name, port):
    """Return the hello-127 command carrying Ollama into the arena."""
    spec = f"11434:127.0.0.1:{port}"
    return [tunnel_program(), "tunnel", runtime, name, "--out", spec]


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
            f"{command[0]} is not on PATH; start Docker, pick --runtime container, "
            "or use --street-fighter"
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


def run(path, parsed, version):
    """Run the arena boxed, and return its exit code. Clean up on every exit."""
    runtime = parsed.runtime
    port = ollama_port(parsed.host)
    tag = image_tag(version)
    name = f"ollama-model-arena-{os.getpid()}"
    print(boundary(runtime, path), file=sys.stderr)

    with resources.as_file(resources.files(__package__) / "crib") as context:
        call(build_command(runtime, tag, context), ReadinessError)
    call(run_command(runtime, name, tag, path, parsed.suite), ReadinessError)
    tunnel = None
    try:
        tunnel = subprocess.Popen(
            tunnel_command(runtime, name, port),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        wait_until_ready(runtime, name, tunnel)
        args = inside_args(path, parsed)
        command = exec_command(runtime, name, args, version)
        return subprocess.run(command, check=False).returncode
    finally:
        if tunnel is not None:
            tunnel.terminate()
            tunnel.wait()
        subprocess.run([runtime, "rm", "-f", name], check=False, capture_output=True)
