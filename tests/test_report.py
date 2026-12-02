"""The ranked table and the case grid, built from report entries."""

from ollama_model_arena import report, scoring


def entry(model, rank, case_criteria, status="ok"):
    """Return a report entry with one criteria dict per case, ids c1, c2, ..."""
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
    }


def test_case_grid_columns_follow_rank_and_skip_unsupported():
    """Scored models become numbered columns in order; unsupported ones are left out."""
    entries = [
        entry("alpha", 1, [{"selection": 1.0}, {"restraint": 0.0}]),
        entry("beta", 2, [{"selection": 0.5}, {}]),
        entry("gamma", None, [], status="unsupported"),
    ]
    grid = report.case_grid(entries, scoring.DEFAULT_WEIGHTS)
    assert grid.splitlines() == [
        "1  alpha",
        "2  beta",
        "",
        "Case    1    2",
        "c1    100   50",
        "c2      0    -",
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
