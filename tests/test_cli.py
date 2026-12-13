"""The command surface: pages, grammar errors, exit codes, and the version line."""

import io
import json
import sys

import pytest

from ollama_model_arena import (
    args,
    cli,
    cli_models,
    cli_run,
    cli_suites,
    crib,
    scoring,
    suite,
)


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


def test_bare_run_prints_its_page(capsys, monkeypatch):
    """Bare `run` is a question: its docstring, its own --help, then what it needs."""
    monkeypatch.setattr(crib, "tunnel_standing", lambda: (True, "found 0.2.2"))
    code, out, _ = invoke(capsys, "run")
    assert code == cli.EXIT_OK
    page, needs = out.rstrip().rsplit("\n\n", 1)
    assert page.endswith(args.command_help(args.add_run).rstrip())
    assert needs == "needs on PATH:\n  hello-127 0.2.2 or later  found 0.2.2"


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


def test_runtime_is_no_flag(capsys):
    """The arena picks its runtime itself; --runtime is unknown."""
    code, _, err = invoke(capsys, "run", ".", "--models", "m", "--runtime", "docker")
    assert code == cli.EXIT_ARGPARSE
    assert "--runtime" in err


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


def test_unknown_suite_is_readiness(capsys, tmp_path):
    """An unknown suite is a readiness error with no usage line."""
    (tmp_path / "ollama-model-arena").mkdir()
    code, _, err = invoke(
        capsys, "run", str(tmp_path), "--suite", "stage-9", "--models", "m"
    )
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


def write_run(root, name, models=(), **extra):
    """Write a run folder with a minimal report.json under root's project folder."""
    folder = root / "ollama-model-arena" / name
    folder.mkdir(parents=True)
    payload = {"settings": {**SETTINGS, **extra}, "models": list(models)}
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
    lines = by_number.splitlines()
    assert lines[0].startswith("stage-1, 0 cases x 1 repeats")
    assert lines[1].startswith("started ")
    assert lines[3].startswith("Rank  Model")


def test_show_prints_where_the_run_ran_under_the_settings(capsys, tmp_path):
    """The when-and-where line follows the settings line, before the blank line."""
    write_run(tmp_path, "report-stage-1-20261001-090000", boxed=True, runtime="docker")
    _, out, _ = invoke(capsys, "show", str(tmp_path), "1")
    lines = out.splitlines()
    assert lines[1].endswith(", boxed (docker)")
    assert lines[3].startswith("Rank  Model")


def test_show_listing_marks_an_unboxed_run(capsys, tmp_path):
    """An unboxed run ends its listing line with (street-fighter); a boxed one not."""
    write_run(tmp_path, "report-stage-1-20261001-090000", boxed=True)
    write_run(tmp_path, "report-stage-1-20261002-090000", boxed=False)
    _, out, _ = invoke(capsys, "show", str(tmp_path))
    lines = out.splitlines()
    assert lines[0].endswith("(street-fighter)")
    assert not lines[1].endswith("(street-fighter)")


def test_show_prints_the_toolsets_under_the_ranked_table(capsys, tmp_path):
    """A run's toolsets print under the ranked table, as columns under a header row."""
    described = {"native/basic-3": "Three lookups.", "mcp/workspace-18": "Many."}
    write_run(tmp_path, "report-stage-1-20261001-090000", toolsets=described)
    _, out, _ = invoke(capsys, "show", str(tmp_path), "1")
    lines = out.splitlines()
    start = lines.index("toolsets:")
    assert lines[start : start + 5] == [
        "toolsets:",
        "  Kind    Set           Description",
        "  native  basic-3       Three lookups.",
        "  mcp     workspace-18  Many.",
        "",
    ]


def test_show_ends_with_the_failure_legend(capsys, tmp_path):
    """The page ends with what each failure kind the run hit means."""
    model = {
        "model": "m",
        "status": "ok",
        "rank": 1,
        "score": 50.0,
        "criteria": dict.fromkeys(scoring.CRITERIA),
        "avg_ms": None,
        "cases": [],
        "failures": [
            {"kind": "silent", "case": "c", "count": 1, "repeats": 1, "example": "''"}
        ],
    }
    write_run(tmp_path, "report-stage-1-20261001-090000", [model])
    _, out, _ = invoke(capsys, "show", str(tmp_path), "1")
    assert out.splitlines()[-3:] == [
        "",
        "  Kind    What it means",
        "  silent  made no call and gave an empty answer",
    ]


def test_show_lists_skillsets_after_the_toolsets(capsys, tmp_path):
    """A run's skillsets follow its toolsets in the same table, as kind skill."""
    write_run(
        tmp_path,
        "report-stage-1-20261001-090000",
        toolsets={"native/devops-3": "Deploy tools."},
        skillsets={"dev-skills": "Seven routines."},
    )
    _, out, _ = invoke(capsys, "show", str(tmp_path), "1")
    lines = out.splitlines()
    start = lines.index("toolsets:")
    assert lines[start + 1 : start + 4] == [
        "  Kind    Set         Description",
        "  native  devops-3    Deploy tools.",
        "  skill   dev-skills  Seven routines.",
    ]


def test_show_an_older_report_without_toolsets(capsys, tmp_path):
    """A report written before toolsets were recorded prints no toolsets block."""
    write_run(tmp_path, "report-stage-1-20261001-090000")
    _, out, _ = invoke(capsys, "show", str(tmp_path), "1")
    assert "toolsets:" not in out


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


def fake_models(monkeypatch, infos):
    """Stand in for Ollama with the given models and their capabilities."""
    from ollama_model_arena import client

    monkeypatch.setattr(client, "installed_models", lambda host: list(infos))
    monkeypatch.setattr(
        client,
        "model_info",
        lambda host, name: {
            "capabilities": infos[name][0],
            "parameter_size": infos[name][1],
            "family": "f",
            "quantization": "Q4",
            "context_length": infos[name][2],
        },
    )


