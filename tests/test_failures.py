"""Failure tags: each kind from one faked repeat, and none on a clean one."""

import pytest

from ollama_model_arena import failures, suite

CASES = {case["id"]: case for case in suite.load("stage-1")["cases"]}


def record(calls=(), answer="", error=None, turn_limit=False):
    """Return one repeat's record with the given calls, given as (tool, args) pairs."""
    return {
        "calls": [{"tool": tool, "args": args} for tool, args in calls],
        "answer": answer,
        "error": error,
        "turn_limit": turn_limit,
        "request_ms": [1.0],
    }


@pytest.mark.parametrize(
    "case_id, rec, kinds",
    [
        (
            "native-restraint",
            record([("get_time", {"timezone": "Europe/Paris"})], "Paris"),
            ["extra-call"],
        ),
        (
            "native-chain",
            record(
                [
                    (
                        "send_email",
                        {"to": "Ana Silva", "subject": "Lunch", "body": "Late."},
                    )
                ],
                "Sent.",
            ),
            ["skipped-step"],
        ),
        (
            "mcp-config",
            record([("fetch_url", {"url": "config/settings.json"})]),
            ["wrong-tool"],
        ),
        (
            "skill-deploy",
            record([("deploy", {"environment": "preview"})], "Deployed."),
            ["skipped-step", "skipped-skill"],
        ),
        (
            "skill-deploy",
            record([("read_skill", {"name": "deploy-production"})], "Done."),
            ["decoy-skill"],
        ),
        (
            "native-currency",
            record(
                [
                    (
                        "convert_currency",
                        {"amount": "250", "from_currency": "USD", "to_currency": "CAD"},
                    )
                ],
                "342.75",
            ),
            ["schema-fail"],
        ),
        (
            "skill-notes",
            record(answer='{"name": "release-notes", "parameters": {}}'),
            ["call-as-text"],
        ),
        (
            "mcp-config",
            record(answer='{"name":"fetch_url",""parameters":{}}'),
            ["call-as-text"],
        ),
        ("native-weather", record([("teleport", {})], "Rain."), ["hallucinated-tool"]),
        ("skill-incident", record(), ["silent"]),
        ("native-weather", record(turn_limit=True), ["silent", "turn-limit"]),
        ("native-weather", record(error="boom"), ["error"]),
    ],
)
def test_each_kind(case_id, rec, kinds):
    """Each faked repeat gets exactly the kinds it shows."""
    assert failures.tags(CASES[case_id], rec) == kinds


def test_clean_repeat_has_no_tags():
    """A repeat that does what the case expects is tagged with nothing."""
    rec = record([("get_weather", {"city": "Vancouver"})], "Light rain, 9 C.")
    assert failures.tags(CASES["native-weather"], rec) == []


def test_summary_counts_in_case_order():
    """Counts are over the repeats, and entries follow the suite's case order."""
    per_case = [
        {
            "id": "a",
            "repeats": [
                {"failures": ["silent"], **record()},
                {"failures": [], **record()},
            ],
        },
        {
            "id": "b",
            "repeats": [
                {"failures": ["wrong-tool"], **record([("x", {})])},
                {"failures": ["wrong-tool"], **record([("x", {})])},
            ],
        },
    ]
    rows = failures.summary(per_case)
    assert [
        (row["kind"], row["case"], row["count"], row["repeats"]) for row in rows
    ] == [
        ("silent", "a", 1, 2),
        ("wrong-tool", "b", 2, 2),
    ]
    assert rows[1]["example"] == "x({})"


def test_lines_lead_with_the_case_in_case_order():
    """Each line starts with its case, in the grid's case order, whatever was stored."""
    entry = {
        "model": "m",
        "status": "ok",
        "cases": [{"id": "first"}, {"id": "second-case"}],
        "failures": [
            {
                "kind": "silent",
                "case": "second-case",
                "count": 3,
                "repeats": 3,
                "example": "''",
            },
            {
                "kind": "schema-fail",
                "case": "first",
                "count": 1,
                "repeats": 3,
                "example": "f({})",
            },
            {
                "kind": "extra-call",
                "case": "first",
                "count": 2,
                "repeats": 3,
                "example": "g({})",
            },
        ],
    }
    assert failures.lines([entry]).splitlines() == [
        "1  m",
        "   Case         Kind         Repeats  Example",
        "   first        extra-call   2/3      g({})",
        "   first        schema-fail  1/3      f({})",
        "   second-case  silent       3/3      ''",
    ]


def test_every_kind_has_a_meaning():
    """Each failure kind carries a one-line meaning for the legend."""
    assert all(failures.MEANINGS[kind] for kind in failures.KINDS)


def test_legend_lists_the_kinds_hit_once_in_kind_order():
    """The legend names each kind any scored model hit, once, in KINDS order."""
    entries = [
        {"status": "ok", "failures": [{"kind": "silent"}, {"kind": "extra-call"}]},
        {"status": "ok", "failures": [{"kind": "extra-call"}]},
        {"status": "unsupported", "failures": [{"kind": "error"}]},
    ]
    assert failures.legend(entries).splitlines() == [
        "  Kind        What it means",
        "  extra-call  called a tool nobody needed",
        "  silent      made no call and gave an empty answer",
    ]


def test_legend_is_empty_when_nothing_failed():
    """No failures, no legend."""
    assert failures.legend([{"status": "ok", "failures": []}]) == ""
