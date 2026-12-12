"""The project folder: init makes it, refuses to overwrite it, and names files safely."""

import json

import pytest

from ollama_model_arena import cli, project


def invoke(capsys, *tokens):
    """Run the CLI and return its exit code, stdout, and stderr, however it exits."""
    try:
        code = cli.main(list(tokens))
    except SystemExit as stop:
        code = stop.code
    out, err = capsys.readouterr()
    return code, out, err


def test_init_makes_the_folder_and_the_copy(capsys, tmp_path):
    """init makes ollama-model-arena/ holding a copy of the latest suite."""
    code, out, _ = invoke(capsys, "init", str(tmp_path))
    copy = tmp_path / "ollama-model-arena" / "stage-1"
    assert code == cli.EXIT_OK
    assert (copy / "suite.yaml").is_file()
    assert (copy / "toolsets" / "native" / "basic-3.json").is_file()
    assert (copy / "skillsets" / "dev-skills" / "deploy-preview" / "SKILL.md").is_file()
    assert f"made {tmp_path / 'ollama-model-arena'}" in out


def test_init_refuses_an_existing_folder(capsys, tmp_path):
    """A second init is refused, so an edited copy is never overwritten."""
    invoke(capsys, "init", str(tmp_path))
    code, _, err = invoke(capsys, "init", str(tmp_path))
    assert code == cli.EXIT_ERROR
    assert err == (
        f"ollama-model-arena: already a project folder: "
        f"{tmp_path / 'ollama-model-arena'}\n"
    )


def test_init_needs_a_directory(capsys, tmp_path):
    """A PATH that is not a directory is a readiness error."""
    code, _, err = invoke(capsys, "init", str(tmp_path / "nope"))
    assert code == cli.EXIT_ERROR
    assert "not a directory" in err


def test_init_stray(capsys, tmp_path):
    """A word after PATH is a stray, and nothing is made."""
    code, _, err = invoke(capsys, "init", str(tmp_path), "more")
    assert code == cli.EXIT_ERROR
    assert "init takes nothing after PATH: 'more'" in err
    assert not (tmp_path / "ollama-model-arena").exists()


def test_file_name_from_a_model_name():
    """Slashes and colons in a model name become dashes."""
    assert project.file_name("granite4:3b") == "granite4-3b"
    assert (
        project.file_name("hf.co/CohereLabs/tiny-aya-global-GGUF:Q4_K_M")
        == "hf.co-CohereLabs-tiny-aya-global-GGUF-Q4_K_M"
    )


def fake_ollama(monkeypatch, capabilities=("completion", "tools")):
    """Stand in for Ollama: one model installed, and every chat answers in words."""
    from ollama_model_arena import cli_run, client

    monkeypatch.setattr(cli_run, "INSIDE", "docker")
    monkeypatch.setattr(client, "installed_models", lambda host: ["m:latest"])
    monkeypatch.setattr(client, "server_version", lambda host: "0.0.0")
    monkeypatch.setattr(
        client,
        "model_info",
        lambda host, model: {
            "capabilities": capabilities,
            "family": "fam",
            "parameter_size": "1B",
            "quantization": "Q4",
        },
    )

    def chat_function(host, model, options, think=None):
        """Return a chat that never calls a tool, and refuses to think."""

        def chat(messages, tools):
            """Answer in words, or refuse the way Ollama refuses thinking."""
            if think:
                raise client.OllamaError('"m" does not support thinking', 400)
            return {"role": "assistant", "content": "ok"}, 1.0

        return chat

    monkeypatch.setattr(client, "chat_function", chat_function)


def test_run_writes_a_folder_inside_a_project(capsys, monkeypatch, tmp_path):
    """Inside a project folder, run writes report-SUITE-TIME/report.json there."""
    fake_ollama(monkeypatch)
    invoke(capsys, "init", str(tmp_path))
    code, out, _ = invoke(capsys, "run", str(tmp_path), "--models", "m")
    folders = list((tmp_path / "ollama-model-arena").glob("report-stage-1-*"))
    assert code == cli.EXIT_OK
    assert out.startswith("stage-1, 13 cases x 3 repeats")
    assert len(folders) == 1
    assert (folders[0] / "report.json").is_file()


