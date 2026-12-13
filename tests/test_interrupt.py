"""Ctrl-C: a started run keeps what finished, marked interrupted, and exits 130."""

import json
import os
import signal
import subprocess

import pytest
from test_cli import invoke, write_run
from test_crib import fake_box, parsed

from ollama_model_arena import (
    cli,
    cli_run,
    client,
    crib,
    interrupts,
    model_report,
    scoring,
)
from ollama_model_arena.errors import Interrupted


def scored(model):
    """Return a finished model's entry, as run_one would."""
    return {
        "model": model,
        "status": "ok",
        "score": 0.8,
        "criteria": dict.fromkeys(scoring.CRITERIA, 0.8),
        "avg_ms": 100.0,
    }


@pytest.fixture
def boxed_run(monkeypatch, tmp_path):
    """A project folder and a run that thinks it is already inside the box."""
    (tmp_path / "ollama-model-arena").mkdir()
    monkeypatch.setattr(cli_run, "INSIDE", "container")
    monkeypatch.setattr(client, "installed_models", lambda host: ["a:1", "b:1"])
    monkeypatch.setattr(client, "server_version", lambda host: "0.33.3")
    monkeypatch.setattr(model_report, "write", lambda folder, *_: None)
    return tmp_path


def the_run(root):
    """Return the one run folder under ROOT's project folder and its report."""
    (folder,) = (root / "ollama-model-arena").iterdir()
    return folder, json.loads((folder / "report.json").read_text())


def test_ctrl_c_mid_model_keeps_the_finished_ones(capsys, monkeypatch, boxed_run):
    """The finished model stays ranked; the one cut off is interrupted, unscored."""

    def run_one(model, *_):
        """Finish the first model, and take Ctrl-C on the second."""
        if model == "b:1":
            raise KeyboardInterrupt
        return scored(model)

    monkeypatch.setattr(cli_run, "run_one", run_one)
    monkeypatch.setattr(cli_run, "ask_report", lambda *_: ("text", None))
    code, out, err = invoke(capsys, "run", str(boxed_run), "--models", "a:1", "b:1")
    folder, data = the_run(boxed_run)
    assert code == cli.EXIT_INTERRUPTED == 130
    assert err.endswith(f"ollama-model-arena: interrupted, kept {folder}\n")
    assert "interrupted" in out.splitlines()[1]
    assert data["settings"]["interrupted"] is True
    assert data["settings"]["finished_at"]
    assert [(m["model"], m["status"], m["rank"]) for m in data["models"]] == [
        ("a:1", "ok", 1),
        ("b:1", "interrupted", None),
    ]


def test_ctrl_c_during_a_models_report_keeps_its_scores(capsys, monkeypatch, boxed_run):
    """Cut off while writing its own report, a model keeps its scores, not the file."""
    written = []

    def ask_report(*_):
        """Take Ctrl-C while the model writes its report."""
        raise KeyboardInterrupt

    monkeypatch.setattr(cli_run, "run_one", lambda model, *_: scored(model))
    monkeypatch.setattr(cli_run, "ask_report", ask_report)
    monkeypatch.setattr(model_report, "write", lambda *a: written.append(a))
    code, _, _ = invoke(capsys, "run", str(boxed_run), "--models", "a:1", "b:1")
    _, data = the_run(boxed_run)
    assert code == cli.EXIT_INTERRUPTED
    assert [(m["model"], m["status"]) for m in data["models"]] == [("a:1", "ok")]
    assert data["settings"]["models"] == ["a:1", "b:1"]
    assert written == []


def test_a_finished_run_is_not_marked(capsys, monkeypatch, boxed_run):
    """A run nobody interrupted carries no interrupted key and exits 0."""
    monkeypatch.setattr(cli_run, "run_one", lambda model, *_: scored(model))
    monkeypatch.setattr(cli_run, "ask_report", lambda *_: ("text", None))
    code, out, _ = invoke(capsys, "run", str(boxed_run), "--models", "a:1")
    _, data = the_run(boxed_run)
    assert code == cli.EXIT_OK
    assert "interrupted" not in data["settings"]
    assert "report: " in out


def test_ctrl_c_before_the_run_starts_writes_nothing(capsys, monkeypatch, boxed_run):
    """Before the first model, Ctrl-C leaves no run folder: one line, exit 130."""

    def installed_models(host):
        """Take Ctrl-C while the run checks its models."""
        raise KeyboardInterrupt

    monkeypatch.setattr(client, "installed_models", installed_models)
    code, out, err = invoke(capsys, "run", str(boxed_run), "--models", "a:1")
    assert code == cli.EXIT_INTERRUPTED
    assert (out, err) == ("", "\nollama-model-arena: interrupted\n")
    assert list((boxed_run / "ollama-model-arena").iterdir()) == []


