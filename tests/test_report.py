"""The ranked table and the case grid, built from report entries."""

from ollama_model_arena import report, scoring

FACTS = {
    "parameter_size": "3.2B",
    "quantization": "Q4_K_M",
    "context_length": 131072,
    "capabilities": ["tools", "completion"],
}


def entry(model, rank, case_criteria, status="ok", **facts):
    """Return a report entry with one criteria dict per case, ids c1, c2, ...

    FACTS, Ollama's facts about the model, are left out unless given.
    """
    if status != "ok":
        return {"model": model, "status": status, "rank": None}
    cases = [
        {
            "id": f"c{number}",
            "criteria": {**dict.fromkeys(scoring.CRITERIA), **criteria},
        }
        for number, criteria in enumerate(case_criteria, start=1)
    ]
    return {
        "model": model,
        "status": "ok",
        "rank": rank,
        "score": 50.0,
        "criteria": dict.fromkeys(scoring.CRITERIA, 0.5),
        "avg_ms": 1000.0,
        "cases": cases,
        **facts,
    }


def test_case_grid_columns_follow_rank_and_skip_unsupported():
    """Scored models become numbered columns in order; unsupported ones are left out."""
    entries = [
        entry("alpha", 1, [{"selection": 1.0}, {"restraint": 0.0}], **FACTS),
        entry("beta", 2, [{"selection": 0.5}, {}], **FACTS),
        entry("gamma", None, [], status="unsupported"),
    ]
    grid = report.case_grid(entries, scoring.DEFAULT_WEIGHTS)
    assert grid.splitlines() == [
        "models:",
        "     Model  Params  Quant   Context  Capabilities",
        "  1  alpha    3.2B  Q4_K_M   131072  completion, tools",
        "  2  beta     3.2B  Q4_K_M   131072  completion, tools",
        "",
        "Case    1    2",
        "c1    100   50",
        "c2      0    -",
    ]


def test_case_grid_ends_each_row_with_the_case_description():
    """With case descriptions, each row ends with its toolset name and what it asks."""
    entries = [entry("alpha", 1, [{"selection": 1.0}, {"restraint": 0.0}])]
    described = {
        "c1": {"toolset": "native/basic-3", "description": "Convert a currency."},
        "c2": {"toolset": None, "description": "Answer, call nothing."},
    }
    grid = report.case_grid(entries, scoring.DEFAULT_WEIGHTS, described)
    assert grid.splitlines()[4:] == [
        "Case    1  Offers   What it asks",
        "c1    100  basic-3  Convert a currency.",
        "c2      0  -        Answer, call nothing.",
    ]


def test_case_grid_with_nothing_scored():
    """A report with no scored model says so instead of an empty grid."""
    assert report.case_grid([entry("gamma", None, [], status="unsupported")], {}) == (
        "no scored models"
    )


def test_table_marks_unsupported():
    """An unsupported model shows its status in the Score column and dashes elsewhere."""
    lines = report.table([entry("gamma", None, [], status="unsupported")]).splitlines()
    assert lines[2].split() == ["-", "gamma", "unsupported", *["-"] * 8]


def test_case_grid_marks_a_fact_the_report_lacks():
    """A report from before a fact was recorded prints '-' in its place."""
    older = {**FACTS, "context_length": None}
    grid = report.case_grid([entry("alpha", 1, [{}], **older)], {})
    assert (
        grid.splitlines()[2] == "  1  alpha    3.2B  Q4_K_M        -  completion, tools"
    )


def test_case_grid_names_every_set_a_case_offers():
    """Offers names the toolset, then the skillset; '-' when a case offers neither."""
    entries = [entry("alpha", 1, [{}, {}, {}])]
    described = {
        "c1": {
            "toolset": "native/devops-3",
            "skillset": "dev-skills",
            "description": "",
        },
        "c2": {"toolset": None, "skillset": "dev-skills", "description": ""},
        "c3": {"toolset": None, "skillset": None, "description": ""},
    }
    grid = report.case_grid(entries, scoring.DEFAULT_WEIGHTS, described)
    assert [line.split("  ")[-1].strip() for line in grid.splitlines()[5:]] == [
        "devops-3 + dev-skills",
        "dev-skills",
        "-",
    ]


SETTINGS = {
    "suite": "stage-1",
    "cases": 13,
    "repeats": 3,
    "temperature": 0.6,
    "seed": None,
    "num_ctx": 8192,
    "started_at": "2026-12-12T13:26:10-07:00",
}


def test_duration_drops_leading_zero_units_and_keeps_inner_ones():
    """Seconds alone, then minutes, then hours; an inner zero unit stays."""
    assert report.duration(45) == "45s"
    assert report.duration(41 * 60 + 12) == "41m 12s"
    assert report.duration(3600 + 4 * 60 + 12) == "1h 4m 12s"
    assert report.duration(3605) == "1h 0m 5s"


def test_total_sums_every_request_and_prints_after_avg_ms():
    """Total sums request_ms over all cases and repeats, the last column."""
    timed = entry("alpha", 1, [{}, {}])
    timed["cases"][0]["repeats"] = [{"request_ms": [30000.0, 40000.0]}]
    timed["cases"][1]["repeats"] = [{"request_ms": [47000.0]}, {"request_ms": []}]
    assert report.total_ms(timed) == 117000.0
    header, _, row = report.table([timed]).splitlines()
    assert header.split()[-3:] == ["Avg", "ms", "Total"]
    assert row.endswith("1000  1m 57s")


def test_total_is_a_dash_without_requests():
    """A model with no timed request shows '-' under Total."""
    untimed = entry("alpha", 1, [{}])
    assert report.total_ms(untimed) is None
    assert report.table([untimed]).splitlines()[2].endswith("-")


START = "started 2026-12-12T13:26:10-07:00"


def test_settings_line_ends_with_the_turn_limit_and_token_cap():
    """max_turns and report_tokens follow num_ctx; each is left out when missing."""
    full = {**SETTINGS, "max_turns": 6, "report_tokens": 4096}
    assert report.settings_line(full).endswith(
        "num_ctx 8192, max_turns 6, report_tokens 4096"
    )
    assert report.settings_line(SETTINGS).endswith("num_ctx 8192")


def test_context_line_starts_with_the_time_and_duration():
    """The start time leads; took and interrupted follow when recorded."""
    assert report.context_line(SETTINGS) == START
    finished = {**SETTINGS, "finished_at": "2026-12-12T14:07:22-07:00"}
    assert report.context_line(finished) == f"{START}, took 41m 12s"
    cut = {**finished, "interrupted": True}
    assert report.context_line(cut) == f"{START}, took 41m 12s, interrupted"


def test_context_line_says_whether_the_run_was_boxed():
    """Boxed names its runtime; unboxed reads street-fighter."""
    boxed = {**SETTINGS, "boxed": True, "runtime": "docker"}
    assert report.context_line(boxed) == f"{START}, boxed (docker)"
    unboxed = {**SETTINGS, "boxed": False, "runtime": None}
    assert report.context_line(unboxed) == f"{START}, street-fighter, not boxed"


def test_context_line_closes_with_the_versions():
    """The Ollama and arena versions close the line, with or without the box."""
    versions = {"ollama_version": "0.40.22", "arena_version": "0.2.0"}
    boxed = {**SETTINGS, "boxed": True, "runtime": "docker", **versions}
    assert report.context_line(boxed) == (
        f"{START}, boxed (docker), ollama 0.40.22, arena 0.2.0"
    )
    assert report.context_line({**SETTINGS, **versions}) == (
        f"{START}, ollama 0.40.22, arena 0.2.0"
    )