def test_models_prints_a_table(capsys, monkeypatch):
    """models groups the models run skips last, under one header and shared widths."""
    fake_models(
        monkeypatch,
        {
            "bb:1": (["embedding"], "23M", 512),
            "a:1": (["completion", "tools"], "3.35B", None),
        },
    )
    code, out, _ = invoke(capsys, "models", "--host", "h")
    assert code == cli.EXIT_OK
    assert out.splitlines() == [
        "pulled models:",
        "  NAME  PARAMS  QUANT  CONTEXT  CAPABILITIES",
        "  a:1    3.35B  Q4           -  completion, tools",
        "",
        "not available for ollama-model-arena:",
        "  bb:1     23M  Q4         512  embedding",
    ]


def test_models_without_a_skip_has_no_footer(capsys, monkeypatch):
    """When every model has tools, nothing follows the table."""
    fake_models(monkeypatch, {"a:1": (["tools"], "3B", 4096)})
    code, out, _ = invoke(capsys, "models", "--host", "h")
    assert code == cli.EXIT_OK
    assert out.splitlines()[-1] == "  a:1       3B  Q4        4096  tools"


def test_models_with_none_pulled(capsys, monkeypatch):
    """No models pulled says so, with no table."""
    fake_models(monkeypatch, {})
    code, out, _ = invoke(capsys, "models", "--host", "h")
    assert code == cli.EXIT_OK
    assert out == "no models pulled\n"


def test_bare_models_prints_its_page_then_the_table(capsys, monkeypatch):
    """Typed alone, models prints its page, a blank line, then the table."""
    fake_models(monkeypatch, {"a:1": (["tools"], "3B", 4096)})
    code, out, _ = invoke(capsys, "models")
    page = cli.command_page(cli_models, args.add_models)
    assert code == cli.EXIT_OK
    assert out.startswith("        Ollama Model Arena -- Models\n")
    assert out == f"{page}\n\npulled models:\n" + (
        "  NAME  PARAMS  QUANT  CONTEXT  CAPABILITIES\n"
        "  a:1       3B  Q4        4096  tools\n"
    )


def test_models_with_ollama_down(capsys, monkeypatch):
    """models with Ollama unreachable is a readiness error."""
    from ollama_model_arena import client

    def down(host):
        """Fail the way an unreachable server fails."""
        raise client.OllamaError("cannot reach Ollama at x")

    monkeypatch.setattr(client, "installed_models", down)
    code, _, err = invoke(capsys, "models")
    assert code == cli.EXIT_ERROR
    assert err == "ollama-model-arena: cannot reach Ollama at x\n"


def test_models_stray(capsys):
    """A word after models is a stray."""
    code, _, err = invoke(capsys, "models", "x")
    assert code == cli.EXIT_ERROR
    assert "models takes nothing after it: 'x'" in err


def test_list_is_retired(capsys):
    """list is no longer a command: argparse refuses it."""
    code, _, err = invoke(capsys, "list")
    assert code == cli.EXIT_ARGPARSE
    assert "invalid choice: 'list'" in err


def test_run_help_points_to_suites(capsys):
    """run's --suite help points to 'suites' rather than listing them."""
    page = " ".join(args.command_help(args.add_run).split())
    assert "(default: stage-1; see 'suites')" in page


def test_bare_suites_prints_its_page_then_the_table(capsys):
    """Typed alone, suites prints its page, then each suite's cases by kind."""
    stage = suite.load("stage-1")
    loaded = stage["cases"]
    counts = [len(loaded)] + [
        sum(case["type"] == kind for case in loaded) for kind in suite.TYPES
    ]
    code, out, _ = invoke(capsys, "suites")
    page = cli.command_page(cli_suites, args.add_suites)
    assert code == cli.EXIT_OK
    assert out.startswith(f"{page}\n\nbuilt-in suites:\n")
    assert stage["description"]
    assert out.splitlines()[-2:] == [
        "  NAME     CASES  NATIVE  MCP  SKILL  DESCRIPTION",
        "  stage-1     {:>2}  {:>6}  {:>3}  {:>5}  {}  (default)".format(
            *counts, stage["description"]
        ),
    ]


def test_suites_stray(capsys):
    """A word after suites is a stray."""
    code, _, err = invoke(capsys, "suites", "x")
    assert code == cli.EXIT_ERROR
    assert "suites takes nothing after it: 'x'" in err


def test_a_model_not_pulled_is_readiness(capsys, monkeypatch, tmp_path):
    """A model Ollama does not have stops the run before it starts, exit 1."""
    from ollama_model_arena import client, crib

    (tmp_path / "ollama-model-arena").mkdir()
    monkeypatch.setattr(client, "installed_models", lambda host: ["m:latest"])
    monkeypatch.setattr(crib, "run", lambda *_: pytest.fail("the arena started"))
    code, _, err = invoke(capsys, "run", str(tmp_path), "--models", "m", "nope:1")
    assert code == cli.EXIT_ERROR
    assert err == "ollama-model-arena: model not pulled: nope:1\n"


def test_stray_after_street_fighter(capsys, monkeypatch):
    """A bare word after --street-fighter is a stray, and the run never starts."""
    monkeypatch.setattr(cli_run, "run", lambda *_: pytest.fail("action reached"))
    code, _, err = invoke(capsys, "run", ".", "--models", "m", "--street-fighter", "x")
    assert code == cli.EXIT_ERROR
    assert "run takes nothing after PATH: 'x'" in err
