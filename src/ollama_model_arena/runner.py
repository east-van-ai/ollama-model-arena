"""The chat loop: send a case, answer tool calls with canned results, record it all."""

import json

from .client import OllamaError

WARM_UP_TOOL = {
    "type": "function",
    "function": {
        "name": "ping",
        "description": "Check that the service is up.",
        "parameters": {"type": "object", "properties": {}},
    },
}


def warm_up(chat):
    """Load the model with one untimed chat that also probes tool support.

    Return "ok", or "unsupported" when Ollama refuses tools for this model.
    """
    try:
        chat([{"role": "user", "content": "Reply with the word OK."}], [WARM_UP_TOOL])
    except OllamaError as failure:
        if failure.status == 400 and "does not support tools" in str(failure):
            return "unsupported"
        raise
    return "ok"


def probe_thinking(chat):
    """Ask the model to think once, and return how it answered.

    The outcome is "refused" when Ollama says the model cannot think,
    "thought" when the reply carries a `thinking` part, and "ignored" when it
    was accepted and nothing came back. Never scored, never timed.
    """
    try:
        message, _ = chat([{"role": "user", "content": "What is 17 times 3?"}], [])
    except OllamaError as failure:
        if failure.status == 400 and "does not support thinking" in str(failure):
            return {"outcome": "refused", "thinking": ""}
        raise
    thinking = message.get("thinking") or ""
    return {"outcome": "thought" if thinking else "ignored", "thinking": thinking}


def thinking_flag(claims, outcome):
    """Return a note when a model's thinking claim and its probe disagree, else None."""
    if claims and outcome != "thought":
        return f"claims thinking, {outcome} the request"
    if not claims and outcome == "thought":
        return "thought without claiming it"
    return None


def call_arguments(raw):
    """Return a tool call's arguments as a dict, decoding a JSON string if needed."""
    if isinstance(raw, dict):
        return raw
    try:
        decoded = json.loads(raw)
    except TypeError, json.JSONDecodeError:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def tool_result(case, name, args):
    """Return the canned result text for one tool call.

    A name the case never offered gets an error, as a real agent host would
    answer, worded by the suite. `read_skill` returns the skill's SKILL.md body.
    """
    offered = {tool["function"]["name"] for tool in case["tools"]}
    replies = case["replies"]
    if name not in offered:
        return json.dumps({"error": replies["unknown_tool"].format(name=name)})
    if name == "read_skill":
        skill = case["skills"].get(args.get("name"))
        if skill:
            return skill["body"]
        return json.dumps({"error": replies["unknown_skill"]})
    return json.dumps(case["responses"].get(name, {"ok": True}))


def run_case(chat, case, max_turns):
    """Run one case to a final answer or the turn limit, and return its record."""
    messages = [
        {"role": "system", "content": case["system"]},
        {"role": "user", "content": case["prompt"]},
    ]
    record = {
        "calls": [],
        "answer": "",
        "request_ms": [],
        "turn_limit": False,
        "error": None,
    }
    try:
        for _ in range(max_turns):
            message, elapsed_ms = chat(messages, case["tools"])
            record["request_ms"].append(round(elapsed_ms, 1))
            tool_calls = message.get("tool_calls") or []
            messages.append(
                {
                    "role": "assistant",
                    "content": message.get("content", ""),
                    "tool_calls": tool_calls,
                }
            )
            if not tool_calls:
                record["answer"] = message.get("content", "")
                return record
            for tool_call in tool_calls:
                name = tool_call["function"]["name"]
                args = call_arguments(tool_call["function"].get("arguments"))
                record["calls"].append({"tool": name, "args": args})
                messages.append(
                    {
                        "role": "tool",
                        "tool_name": name,
                        "content": tool_result(case, name, args),
                    }
                )
        record["turn_limit"] = True
    except OllamaError as failure:
        record["error"] = str(failure)
    return record


def run_model(chat, cases, repeats, max_turns, progress):
    """Run every case `repeats` times for one model and return the raw records.

    Repeats go suite by suite, so a case's repeats are never back to back.
    `progress` is called with each finished record.
    """
    status = warm_up(chat)
    results = {case["id"]: [] for case in cases}
    if status == "ok":
        for _ in range(repeats):
            for case in cases:
                record = run_case(chat, case, max_turns)
                results[case["id"]].append(record)
                progress(record)
    return status, results
