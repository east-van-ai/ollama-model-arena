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
        "runtime": "docker",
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


def test_no_project_folder_means_no_writable_mount(tmp_path):
    """Outside a project folder, every mount is read-only."""
    command = crib.run_command("docker", "box", "tag", tmp_path, "stage-1")
    mounts = [command[i + 1] for i, token in enumerate(command) if token == "-v"]
    assert all(mount.endswith(":ro") for mount in mounts)


def test_a_folder_suite_is_mounted_read_only(tmp_path):
    """A --suite folder is mounted at its own path, read-only."""
    command = crib.run_command("docker", "box", "tag", tmp_path, f"{tmp_path}/s/")
    assert f"{(tmp_path / 's').resolve()}:{(tmp_path / 's').resolve()}:ro" in command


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
    assert "writes nothing" in crib.boundary("docker", tmp_path)
    (tmp_path / "ollama-model-arena").mkdir()
    line = crib.boundary("docker", tmp_path)
    assert line.startswith("arena: docker, no network, writes only ")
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

    monkeypatch.setattr(crib.subprocess, "run", run)
    with pytest.raises(ReadinessError, match="--street-fighter"):
        crib.run(tmp_path, parsed(), "0.1.0")
