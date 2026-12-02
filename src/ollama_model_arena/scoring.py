"""Deterministic scoring: matchers, call alignment, criteria, and the overall score.

Every function here is pure. A criterion with nothing to measure returns None,
and the overall score spreads the weights over the criteria that remain.
"""

import json
from collections import Counter
from statistics import mean

from jsonschema import validators

CRITERIA = ("selection", "args", "schema", "restraint", "result_use", "consistency")
DEFAULT_WEIGHTS = {
    "selection": 30,
    "args": 25,
    "schema": 15,
    "restraint": 15,
    "result_use": 10,
    "consistency": 5,
}


def is_number(value):
    """Say whether a value is an int or float, and not a bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def as_number(value):
    """Return a value as a float when it is a number or a numeric string, else None."""
    if is_number(value):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def value_matches(expected, actual):
    """Say whether an actual argument value satisfies the expected one.

    Strings compare trimmed and case-folded, numbers by value (so "250"
    matches 250), lists element by element. Two matchers widen a value:
    `{$contains: text}` for a substring, `{$in: [a, b]}` for any of several.
    """
    if isinstance(expected, dict) and len(expected) == 1:
        ((key, operand),) = expected.items()
        if key == "$contains":
            return str(operand).casefold() in str(actual).casefold()
        if key == "$in":
            return any(value_matches(option, actual) for option in operand)
    if is_number(expected):
        number = as_number(actual)
        return number is not None and abs(number - expected) < 1e-9
    if isinstance(expected, str):
        return (
            isinstance(actual, str)
            and expected.strip().casefold() == actual.strip().casefold()
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(value_matches(e, a) for e, a in zip(expected, actual))
        )
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and value_matches(value, actual[key])
            for key, value in expected.items()
        )
    return expected == actual


def align(expected_calls, actual_calls):
    """Match each expected call to an actual call with the same name, in order.

    Return one index into `actual_calls` per expected call, or None where no
    later actual call carries that name.
    """
    matches = []
    position = 0
    for expected in expected_calls:
        found = next(
            (
                i
                for i in range(position, len(actual_calls))
                if actual_calls[i]["tool"] == expected["tool"]
            ),
            None,
        )
        matches.append(found)
        if found is not None:
            position = found + 1
    return matches


def args_fraction(expected_args, actual_args):
    """Return the share of expected arguments whose values match."""
    hits = sum(
        1
        for key, value in expected_args.items()
        if key in actual_args and value_matches(value, actual_args[key])
    )
    return hits / len(expected_args)


def schema_valid(schema, args):
    """Say whether arguments validate against a tool's JSON schema."""
    validator = validators.validator_for(schema)
    return validator(schema).is_valid(args)


def hallucinated(case, call):
    """Say whether a call names a tool, or a skill, the case never offered."""
    offered = {tool["function"]["name"] for tool in case["tools"]}
    if call["tool"] not in offered:
        return True
    return (
        call["tool"] == "read_skill" and call["args"].get("name") not in case["skills"]
    )


def score_record(case, record):
    """Score one repeat of one case on every criterion except consistency."""
    expected = case["calls"]
    actual = record["calls"]
    matches = align(expected, actual)

    selection = None
    if expected:
        selection = sum(1 for index in matches if index is not None) / len(expected)

    with_args = [
        (call, index) for call, index in zip(expected, matches) if call["args"]
    ]
    args = None
    if with_args:
        args = mean(
            0.0 if index is None else args_fraction(call["args"], actual[index]["args"])
            for call, index in with_args
        )

    schemas = {
        tool["function"]["name"]: tool["function"]["parameters"]
        for tool in case["tools"]
    }
    known = [call for call in actual if call["tool"] in schemas]
    schema = None
    if known:
        schema = mean(
            1.0 if schema_valid(schemas[call["tool"]], call["args"]) else 0.0
            for call in known
        )

    # Every call that is not one of the expected ones costs restraint.
    restraint = 1.0
    if actual:
        aligned = sum(1 for index in matches if index is not None)
        restraint = aligned / len(actual)

    checks = case["answer"].get("contains", [])
    result_use = None
    if checks:
        answer = record["answer"].casefold()
        result_use = sum(1 for text in checks if str(text).casefold() in answer) / len(
            checks
        )

    return {
        "selection": selection,
        "args": args,
        "schema": schema,
        "restraint": restraint,
        "result_use": result_use,
        "hallucinated": [call["tool"] for call in actual if hallucinated(case, call)],
    }


def signature(record):
    """Return a hashable summary of a repeat's calls: names and normalized arguments."""
    return tuple(
        (call["tool"], json.dumps(call["args"], sort_keys=True, default=str).casefold())
        for call in record["calls"]
    )


def consistency(records):
    """Return the share of repeats agreeing with the most common call signature.

    None with fewer than two repeats, where agreement means nothing.
    """
    if len(records) < 2:
        return None
    counts = Counter(signature(record) for record in records)
    return counts.most_common(1)[0][1] / len(records)


def mean_or_none(values):
    """Return the mean of the values that are not None, or None if none are left."""
    present = [value for value in values if value is not None]
    return mean(present) if present else None


def overall(criteria, weights):
    """Return the 0-100 score: the weighted mean over criteria that are not None."""
    used = {
        name: weights[name]
        for name in CRITERIA
        if criteria[name] is not None and weights[name] > 0
    }
    total = sum(used.values())
    if not total:
        return None
    return 100 * sum(criteria[name] * weight for name, weight in used.items()) / total


def score_model(cases, results, weights):
    """Score one model's records: per-case detail, the criteria, and the overall score."""
    per_case = []
    for case in cases:
        records = results[case["id"]]
        scored = [score_record(case, record) for record in records]
        per_case.append(
            {
                "id": case["id"],
                "criteria": {
                    **{
                        name: mean_or_none(s[name] for s in scored)
                        for name in CRITERIA[:-1]
                    },
                    "consistency": consistency(records),
                },
                "repeats": [
                    {**record, "scores": s} for record, s in zip(records, scored)
                ],
            }
        )

    flat = [rep["scores"] for case in per_case for rep in case["repeats"]]
    criteria = {name: mean_or_none(s[name] for s in flat) for name in CRITERIA[:-1]}
    criteria["consistency"] = mean_or_none(
        case["criteria"]["consistency"] for case in per_case
    )
    request_ms = [
        ms for case in per_case for rep in case["repeats"] for ms in rep["request_ms"]
    ]
    return {
        "score": overall(criteria, weights),
        "criteria": criteria,
        "avg_ms": mean(request_ms) if request_ms else None,
        "hallucinated": sum(len(s["hallucinated"]) for s in flat),
        "cases": per_case,
    }


def rank(entries):
    """Order model entries by score and give each a rank; equal scores share one.

    Scores compare rounded to one decimal, as printed. Unscored models
    (unsupported) come last with rank None.
    """
    scored = sorted(
        (entry for entry in entries if entry.get("score") is not None),
        key=lambda entry: (-round(entry["score"], 1), entry["model"]),
    )
    previous = None
    for position, entry in enumerate(scored, start=1):
        shown = round(entry["score"], 1)
        entry["rank"] = previous[1] if previous and previous[0] == shown else position
        previous = (shown, entry["rank"])
    rest = [entry for entry in entries if entry.get("score") is None]
    for entry in rest:
        entry["rank"] = None
    return scored + rest
