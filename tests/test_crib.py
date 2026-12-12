"""The Kiosk side of a boxed run: the command lines it builds, and its cleanup."""

import argparse
import subprocess
import types

import pytest

from ollama_model_arena import crib
from ollama_model_arena.errors import ReadinessError, RuntimeFailure


def parsed(**overrides):
    """Return run's parsed flags with defaults, as argparse would give them."""
    values = {
        "models": ["granite4:3b"],
        "suite": "stage-1",
        "repeats": 3,
        "temperature": 0.6,
        "num_ctx": 8192,
        "max_turns": 6,
        "report_tokens": 4096,
        "seed": None,
        "weights": {},
        "host": "http://localhost:11434",
    }
    return argparse.Namespace(**{**values, **overrides})


def test_the_box_has_no_network_and_only_its_mounts(tmp_path):
    """The arena starts with --network none, the package read-only, and the project."""
    (tmp_path / "ollama-model-arena").mkdir()
    command = crib.run_command("docker", "box", "tag", tmp_path, "stage-1")
    assert command[:3] == ["docker", "run", "-d"]
    assert command[command.index("--network") + 1] == "none"
    mounts = [command[i + 1] for i, token in enumerate(command) if token == "-v"]
    project = (tmp_path / "ollama-model-arena").resolve()
    assert f"{crib.PACKAGE}:{crib.INSIDE_PACKAGE}:ro" in mounts
    assert f"{project}:{project}" in mounts
    assert all(m.endswith(":ro") for m in mounts if not m.startswith(str(project)))
    assert command[-3:] == ["tag", "sleep", "infinity"]


def test_a_folder_suite_is_mounted_read_only(tmp_path):
    """A --suite folder is mounted at its own path, read-only."""
    command = crib.run_command("docker", "box", "tag", tmp_path, f"{tmp_path}/s/")
    assert f"{(tmp_path / 's').resolve()}:{(tmp_path / 's').resolve()}:ro" in command


@pytest.mark.parametrize("runtime", ["container", "docker"])
def test_the_build_is_never_quiet(runtime, tmp_path):
    """No -q: Apple Container 1.6.0 hangs on a quiet build."""
    command = crib.build_command(runtime, "tag", tmp_path)
    assert command == [runtime, "build", "-t", "tag", str(tmp_path)]


def test_tunnel_carries_only_ollama():
    """hello-127 forwards one port, into the named box, from loopback."""
    command = crib.tunnel_command("docker", "box", 11434)
    assert command[1:] == ["tunnel", "docker", "box", "--out", "11434:127.0.0.1:11434"]


def test_inside_args_repeat_every_setting(tmp_path):
    """The box gets the same settings, absolute paths, and the tunnel's Ollama."""
    args = crib.inside_args(tmp_path, parsed(seed=7, weights={"selection": 40.0}))
    assert args[0] == str(tmp_path.resolve())
    assert args[args.index("--host") + 1] == crib.INSIDE_HOST
    assert args[args.index("--seed") + 1] == "7"
    assert args[args.index("--weights") + 1] == "selection=40.0"
    assert args[args.index("--report-tokens") + 1] == "4096"


def test_a_remote_ollama_is_refused():
    """The arena reaches Ollama on loopback only; anything else points elsewhere."""
    with pytest.raises(ReadinessError, match="--street-fighter"):
        crib.ollama_port("http://10.0.0.5:11434")
    assert crib.ollama_port("http://127.0.0.1:9999") == 9999


def test_boundary_names_what_it_may_touch(tmp_path):
    """The first line says no network, and what it writes."""
    (tmp_path / "ollama-model-arena").mkdir()
    line = crib.boundary("docker", tmp_path)
    assert line.startswith("arena: docker, no network (checked), writes only ")
    assert line.endswith("reaches only Ollama, through hello-127")


