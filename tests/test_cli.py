"""The command surface: pages, grammar errors, exit codes, and the version line."""

import io
import json
import sys

import pytest

from ollama_model_arena import args, cli, cli_run


def invoke(capsys, *tokens):
    """Run the CLI and return its exit code, stdout, and stderr, however it exits."""
    try:
        code = cli.main(list(tokens))
    except SystemExit as stop:
        code = stop.code
    out, err = capsys.readouterr()
    return code, out, err


def test_bare_tool_prints_the_banner(capsys):
    """Bare `ollama-model-arena` prints the banner and the top-level help, exit 0."""
    code, out, _ = invoke(capsys)
    assert code == cli.EXIT_OK
    assert "Ollama Model Arena (ollama-model-arena)" in out
    assert "usage: ollama-model-arena init PATH" in out


def test_bare_run_prints_its_page(capsys):
    """Bare `ollama-model-arena run` is a question: its docstring, then its own --help."""
    code, out, _ = invoke(capsys, "run")
    assert code == cli.EXIT_OK
    assert out.rstrip().endswith(args.command_help(args.add_run).rstrip())


def test_run_help_starts_with_usage(capsys):
    """`ollama-model-arena run --help` opens with the command's own usage line."""
    code, out, _ = invoke(capsys, "run", "--help")
    assert code == 0
    assert out.startswith(f"usage: {cli_run.USAGE}")


def test_missing_path(capsys):
    """A run with flags but no PATH is a usage error, exit 1."""
    code, _, err = invoke(capsys, "run", "--models", "m")
    assert code == cli.EXIT_ERROR
    assert "ollama-model-arena: run needs PATH" in err
    assert f"Usage: {cli_run.USAGE}" in err


def test_stray_after_a_flag(capsys, monkeypatch):
    """A bare word after a value flag is a stray, and the run never starts."""
    monkeypatch.setattr(cli_run, "run", lambda *_: pytest.fail("action reached"))
    code, _, err = invoke(
        capsys, "run", ".", "--models", "m", "--repeats", "2", "extra"
    )
    assert code == cli.EXIT_ERROR
    assert "ollama-model-arena: run takes nothing after PATH: 'extra'" in err


def test_stray_after_suite_flag(capsys, monkeypatch):
    """A bare word after --suite's value is a stray too."""
    monkeypatch.setattr(cli_run, "run", lambda *_: pytest.fail("action reached"))
    code, _, err = invoke(
        capsys, "run", ".", "--suite", "stage-1", "extra", "--models", "m"
    )
    assert code == cli.EXIT_ERROR
    assert "run takes nothing after PATH: 'extra'" in err


def test_stray_after_path(capsys, monkeypatch):
    """A second positional is a stray."""
    monkeypatch.setattr(cli_run, "run", lambda *_: pytest.fail("action reached"))
    code, _, err = invoke(capsys, "run", ".", "more", "--models", "m")
    assert code == cli.EXIT_ERROR
    assert "takes nothing after PATH: 'more'" in err


def test_suite_defaults_to_the_latest(capsys, monkeypatch):
    """With no --suite, run gets the latest built-in suite."""
    seen = {}
    monkeypatch.setattr(
        cli_run, "run", lambda path, parsed: seen.update(s=parsed.suite)
    )
    invoke(capsys, "run", ".", "--models", "m")
    assert seen["s"] == "stage-1"


def test_path_not_a_directory(capsys, tmp_path):
    """A PATH that is not a directory is a readiness error naming it."""
    missing = tmp_path / "nope"
    code, _, err = invoke(capsys, "run", str(missing), "--models", "m")
    assert code == cli.EXIT_ERROR
    assert err == f"ollama-model-arena: not a directory: {missing}\n"


def test_missing_models_is_argparse(capsys):
    """--models is required, and argparse says so with exit 2."""
    code, _, err = invoke(capsys, "run", ".")
    assert code == cli.EXIT_ARGPARSE
    assert "--models" in err


