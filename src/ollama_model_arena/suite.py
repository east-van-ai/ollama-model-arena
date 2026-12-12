"""Load a suite folder, check every case, and resolve its toolsets and skillsets."""

from importlib import resources
from pathlib import Path

import yaml

from . import toolsets

SUITES = resources.files(__package__) / "suites"
LATEST_SUITE = "stage-1"
TYPES = ("native", "mcp", "skill")
PROMPT_KEYS = (
    "system",
    "skills",
    "read_skill",
    "read_skill_name",
    "unknown_tool",
    "unknown_skill",
    "report",
)


class SuiteError(Exception):
    """A suite folder is missing or a case in it is malformed."""


def is_folder(name_or_path):
    """Return whether a --suite value names a folder on disk: any value with a slash."""
    return "/" in name_or_path


def suite_root(name_or_path):
    """Return the folder for a built-in suite name, or for a path holding a slash."""
    if is_folder(name_or_path):
        root = Path(name_or_path)
        if not (root / "suite.yaml").is_file():
            raise SuiteError(f"no suite.yaml in {name_or_path}")
        return root
    root = SUITES / name_or_path
    if not (root / "suite.yaml").is_file():
        raise SuiteError(f"no built-in suite named {name_or_path}")
    return root


def built_in():
    """Return the built-in suite names, sorted."""
    return sorted(
        entry.name for entry in SUITES.iterdir() if (entry / "suite.yaml").is_file()
    )


def check_prompts(prompts):
    """Refuse a suite whose prompts block lacks a key the engine needs."""
    missing = [key for key in PROMPT_KEYS if key not in (prompts or {})]
    if missing:
        raise SuiteError(f"prompts missing: {', '.join(missing)}")
    return prompts


def expected_calls(case_id, expect):
    """Return a case's expected calls as a list of {"tool", "args"}.

    `tool`/`args` is shorthand for one call and `tool: none` for zero. A
    `skill` prepends the `read_skill` call that loads it.
    """
    if "calls" in expect:
        calls = [
            {"tool": call["tool"], "args": call.get("args", {})}
            for call in expect["calls"]
        ]
    elif expect.get("tool") == "none":
        calls = []
    elif "tool" in expect:
        calls = [{"tool": expect["tool"], "args": expect.get("args", {})}]
    elif "skill" in expect:
        calls = []
    else:
        raise SuiteError(f"{case_id}: expect needs tool, calls, or skill")
    if "skill" in expect:
        calls.insert(0, {"tool": "read_skill", "args": {"name": expect["skill"]}})
    return calls


def resolve(case, root, prompts):
    """Return a runnable case: prompts, tools, skills, and what is expected."""
    case_id = case.get("id", "<no id>")
    missing = [key for key in ("id", "type", "prompt", "expect") if key not in case]
    if missing:
        raise SuiteError(f"{case_id}: missing {', '.join(missing)}")
    if case["type"] not in TYPES:
        raise SuiteError(f"{case_id}: type must be one of {', '.join(TYPES)}")
    if case["type"] == "skill" and "skillset" not in case:
        raise SuiteError(f"{case_id}: a skill case needs a skillset")
    if case["type"] != "skill" and "toolset" not in case:
        raise SuiteError(f"{case_id}: a {case['type']} case needs a toolset")

    try:
        kind = "mcp" if case["type"] == "mcp" else "native"
        tools, description = (
            toolsets.load_toolset(root, kind, case["toolset"])
            if "toolset" in case
            else ([], "")
        )
        skills = (
            toolsets.load_skillset(root, case["skillset"]) if "skillset" in case else {}
        )
    except toolsets.ToolsetError as failure:
        raise SuiteError(f"{case_id}: {failure}") from None

    system = prompts["system"]
    if skills:
        read_skill = toolsets.read_skill_tool(
            prompts["read_skill"], prompts["read_skill_name"]
        )
        tools = [read_skill, *tools]
        system += prompts["skills"].format(menu=toolsets.skill_menu(skills))

    expect = case["expect"]
    calls = expected_calls(case_id, expect)
    offered = {tool["function"]["name"] for tool in tools}
    unknown = [call["tool"] for call in calls if call["tool"] not in offered]
    if unknown:
        raise SuiteError(
            f"{case_id}: expects tools it does not offer: {', '.join(unknown)}"
        )
    if "skill" in expect and expect["skill"] not in skills:
        raise SuiteError(
            f"{case_id}: expects skill {expect['skill']}, not in its skillset"
        )

    return {
        "id": case["id"],
        "type": case["type"],
        "description": case.get("description", ""),
        "skillset": case.get("skillset"),
        "toolset": f"{kind}/{case['toolset']}" if "toolset" in case else None,
        "toolset_description": description,
        "prompt": case["prompt"],
        "system": system,
        "tools": tools,
        "skills": skills,
        "responses": case.get("responses", {}),
        "calls": calls,
        "answer": expect.get("answer", {}),
        "replies": {
            "unknown_tool": prompts["unknown_tool"],
            "unknown_skill": prompts["unknown_skill"],
        },
    }


def load(name_or_path):
    """Return a suite as a dict: name, description, weights, prompts, cases, sets, root.

    `toolsets` maps each toolset the cases use, as kind/name, to its
    description, in order of first use. `skillsets` does the same for each
    skillset, its description taken from the suite's `skillsets:` map. No
    model sees either. `case_descriptions` maps each case id to its toolset,
    skillset, and description, for the reader of a report.

    A built-in suite is named by its `name:`. A folder suite is named by the
    path it was given, so an edited copy never reads as the built-in one.
    """
    root = suite_root(name_or_path)
    data = yaml.safe_load((root / "suite.yaml").read_text())
    prompts = check_prompts(data.get("prompts"))
    cases = [resolve(case, root, prompts) for case in data.get("cases", [])]
    if not cases:
        raise SuiteError(f"suite {name_or_path} has no cases")
    ids = [case["id"] for case in cases]
    duplicates = sorted({case_id for case_id in ids if ids.count(case_id) > 1})
    if duplicates:
        raise SuiteError(f"duplicate case ids: {', '.join(duplicates)}")
    name = name_or_path if is_folder(name_or_path) else data.get("name", root.name)
    return {
        "name": name,
        "description": data.get("description", ""),
        "weights": data.get("weights", {}),
        "prompts": prompts,
        "cases": cases,
        "toolsets": {
            case["toolset"]: case["toolset_description"]
            for case in cases
            if case["toolset"]
        },
        "skillsets": {
            case["skillset"]: (data.get("skillsets") or {}).get(case["skillset"], "")
            for case in cases
            if case["skillset"]
        },
        "case_descriptions": {
            case["id"]: {
                "toolset": case["toolset"],
                "skillset": case["skillset"],
                "description": case["description"],
            }
            for case in cases
        },
        "root": root,
    }
