"""Failure tags: how a model failed a case, by plain rules over its calls and answer.

Tags show the shape of a failure and never feed the score.
"""

import json
import re

from . import scoring

MEANINGS = {
    "extra-call": "called a tool nobody needed",
    "skipped-step": "left out a step, then made a later one",
    "wrong-tool": "called another tool where the expected one was due",
    "skipped-skill": "acted without reading the skill first",
    "decoy-skill": "read a look-alike skill instead of the right one",
    "schema-fail": "sent arguments the tool's schema refuses",
    "call-as-text": "wrote the call out as text instead of making it",
    "hallucinated-tool": "called a tool that was never offered",
    "silent": "made no call and gave an empty answer",
    "turn-limit": "kept calling tools until the turn limit stopped it",
    "error": "the request to Ollama failed",
}
KINDS = tuple(MEANINGS)
EXAMPLE_WIDTH = 90
CALL_TEXT = re.compile(r'^\s*(```(json)?\s*)?\{\s*"name"\s*:')


def looks_like_a_call(answer):
    """Say whether an answer is a tool call written out as text, broken JSON included."""
    return bool(CALL_TEXT.match(answer))


def tags(case, record):
    """Return the failure kinds of one repeat of one case, in KINDS order."""
    expected = case["calls"]
    actual = record["calls"]
    matches = scoring.align(expected, actual)
    offered = {tool["function"]["name"]: tool for tool in case["tools"]}
    found = set()

    if record["error"]:
        found.add("error")
    if record["turn_limit"]:
        found.add("turn-limit")
    if not actual and not record["error"]:
        if looks_like_a_call(record["answer"]):
            found.add("call-as-text")
        elif not record["answer"].strip():
            found.add("silent")
    if any(call["tool"] not in offered for call in actual):
        found.add("hallucinated-tool")

    reads = [call for call in actual if call["tool"] == "read_skill"]
    wants_skill = bool(expected) and expected[0]["tool"] == "read_skill"
    if wants_skill:
        right = expected[0]["args"]["name"]
        if not reads and actual:
            found.add("skipped-skill")
        if any(
            call["args"].get("name") in case["skills"]
            and call["args"].get("name") != right
            for call in reads
        ):
            found.add("decoy-skill")

    # On a skill case, reading the right skill is expected and a decoy is its own tag.
    explained = {"read_skill"} if wants_skill else set()
    matched = {index for index in matches if index is not None}
    stray = [
        call
        for index, call in enumerate(actual)
        if index not in matched
        and call["tool"] in offered
        and call["tool"] not in explained
    ]
    missing = [
        position
        for position, (call, index) in enumerate(zip(expected, matches))
        if index is None and call["tool"] != "read_skill"
    ]
    if missing and stray:
        found.add("wrong-tool")
        stray = stray[1:]
    later_hit = any(
        matches[position] is not None
        for first in missing
        for position in range(first + 1, len(expected))
    )
    if missing and later_hit:
        found.add("skipped-step")
    if stray:
        found.add("extra-call")

    if any(
        not scoring.schema_valid(
            offered[call["tool"]]["function"]["parameters"], call["args"]
        )
        for call in actual
        if call["tool"] in offered
    ):
        found.add("schema-fail")

    return [kind for kind in KINDS if kind in found]


def example(record):
    """Return a short line showing what the model did: its calls, or its answer."""
    if record["error"]:
        text = f"error: {record['error']}"
    elif record["calls"]:
        text = "; ".join(
            f"{call['tool']}({json.dumps(call['args'], ensure_ascii=False)})"
            for call in record["calls"]
        )
    else:
        text = repr(record["answer"])
    return text if len(text) <= EXAMPLE_WIDTH else text[: EXAMPLE_WIDTH - 3] + "..."


def summary(per_case):
    """Return one entry per case and kind: how many repeats showed it, of how many.

    Each carries the first matching repeat as its example. Entries follow
    the suite's case order, then KINDS order within a case.
    """
    rows = []
    for case in per_case:
        repeats = case["repeats"]
        for kind in KINDS:
            hits = [rep for rep in repeats if kind in rep["failures"]]
            if hits:
                rows.append(
                    {
                        "kind": kind,
                        "case": case["id"],
                        "count": len(hits),
                        "repeats": len(repeats),
                        "example": example(hits[0]),
                    }
                )
    return rows


def lines(entries):
    """Return the failures view: per scored model, one line per case and kind.

    Each model's block opens with a header row. Lines follow the case grid's
    order, then KINDS order, whatever order an older report stored them in.
    """
    scored = [entry for entry in entries if entry["status"] == "ok"]
    if not scored:
        return "no scored models"
    out = []
    for number, entry in enumerate(scored, start=1):
        out.append(f"{number}  {entry['model']}")
        position = {
            case["id"]: index for index, case in enumerate(entry.get("cases", []))
        }
        rows = sorted(
            entry.get("failures", []),
            key=lambda row: (
                position.get(row["case"], len(position)),
                KINDS.index(row["kind"]),
            ),
        )
        if not rows:
            out.append("   no failures")
            out.append("")
            continue
        cells = [("Case", "Kind", "Repeats", "Example")]
        cells += [
            (
                row["case"],
                row["kind"],
                f"{row['count']}/{row['repeats']}",
                row["example"],
            )
            for row in rows
        ]
        widths = [max(len(cell[column]) for cell in cells) for column in range(3)]
        for case, kind, count, example in cells:
            out.append(
                f"   {case:<{widths[0]}}  {kind:<{widths[1]}}  "
                f"{count:<{widths[2]}}  {example}".rstrip()
            )
        out.append("")
    return "\n".join(out).rstrip()


def legend(entries):
    """Return what each failure kind the scored models hit means, in KINDS order.

    "" when no model failed anything.
    """
    hit = {
        row["kind"]
        for entry in entries
        if entry["status"] == "ok"
        for row in entry.get("failures", [])
    }
    kinds = [kind for kind in KINDS if kind in hit]
    if not kinds:
        return ""
    width = max(len(kind) for kind in ["Kind", *kinds])
    rows = [("Kind", "What it means"), *((kind, MEANINGS[kind]) for kind in kinds)]
    return "\n".join(f"  {kind:<{width}}  {text}" for kind, text in rows)


def attach(cases, entry):
    """Tag every repeat in a scored entry, and add the model's failure summary."""
    by_id = {case["id"]: case for case in cases}
    for case in entry["cases"]:
        for rep in case["repeats"]:
            rep["failures"] = tags(by_id[case["id"]], rep)
    entry["failures"] = summary(entry["cases"])
    return entry