@pytest.mark.parametrize("extra", [[], ["--street-fighter"]])
def test_run_without_a_project_folder_refuses(capsys, monkeypatch, tmp_path, extra):
    """No project folder refuses the run before Ollama is asked, naming init."""
    from ollama_model_arena import client

    def untouched(*args):
        """Fail the test if the run reaches Ollama."""
        raise AssertionError("the run asked Ollama")

    monkeypatch.setattr(client, "installed_models", untouched)
    code, out, err = invoke(capsys, "run", str(tmp_path), "--models", "m", *extra)
    assert code == cli.EXIT_ERROR
    assert out == ""
    assert err.strip() == (
        f"ollama-model-arena: no project folder in {tmp_path}: "
        f"make one with `ollama-model-arena init {tmp_path}`"
    )
    assert list(tmp_path.iterdir()) == []


def read_report(tmp_path):
    """Return the one report.json written under tmp_path's project folder."""
    (folder,) = (tmp_path / "ollama-model-arena").glob("report-*")
    return json.loads((folder / "report.json").read_text())


def test_report_records_model_facts_and_the_probe(capsys, monkeypatch, tmp_path):
    """Capabilities, details, and the thinking probe's outcome land per model."""
    fake_ollama(monkeypatch)
    invoke(capsys, "init", str(tmp_path))
    invoke(capsys, "run", str(tmp_path), "--models", "m", "--repeats", "1")
    (entry,) = read_report(tmp_path)["models"]
    assert entry["capabilities"] == ["completion", "tools"]
    assert entry["family"] == "fam"
    assert entry["thinking_probe"]["outcome"] == "refused"
    assert entry["thinking_probe"]["flag"] is None


def test_no_tools_capability_is_unsupported(capsys, monkeypatch, tmp_path):
    """A model without `tools` is unsupported, with its reason, and never chats."""
    fake_ollama(monkeypatch, capabilities=("completion",))
    from ollama_model_arena import client

    monkeypatch.setattr(
        client, "chat_function", lambda *a, **k: pytest.fail("model loaded")
    )
    invoke(capsys, "init", str(tmp_path))
    invoke(capsys, "run", str(tmp_path), "--models", "m")
    (entry,) = read_report(tmp_path)["models"]
    assert entry["status"] == "unsupported"
    assert entry["reason"] == "no tools capability"


def test_run_writes_one_markdown_file_per_scored_model(capsys, monkeypatch, tmp_path):
    """Inside a project folder, each scored model's own report lands beside report.json."""
    fake_ollama(monkeypatch)
    invoke(capsys, "init", str(tmp_path))
    invoke(capsys, "run", str(tmp_path), "--models", "m", "--repeats", "1")
    (folder,) = (tmp_path / "ollama-model-arena").glob("report-*")
    text = (folder / "m.md").read_text()
    assert text.startswith("# m\n")
    assert text.endswith("---\n\nok\n")
    assert read_report(tmp_path)["settings"]["report_tokens"] == 4096


def test_street_fighter_warns_counts_down_and_records_it(capsys, monkeypatch, tmp_path):
    """--street-fighter runs on the host after the warning, and the report says so."""
    from ollama_model_arena import cli_run

    fake_ollama(monkeypatch)
    monkeypatch.setattr(cli_run, "INSIDE", None)
    waits = []
    monkeypatch.setattr(cli_run.time, "sleep", waits.append)
    monkeypatch.setattr(
        cli_run.crib, "run", lambda *a: pytest.fail("the arena was started")
    )
    invoke(capsys, "init", str(tmp_path))
    _, _, err = invoke(
        capsys,
        "run",
        str(tmp_path),
        "--models",
        "m",
        "--repeats",
        "1",
        "--street-fighter",
    )
    assert err.startswith(
        "street: no arena, full network, full disk. Ctrl-C to stop. 3... 2... 1...\n"
    )
    assert waits == [1, 1, 1]
    settings = read_report(tmp_path)["settings"]
    assert (settings["boxed"], settings["runtime"]) == (False, None)