def test_the_host_stays_quiet_when_the_box_said_so(capsys, monkeypatch, tmp_path):
    """The arena inside already reported the interrupt, so the host adds nothing."""
    (tmp_path / "ollama-model-arena").mkdir()
    monkeypatch.setattr(client, "installed_models", lambda host: ["a:1"])

    def boxed(*_):
        """Stand in for a boxed run the user stopped."""
        raise Interrupted(reported=True)

    monkeypatch.setattr(crib, "run", boxed)
    code, _, err = invoke(capsys, "run", str(tmp_path), "--models", "a:1")
    assert (code, err) == (cli.EXIT_INTERRUPTED, "")


def test_show_marks_an_interrupted_run(capsys, tmp_path):
    """The listing and the run's when-and-where line both say interrupted."""
    write_run(tmp_path, "report-stage-1-20261211-090000", interrupted=True)
    write_run(tmp_path, "report-stage-1-20261210-090000")
    _, out, _ = invoke(capsys, "show", str(tmp_path))
    first, second = out.splitlines()
    assert first.endswith("  (interrupted)")
    assert "interrupted" not in second
    _, out, _ = invoke(capsys, "show", str(tmp_path), "1")
    assert out.splitlines()[1].endswith(", interrupted")


def test_ctrl_c_as_the_box_starts_still_removes_it(monkeypatch, tmp_path):
    """Ctrl-C right as the container starts still removes it: no leak."""
    steps = fake_box(monkeypatch, 0)
    answer = crib.subprocess.run

    def run(command, **kwargs):
        """Start the container, then take Ctrl-C."""
        if command[1] == "run":
            answer(command, **kwargs)
            raise KeyboardInterrupt
        return answer(command, **kwargs)

    monkeypatch.setattr(crib.subprocess, "run", run)
    with pytest.raises(KeyboardInterrupt):
        crib.run(tmp_path, parsed(), "0.1.0")
    assert steps == ["build", "run", "rm"]


def test_ctrl_c_passes_inside_and_waits_for_the_arena(monkeypatch, tmp_path):
    """The host sends Ctrl-C into the box, waits for the arena's 130, then removes it."""
    waits = iter([KeyboardInterrupt, 130])

    def wait(timeout=None):
        """Take Ctrl-C first; then exit as the inside arena does."""
        answer = next(waits)
        if answer is KeyboardInterrupt:
            raise answer
        return answer

    steps = fake_box(monkeypatch, 0, arena=wait)
    with pytest.raises(Interrupted) as stopped:
        crib.run(tmp_path, parsed(), "0.1.0")
    assert stopped.value.reported is True
    assert steps == ["build", "run", "ready", "network", "arena", "interrupt", "rm"]


def test_a_second_ctrl_c_stops_waiting(monkeypatch, tmp_path):
    """Ctrl-C again while the host waits kills the exec and removes the box."""

    def wait(timeout=None):
        """Take Ctrl-C every time."""
        raise KeyboardInterrupt

    steps = fake_box(monkeypatch, 0, arena=wait)
    with pytest.raises(Interrupted) as stopped:
        crib.run(tmp_path, parsed(), "0.1.0")
    assert stopped.value.reported is False
    assert steps[-3:] == ["interrupt", "kill", "rm"]


def test_an_arena_that_never_settles_is_killed(monkeypatch, tmp_path):
    """Past SETTLE_SECONDS the host stops waiting, kills the exec, removes the box."""
    waits = iter([KeyboardInterrupt, subprocess.TimeoutExpired("exec", 10)])

    def wait(timeout=None):
        """Take Ctrl-C, then time out."""
        raise next(waits)

    steps = fake_box(monkeypatch, 0, arena=wait)
    with pytest.raises(Interrupted) as stopped:
        crib.run(tmp_path, parsed(), "0.1.0")
    assert stopped.value.reported is False
    assert steps[-3:] == ["interrupt", "kill", "rm"]


def test_sheltered_ignores_ctrl_c_then_restores_it():
    """Inside the block Ctrl-C does nothing; after it, the old handler is back."""
    before = signal.getsignal(signal.SIGINT)
    with interrupts.sheltered():
        os.kill(os.getpid(), signal.SIGINT)
    assert signal.getsignal(signal.SIGINT) is before