@pytest.mark.parametrize(
    "flag, value",
    [("--repeats", "0"), ("--temperature", "3"), ("--weights", "speed=5")],
)
def test_bad_values(capsys, flag, value):
    """An out-of-range or unknown value is argparse's exit 2."""
    code, _, _ = invoke(capsys, "run", ".", "--models", "m", flag, value)
    assert code == cli.EXIT_ARGPARSE


def test_no_abbreviation(capsys):
    """A flag prefix is not accepted."""
    code, _, _ = invoke(capsys, "run", ".", "--model", "m")
    assert code == cli.EXIT_ARGPARSE


def test_version_both_spellings(capsys):
    """`ollama-model-arena version` and `ollama-model-arena --version` print the same line."""
    _, word, _ = invoke(capsys, "version")
    code, flag, _ = invoke(capsys, "--version")
    assert code == 0
    assert word == flag == f"{args.version_line()}\n"


def test_version_stray(capsys):
    """A word after `version` is a stray."""
    code, _, err = invoke(capsys, "version", "now")
    assert code == cli.EXIT_ERROR
    assert "version takes nothing after it: 'now'" in err


def test_unknown_suite_is_readiness(capsys):
    """An unknown suite is a readiness error with no usage line."""
    code, _, err = invoke(capsys, "run", ".", "--suite", "stage-9", "--models", "m")
    assert code == cli.EXIT_ERROR
    assert err == "ollama-model-arena: no built-in suite named stage-9\n"


def test_no_colour(capsys, monkeypatch):
    """Help pages carry no escape codes, even with colour forced."""
    monkeypatch.setenv("FORCE_COLOR", "1")
    _, top, _ = invoke(capsys)
    _, page, _ = invoke(capsys, "run")
    assert "\x1b[" not in top + page


def test_bare_show_prints_its_page(capsys):
    """Bare `ollama-model-arena show` is a question: its docstring, then its own --help."""
    code, out, _ = invoke(capsys, "show")
    assert code == cli.EXIT_OK
    assert out.rstrip().endswith(args.command_help(args.add_show).rstrip())


SETTINGS = {
    "suite": "stage-1",
    "cases": 0,
    "models": ["m"],
    "repeats": 1,
    "temperature": 0.6,
    "seed": None,
    "num_ctx": 8192,
    "started_at": "2026-10-15T00:00:00-07:00",
    "weights": {},
}


def write_run(root, name, models=()):
    """Write a run folder with a minimal report.json under root's project folder."""
    folder = root / "ollama-model-arena" / name
    folder.mkdir(parents=True)
    payload = {"settings": SETTINGS, "models": list(models)}
    (folder / "report.json").write_text(json.dumps(payload))
    return folder


def test_show_needs_a_project_folder(capsys, tmp_path):
    """show on a PATH with no project folder says how to make one."""
    code, _, err = invoke(capsys, "show", str(tmp_path))
    assert code == cli.EXIT_ERROR
    assert f"no project folder in {tmp_path}" in err
    assert f"ollama-model-arena init {tmp_path}" in err


def test_show_lists_runs_newest_first(capsys, tmp_path):
    """The listing numbers runs from 1, newest first, across suites."""
    write_run(tmp_path, "report-stage-1-20261001-090000")
    write_run(tmp_path, "report-other-20261125-090000", [{"model": "m", "rank": 1}])
    code, out, _ = invoke(capsys, "show", str(tmp_path))
    lines = out.splitlines()
    assert code == cli.EXIT_OK
    assert lines[0].split()[:2] == ["1", "report-other-20261125-090000"]
    assert lines[0].endswith("top: m")
    assert lines[1].split()[:2] == ["2", "report-stage-1-20261001-090000"]


def test_show_a_run_by_number_and_by_name(capsys, tmp_path):
    """RUN picks a run by its number or its name, and both print the same."""
    write_run(tmp_path, "report-stage-1-20261001-090000")
    _, by_number, _ = invoke(capsys, "show", str(tmp_path), "1")
    _, by_name, _ = invoke(
        capsys, "show", str(tmp_path), "report-stage-1-20261001-090000"
    )
    assert by_number == by_name
    assert by_number.startswith("stage-1, 0 cases x 1 repeats")