def test_cleanup_runs_after_a_failure(monkeypatch, tmp_path):
    """When Ollama never answers inside, the tunnel stops and the box is removed."""
    calls = []

    tunnel = types.SimpleNamespace(
        stderr=None,
        poll=lambda: None,
        terminate=lambda: calls.append("terminate"),
        wait=lambda: None,
    )

    def run(command, **kwargs):
        """Pass build and start; fail every probe; record the removal."""
        calls.append(command[1])
        code = 1 if command[1] == "exec" else 0
        return subprocess.CompletedProcess(command, code, stdout="", stderr="")

    monkeypatch.setattr(crib, "check_tunnel", lambda: None)
    monkeypatch.setattr(crib, "pick_runtime", lambda: "docker")
    monkeypatch.setattr(crib.subprocess, "run", run)
    monkeypatch.setattr(crib.subprocess, "Popen", lambda *a, **k: tunnel)
    monkeypatch.setattr(crib, "READY_SECONDS", 0.01)
    monkeypatch.setattr(crib.time, "sleep", lambda seconds: None)
    with pytest.raises(RuntimeFailure, match="did not answer"):
        crib.run(tmp_path, parsed(), "0.1.0")
    assert calls[:2] == ["build", "run"]
    assert calls[-2:] == ["terminate", "rm"]


def test_a_missing_runtime_is_readiness(monkeypatch, tmp_path):
    """No docker on PATH is a readiness error that names the way out."""

    def run(command, **kwargs):
        """Fail the way a missing program fails."""
        raise FileNotFoundError(command[0])

    monkeypatch.setattr(crib, "check_tunnel", lambda: None)
    monkeypatch.setattr(crib, "pick_runtime", lambda: "docker")
    monkeypatch.setattr(crib.subprocess, "run", run)
    with pytest.raises(ReadinessError, match="--street-fighter"):
        crib.run(tmp_path, parsed(), "0.1.0")


def fake_tunnel(monkeypatch, path, stdout="", code=0):
    """Stand in for hello-127 on PATH (or not), answering --version with STDOUT."""
    monkeypatch.setattr(crib.shutil, "which", lambda name: path)
    calls = []

    def run(command, **kwargs):
        """Record the call and answer like hello-127 --version."""
        calls.append(command)
        return subprocess.CompletedProcess(command, code, stdout=stdout, stderr="")

    monkeypatch.setattr(crib.subprocess, "run", run)
    return calls


@pytest.mark.parametrize(
    ("path", "stdout", "code", "expected"),
    [
        (None, "", 0, (False, "not on PATH")),
        ("/bin/hello-127", "hello-127 0.2.2\n", 0, (True, "found 0.2.2")),
        ("/bin/hello-127", "hello-127 0.3.0\n", 0, (True, "found 0.3.0")),
        ("/bin/hello-127", "hello-127 0.2.1\n", 0, (False, "found 0.2.1, too old")),
        ("/bin/hello-127", "garbage\n", 0, (False, "no readable version")),
        ("/bin/hello-127", "hello-127 0.2.2\n", 1, (False, "no readable version")),
    ],
)
def test_tunnel_standing(monkeypatch, path, stdout, code, expected):
    """hello-127 is found, too old, unreadable, or missing from PATH."""
    fake_tunnel(monkeypatch, path, stdout, code)
    assert crib.tunnel_standing() == expected


def test_needs_on_path_names_the_floor_and_what_was_found(monkeypatch):
    """The section for run's page names hello-127's floor and the version found."""
    fake_tunnel(monkeypatch, "/bin/hello-127", "hello-127 0.2.2\n")
    assert crib.needs_on_path() == (
        "needs on PATH:\n  hello-127 0.2.2 or later  found 0.2.2"
    )


def test_a_boxed_run_without_hello_127_starts_nothing(monkeypatch, tmp_path):
    """No hello-127 on PATH refuses the run before any build, naming the way out."""
    calls = fake_tunnel(monkeypatch, None)
    with pytest.raises(ReadinessError) as refused:
        crib.run(tmp_path, parsed(), "0.1.0")
    assert str(refused.value) == (
        "the arena needs hello-127 0.2.2 or later on PATH: not on PATH; "
        "--street-fighter runs without the arena"
    )
    assert calls == []


def fake_runtimes(monkeypatch, standing):
    """Stand in for the runtimes: STANDING maps each name to its status."""
    probed = []

    def which(name):
        """Find a runtime unless it is not on PATH."""
        return None if standing.get(name) == "not on PATH" else f"/bin/{name}"

    def run(command, **kwargs):
        """Answer a status probe: exit 0 only when running."""
        probed.append(command[0])
        code = 0 if standing[command[0]] == "running" else 1
        return subprocess.CompletedProcess(command, code, stdout="", stderr="")

    monkeypatch.setattr(crib.shutil, "which", which)
    monkeypatch.setattr(crib.subprocess, "run", run)
    return probed


