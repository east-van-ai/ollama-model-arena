"""The chat loop, driven by a scripted chat in place of Ollama."""

import json

from ollama_model_arena import runner, suite
from ollama_model_arena.client import OllamaError


def scripted(*replies):
    """Return a chat callable answering with each reply in turn, and its message log."""
    seen = []
    queue = list(replies)

    def chat(messages, tools):
        """Record the messages and return the next scripted reply."""
        seen.append([dict(message) for message in messages])
        return queue.pop(0), 50.0

    return chat, seen


def call(name, /, **args):
    """Return an assistant message making one tool call."""
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"function": {"name": name, "arguments": args}}],
    }


def say(text):
    """Return an assistant message with a final answer."""
    return {"role": "assistant", "content": text}


CASES = {case["id"]: case for case in suite.load("stage-1")["cases"]}


def test_tool_result_feeds_the_next_turn():
    """A tool call is answered with the case's canned result, then the answer lands."""
    chat, seen = scripted(
        call("get_weather", city="Vancouver"), say("Light rain, 9 C.")
    )
    record = runner.run_case(chat, CASES["native-weather"], max_turns=6)
    assert record["calls"] == [{"tool": "get_weather", "args": {"city": "Vancouver"}}]
    assert record["answer"] == "Light rain, 9 C."
    assert record["request_ms"] == [50.0, 50.0]
    tool_message = seen[1][-1]
    assert tool_message["role"] == "tool"
    assert json.loads(tool_message["content"])["condition"] == "light rain"


def test_unknown_tool_gets_an_error_result():
    """A hallucinated tool name is answered with an error, and the loop goes on."""
    chat, seen = scripted(call("teleport"), say("Sorry."))
    record = runner.run_case(chat, CASES["native-weather"], max_turns=6)
    assert json.loads(seen[1][-1]["content"]) == {"error": "unknown tool: teleport"}
    assert record["answer"] == "Sorry."


def test_read_skill_returns_the_body():
    """read_skill answers with the SKILL.md body of the named skill."""
    chat, seen = scripted(call("read_skill", name="deploy-preview"), say("Done."))
    runner.run_case(chat, CASES["skill-deploy"], max_turns=6)
    assert seen[1][-1]["content"].startswith("# Deploy a preview")


def test_string_arguments_are_decoded():
    """Arguments arriving as a JSON string are decoded to a dict."""
    message = {
        "role": "assistant",
        "tool_calls": [
            {"function": {"name": "get_weather", "arguments": '{"city": "Paris"}'}}
        ],
    }
    chat, _ = scripted(message, say("ok"))
    record = runner.run_case(chat, CASES["native-weather"], max_turns=6)
    assert record["calls"][0]["args"] == {"city": "Paris"}


def test_turn_limit():
    """A model that keeps calling tools stops at the turn limit with no answer."""
    chat, _ = scripted(*[call("get_time", timezone="UTC")] * 3)
    record = runner.run_case(chat, CASES["native-weather"], max_turns=3)
    assert record["turn_limit"] is True
    assert record["answer"] == ""
    assert len(record["calls"]) == 3


def test_warm_up_marks_unsupported():
    """Ollama's 400 for a model without tools marks it unsupported."""

    def chat(messages, tools):
        """Refuse tools the way Ollama does."""
        raise OllamaError("x does not support tools", 400)

    assert runner.run_model(chat, list(CASES.values()), 1, 6, print) == (
        "unsupported",
        {case_id: [] for case_id in CASES},
    )


def test_probe_outcomes():
    """The probe reads a refusal, a reply without thinking, and one with it."""

    def refusing(messages, tools):
        """Refuse the way Ollama refuses thinking."""
        raise OllamaError('"m" does not support thinking', 400)

    quiet, _ = scripted(say("51"))
    thinker, _ = scripted({"role": "assistant", "content": "51", "thinking": "17*3"})
    assert runner.probe_thinking(refusing)["outcome"] == "refused"
    assert runner.probe_thinking(quiet)["outcome"] == "ignored"
    assert runner.probe_thinking(thinker) == {"outcome": "thought", "thinking": "17*3"}


def test_thinking_flag():
    """A claim and an outcome that disagree get a note; agreement gets none."""
    assert (
        runner.thinking_flag(True, "ignored") == "claims thinking, ignored the request"
    )
    assert runner.thinking_flag(False, "thought") == "thought without claiming it"
    assert runner.thinking_flag(True, "thought") is None
    assert runner.thinking_flag(False, "refused") is None