@pytest.mark.parametrize("ref", ["2", "report-nope"])
def test_show_unknown_run(capsys, tmp_path, ref):
    """A number past the list, or a name not found, points back to the listing."""
    write_run(tmp_path, "report-stage-1-20261001-090000")
    code, _, err = invoke(capsys, "show", str(tmp_path), ref)
    assert code == cli.EXIT_ERROR
    assert f"no run {ref}" in err
    assert f"ollama-model-arena show {tmp_path}" in err


def test_show_not_a_report(capsys, tmp_path):
    """A run folder whose report.json is not an arena report is refused by path."""
    folder = write_run(tmp_path, "report-stage-1-20261001-090000")
    (folder / "report.json").write_text("[1, 2]")
    code, _, err = invoke(capsys, "show", str(tmp_path), "1")
    assert code == cli.EXIT_ERROR
    assert err == (
        f"ollama-model-arena: not an arena report: {folder / 'report.json'}\n"
    )


def test_show_stray(capsys, tmp_path):
    """A third word, after RUN, is a stray."""
    code, _, err = invoke(capsys, "show", ".", "1", "2")
    assert code == cli.EXIT_ERROR
    assert "ollama-model-arena: show takes nothing after RUN: '2'" in err


def test_piped_input_is_ignored(capsys, monkeypatch, tmp_path):
    """Content on stdin is neither read nor refused: show prints the run, exit 0."""
    write_run(tmp_path, "report-stage-1-20261001-090000")
    monkeypatch.setattr(sys, "stdin", io.StringIO("junk\n"))
    code, out, err = invoke(capsys, "show", str(tmp_path), "1")
    assert code == cli.EXIT_OK
    assert out.startswith("stage-1, 0 cases x 1 repeats")
    assert err == ""
    assert sys.stdin.read() == "junk\n"


def test_list_shows_models_and_suites(capsys, monkeypatch):
    """list names each model with its capabilities and marks one without tools."""
    from ollama_model_arena import client

    monkeypatch.setattr(client, "installed_models", lambda host: ["b:1", "a:1"])
    infos = {
        "a:1": {"capabilities": ["completion", "tools"], "parameter_size": "3B"},
        "b:1": {"capabilities": ["embedding"], "parameter_size": "23M"},
    }
    monkeypatch.setattr(
        client,
        "model_info",
        lambda host, name: {**infos[name], "family": "f", "quantization": "Q4"},
    )
    code, out, _ = invoke(capsys, "list")
    lines = out.splitlines()
    assert code == cli.EXIT_OK
    assert lines[:3] == [
        "models:",
        "a:1  completion, tools  3B  Q4",
        "b:1  embedding  23M  Q4  unsupported",
    ]
    assert "stage-1  13 cases  (default)" in lines


def test_list_with_ollama_down(capsys, monkeypatch):
    """list with Ollama unreachable is a readiness error."""
    from ollama_model_arena import client

    def down(host):
        """Fail the way an unreachable server fails."""
        raise client.OllamaError("cannot reach Ollama at x")

    monkeypatch.setattr(client, "installed_models", down)
    code, _, err = invoke(capsys, "list")
    assert code == cli.EXIT_ERROR
    assert err == "ollama-model-arena: cannot reach Ollama at x\n"


def test_list_stray(capsys):
    """A word after list is a stray."""
    code, _, err = invoke(capsys, "list", "models")
    assert code == cli.EXIT_ERROR
    assert "list takes nothing after it: 'models'" in err


def test_stray_after_street_fighter(capsys, monkeypatch):
    """A bare word after --street-fighter is a stray, and the run never starts."""
    monkeypatch.setattr(cli_run, "run", lambda *_: pytest.fail("action reached"))
    code, _, err = invoke(capsys, "run", ".", "--models", "m", "--street-fighter", "x")
    assert code == cli.EXIT_ERROR
    assert "run takes nothing after PATH: 'x'" in err