@pytest.mark.parametrize("status", ["running", "not running", "not on PATH"])
def test_runtime_standing(monkeypatch, status):
    """A runtime is running, installed but stopped, or missing from PATH."""
    fake_runtimes(monkeypatch, {"docker": status})
    assert crib.runtime_standing("docker") == status


def test_apple_container_comes_first(monkeypatch):
    """With both running, the arena picks Apple Container and never asks Docker."""
    probed = fake_runtimes(monkeypatch, {"container": "running", "docker": "running"})
    assert crib.pick_runtime() == "container"
    assert probed == ["container"]


def test_docker_when_apple_container_is_not_running(monkeypatch):
    """Apple Container stopped or missing, a running Docker is picked."""
    fake_runtimes(monkeypatch, {"container": "not running", "docker": "running"})
    assert crib.pick_runtime() == "docker"
    fake_runtimes(monkeypatch, {"container": "not on PATH", "docker": "running"})
    assert crib.pick_runtime() == "docker"


def test_no_runtime_running_is_readiness(monkeypatch):
    """Neither running refuses the run, naming what was found for each."""
    fake_runtimes(monkeypatch, {"container": "not running", "docker": "not on PATH"})
    with pytest.raises(ReadinessError) as refused:
        crib.pick_runtime()
    assert str(refused.value) == (
        "the arena needs Apple Container or Docker running: container not running, "
        "docker not on PATH; --street-fighter runs without the arena"
    )


def fake_box(monkeypatch, network_code, network_out="", arena=None):
    """Stand in for a box that comes up; its network probe exits NETWORK_CODE.

    ARENA answers the arena's `wait`; by default it exits 0. Return the steps
    in order: build, run, ready, network, arena, then interrupt and kill when
    Ctrl-C lands, then rm.
    """
    steps = []
    tunnel = types.SimpleNamespace(
        stderr=None, poll=lambda: None, terminate=lambda: None, wait=lambda: None
    )
    inside = types.SimpleNamespace(
        wait=arena or (lambda timeout=None: 0), kill=lambda: steps.append("kill")
    )

    def run(command, **kwargs):
        """Answer each runtime command the way a working box would."""
        step, code, out = command[1], 0, ""
        if command[1] == "exec" and crib.PROBE in command:
            step = "ready"
        elif command[1] == "exec" and crib.NETWORK_PROBE in command:
            step, code, out = "network", network_code, network_out
        elif command[1] == "exec" and crib.INTERRUPT in command:
            step = "interrupt"
        steps.append(step)
        return subprocess.CompletedProcess(command, code, stdout=out, stderr="")

    def popen(command, **kwargs):
        """Return the tunnel, or the arena for the exec running it."""
        assert kwargs.get("process_group") == 0, "Ctrl-C must reach the host alone"
        if command[1] == "exec":
            steps.append("arena")
            return inside
        return tunnel

    monkeypatch.setattr(crib, "check_tunnel", lambda: None)
    monkeypatch.setattr(crib, "pick_runtime", lambda: "container")
    monkeypatch.setattr(crib.subprocess, "run", run)
    monkeypatch.setattr(crib.subprocess, "Popen", popen)
    return steps


def test_the_box_proves_it_has_no_network_first(monkeypatch, capsys, tmp_path):
    """The network check runs once the box is up, then the line, then the arena."""
    steps = fake_box(monkeypatch, 0)
    assert crib.run(tmp_path, parsed(), "0.1.0") == 0
    assert steps == ["build", "run", "ready", "network", "arena", "rm"]
    assert "no network (checked)" in capsys.readouterr().err


def test_a_box_that_reaches_the_network_refuses(monkeypatch, capsys, tmp_path):
    """A probe that gets out refuses the run, naming where; the box still goes."""
    steps = fake_box(monkeypatch, 1, "reached 1.1.1.1:443\n")
    with pytest.raises(ReadinessError) as refused:
        crib.run(tmp_path, parsed(), "0.1.0")
    assert str(refused.value) == (
        "the arena reached the network (reached 1.1.1.1:443), so the run stops; "
        "--street-fighter runs without the arena"
    )
    assert steps == ["build", "run", "ready", "network", "rm"]
    assert capsys.readouterr().err == ""
