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


def test_summary_counts_and_orders_habits_first():
    """Counts are over the repeats, and a habit (every repeat) comes before a slip."""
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
        ("wrong-tool", "b", 2, 2),
        ("silent", "a", 1, 2),
    ]
    assert rows[0]["example"] == "x({})"
