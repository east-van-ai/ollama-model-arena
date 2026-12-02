"""Scoring rules: matchers, alignment, criteria, the overall score, and ranking."""

import pytest

from ollama_model_arena import scoring
from ollama_model_arena.toolsets import read_skill_tool

READ_SKILL = read_skill_tool("Load a skill.", "The skill's name.")


def tool(name, properties=None, required=()):
    """Return an Ollama function tool with a simple object schema."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": name,
            "parameters": {
                "type": "object",
                "properties": properties or {},
                "required": list(required),
            },
        },
    }


WEATHER = tool("get_weather", {"city": {"type": "string"}}, ["city"])
TIME = tool("get_time", {"timezone": {"type": "string"}}, ["timezone"])


def case(calls, tools=(WEATHER, TIME), answer=None, skills=None):
    """Return a resolved case with the given expected calls."""
    return {
        "id": "c",
        "tools": list(tools),
        "skills": skills or {},
        "calls": calls,
        "answer": answer or {},
    }


def record(calls, answer=""):
    """Return a run record with the given actual calls."""
    return {
        "calls": calls,
        "answer": answer,
        "request_ms": [100.0],
        "turn_limit": False,
        "error": None,
    }


@pytest.mark.parametrize(
    "expected, actual, verdict",
    [
        ("Vancouver", " vancouver ", True),
        ("Vancouver", "Victoria", False),
        (250, "250", True),
        (250, 250.0, True),
        (250, "two fifty", False),
        ({"$contains": "dentist"}, "Call the Dentist", True),
        ({"$in": ["releases", "#releases"]}, "#Releases", True),
        ({"$in": ["releases"]}, "general", False),
        (["a", "b"], ["A", "b"], True),
        (["a", "b"], ["a"], False),
        (True, True, True),
    ],
)
def test_value_matches(expected, actual, verdict):
    """Each matcher accepts what it should and nothing more."""
    assert scoring.value_matches(expected, actual) is verdict


def test_align_matches_in_order_and_skips_extras():
    """Expected calls match later actual calls by name; a missing one is None."""
    expected = [{"tool": "a"}, {"tool": "b"}, {"tool": "c"}]
    actual = [{"tool": "b"}, {"tool": "a"}, {"tool": "x"}, {"tool": "b"}]
    assert scoring.align(expected, actual) == [1, 3, None]


def test_perfect_single_call():
    """The right tool with the right args and a used result scores 1 everywhere."""
    scores = scoring.score_record(
        case(
            [{"tool": "get_weather", "args": {"city": "Vancouver"}}],
            answer={"contains": ["rain"]},
        ),
        record([{"tool": "get_weather", "args": {"city": "Vancouver"}}], "Light rain."),
    )
    assert scores == {
        "selection": 1.0,
        "args": 1.0,
        "schema": 1.0,
        "restraint": 1.0,
        "result_use": 1.0,
        "hallucinated": [],
    }


def test_restraint_case_with_a_call():
    """A call where none was needed costs restraint; selection and args are N/A."""
    scores = scoring.score_record(
        case([]), record([{"tool": "get_time", "args": {"timezone": "UTC"}}])
    )
    assert scores["selection"] is None
    assert scores["args"] is None
    assert scores["restraint"] == 0.0


def test_restraint_case_without_a_call():
    """No call where none was needed is full restraint, and schema is N/A."""
    scores = scoring.score_record(case([]), record([]))
    assert scores["restraint"] == 1.0
    assert scores["schema"] is None


def test_hallucinated_tool_and_skill():
    """A tool or skill the case never offered is flagged and costs restraint."""
    skilled = case(
        [{"tool": "read_skill", "args": {"name": "real"}}],
        tools=(READ_SKILL,),
        skills={"real": {"description": "", "body": ""}},
    )
    scores = scoring.score_record(
        skilled,
        record(
            [
                {"tool": "read_skill", "args": {"name": "ghost"}},
                {"tool": "made_up", "args": {}},
            ]
        ),
    )
    assert scores["hallucinated"] == ["read_skill", "made_up"]
    assert scores["restraint"] == 0.5
    assert scores["args"] == 0.0


def test_schema_invalid_args():
    """Arguments missing a required property or of the wrong type fail the schema."""
    scores = scoring.score_record(
        case([{"tool": "get_weather", "args": {}}]),
        record(
            [
                {"tool": "get_weather", "args": {}},
                {"tool": "get_time", "args": {"timezone": 3}},
            ]
        ),
    )
    assert scores["schema"] == 0.0


def test_multi_step_partial():
    """A chain that skips its first step keeps half the selection and the later args."""
    expected = [
        {"tool": "get_time", "args": {"timezone": "UTC"}},
        {"tool": "get_weather", "args": {"city": "Paris"}},
    ]
    scores = scoring.score_record(
        case(expected), record([{"tool": "get_weather", "args": {"city": "paris"}}])
    )
    assert scores["selection"] == 0.5
    assert scores["args"] == 0.5


def test_consistency():
    """Consistency is the share of repeats matching the most common call signature."""
    same = record([{"tool": "get_time", "args": {"timezone": "UTC"}}])
    other = record([{"tool": "get_time", "args": {"timezone": "CET"}}])
    assert scoring.consistency([same]) is None
    assert scoring.consistency([same, same, other]) == pytest.approx(2 / 3)


def test_overall_renormalizes_over_applicable_criteria():
    """An N/A criterion drops out and the remaining weights carry the score."""
    criteria = dict.fromkeys(scoring.CRITERIA, None)
    criteria.update(selection=1.0, args=0.0)
    weights = {**scoring.DEFAULT_WEIGHTS, "selection": 30, "args": 10}
    assert scoring.overall(criteria, weights) == pytest.approx(75.0)


def test_overall_with_nothing_applicable():
    """A model with no applicable criterion has no score."""
    assert (
        scoring.overall(dict.fromkeys(scoring.CRITERIA, None), scoring.DEFAULT_WEIGHTS)
        is None
    )


def test_score_model_averages_repeats():
    """Model criteria average every run of every case, and latency every request."""
    one = case([{"tool": "get_weather", "args": {"city": "Vancouver"}}])
    good = record([{"tool": "get_weather", "args": {"city": "Vancouver"}}])
    bad = record([])
    scored = scoring.score_model([one], {"c": [good, bad]}, scoring.DEFAULT_WEIGHTS)
    assert scored["criteria"]["selection"] == 0.5
    assert scored["criteria"]["consistency"] == 0.5
    assert scored["avg_ms"] == 100.0


def test_rank_shares_ties_and_puts_unsupported_last():
    """Equal printed scores share a rank; unscored models have none and sort last."""
    entries = [
        {"model": "c", "status": "unsupported"},
        {"model": "b", "status": "ok", "score": 80.04},
        {"model": "a", "status": "ok", "score": 80.01},
        {"model": "d", "status": "ok", "score": 90.0},
    ]
    ranked = scoring.rank(entries)
    assert [(entry["model"], entry["rank"]) for entry in ranked] == [
        ("d", 1),
        ("a", 2),
        ("b", 2),
        ("c", None),
    ]
