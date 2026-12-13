"""Each model's own report: the cut at 100 lines, the header from code, the file."""

from ollama_model_arena import client, model_report, report, scoring, suite

ENTRY = {
    "model": "hf.co/x/y:Q4",
    "status": "ok",
    "rank": 2,
    "score": 61.5,
    "criteria": {name: None for name in scoring.CRITERIA} | {"selection": 0.5},
    "avg_ms": 1200.0,
    "capabilities": ["tools", "completion"],
    "family": "llama",
    "parameter_size": "3B",
    "quantization": "Q4_K_M",
    "thinking_probe": {
        "outcome": "ignored",
        "flag": "claims thinking, ignored the request",
    },
    "failures": [
        {"kind": "silent", "case": "c1", "count": 3, "repeats": 3, "example": "''"}
    ],
}
PROMPTS = suite.load("stage-1")["prompts"]
SETTINGS = {
    "suite": "stage-1",
    "cases": 13,
    "repeats": 3,
    "temperature": 0.6,
    "seed": None,
    "num_ctx": 8192,
    "max_turns": 6,
    "report_tokens": 4096,
    "started_at": "2026-12-13T15:59:57-07:00",
    "finished_at": "2026-12-13T16:02:18-07:00",
    "boxed": True,
    "runtime": "docker",
}


def test_short_text_is_kept_whole():
    """A reply within 100 lines is untouched."""
    assert model_report.cut("a\nb") == "a\nb"


def test_long_text_is_cut_with_a_note():
    """A reply past 100 lines keeps 100 and names the real length."""
    text = "\n".join(f"line {n}" for n in range(1, 241))
    kept = model_report.cut(text).splitlines()
    assert kept[99] == "line 100"
    assert kept[-1] == "> cut here: the model wrote 240 lines"


def test_the_prompt_carries_the_results_from_code():
    """The model is told its score, criteria, and failures, and is asked for Markdown."""
    seen = []

    def chat(messages, tools):
        """Record the prompt and reply in words."""
        seen.append((messages, tools))
        return {"role": "assistant", "content": "# My run"}, 1.0

    text, note = model_report.ask(chat, PROMPTS, "stage-1", ENTRY)
    prompt = seen[0][0][0]["content"]
    assert (text, note) == ("# My run", None)
    assert seen[0][1] == []
    assert "Score: 61.5 of 100." in prompt
    assert "- silent, c1, 3/3: ''" in prompt
    assert "at most 100 lines" in prompt


def test_a_failed_chat_becomes_the_note():
    """An Ollama failure leaves a note in place of the prose."""

    def chat(messages, tools):
        """Fail the way Ollama fails."""
        raise client.OllamaError("timed out")

    assert model_report.ask(chat, PROMPTS, "stage-1", ENTRY) == (
        None,
        "the model wrote no report: timed out",
    )


def test_file_has_the_header_then_the_prose(tmp_path):
    """The file is named safely, opens with facts from code, and ends with the prose."""
    path = model_report.write(tmp_path, ENTRY, "# My run", None, SETTINGS, 4)
    text = path.read_text()
    assert path.name == "hf.co-x-y-Q4.md"
    assert text.startswith("# hf.co/x/y:Q4\n")
    assert "Thinking probe: ignored (claims thinking, ignored the request)" in text
    assert "silent" in text
    assert text.endswith("---\n\n# My run\n")


def test_header_ends_its_failures_with_the_legend():
    """The failures block says what each kind this model hit means."""
    lines = model_report.header(ENTRY, SETTINGS, 4).splitlines()
    close = lines.index("```", lines.index("Failures:"))
    assert lines[close - 3 : close] == [
        "",
        "  Kind    What it means",
        "  silent  made no call and gave an empty answer",
    ]


def test_header_has_no_legend_without_failures():
    """A model that failed nothing gets no legend."""
    clean = {**ENTRY, "failures": []}
    assert "What it means" not in model_report.header(clean, SETTINGS, 4)


def test_header_names_the_rank_among_the_scored_models():
    """The facts open with the model's rank of how many were scored; one is singular."""
    lines = model_report.header(ENTRY, SETTINGS, 4).splitlines()
    assert "- Rank 2 of 4 scored models" in lines
    assert lines.index("- Rank 2 of 4 scored models") < lines.index(
        "- Capabilities: completion, tools"
    )
    alone = {**ENTRY, "rank": 1}
    assert "- Rank 1 of 1 scored model" in (
        model_report.header(alone, SETTINGS, 1).splitlines()
    )


def test_header_run_block_holds_the_settings_and_the_table_row():
    """Run: settings line, context line, then this model's table row, before Failures."""
    lines = model_report.header(ENTRY, SETTINGS, 4).splitlines()
    start = lines.index("Run:")
    assert lines[start + 2 : start + 5] == [
        "```text",
        report.settings_line(SETTINGS),
        "started 2026-12-13T15:59:57-07:00, took 2m 21s, boxed (docker)",
    ]
    row = lines[start + 8]
    assert row.split()[:4] == ["2", "hf.co/x/y:Q4", "61.5", "50"]
    assert lines[start + 9] == "```"
    assert lines.index("Failures:") > start + 9
