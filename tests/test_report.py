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
    assert lines[2].split() == ["-", "gamma", "unsupported", *["-"] * 7]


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
