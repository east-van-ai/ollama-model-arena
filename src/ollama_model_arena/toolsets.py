"""A suite's toolsets and skillsets on disk, turned into what Ollama's `tools` takes."""

import json

import yaml


class ToolsetError(Exception):
    """A toolset or skillset is missing or malformed."""


def read_skill_tool(description, name_description):
    """Return the `read_skill` tool, worded by the suite's prompts."""
    return {
        "type": "function",
        "function": {
            "name": "read_skill",
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": name_description}
                },
                "required": ["name"],
            },
        },
    }


def mcp_to_ollama(tool):
    """Convert one MCP `tools/list` entry to an Ollama function tool."""
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description", ""),
            "parameters": tool.get("inputSchema", {"type": "object", "properties": {}}),
        },
    }


def read_json(path):
    """Read a toolset JSON file, naming it when it is missing."""
    if not path.is_file():
        raise ToolsetError(f"no toolset at {path.parent.name}/{path.name}")
    return json.loads(path.read_text())


def load_toolset(root, kind, name):
    """Return a native or MCP toolset's Ollama tool list and its description.

    A native file holds `{"tools": [...]}` in Ollama's format. An MCP file
    holds a frozen `tools/list` result, bare or inside its JSON-RPC envelope.
    A top-level `description` is for the reader, never the model; "" when
    absent.
    """
    data = read_json(root / "toolsets" / kind / f"{name}.json")
    description = data.get("description", "")
    if kind == "native":
        return data["tools"], description
    tools = [mcp_to_ollama(tool) for tool in data.get("result", data)["tools"]]
    return tools, description


def split_frontmatter(text):
    """Return a SKILL.md's frontmatter as a dict, and its body."""
    _, header, body = text.split("---\n", 2)
    return yaml.safe_load(header), body.strip()


def load_skillset(root, name):
    """Return a suite's skillset as {skill name: {"description", "body"}}.

    Each skill is a directory holding a SKILL.md with `name` and
    `description` frontmatter, the same shape agent tools read.
    """
    folder = root / "skillsets" / name
    if not folder.is_dir():
        raise ToolsetError(f"no skillset named {name}")
    skills = {}
    for entry in sorted(folder.iterdir(), key=lambda item: item.name):
        skill_file = entry / "SKILL.md"
        if not skill_file.is_file():
            continue
        meta, body = split_frontmatter(skill_file.read_text())
        skills[meta["name"]] = {"description": meta["description"], "body": body}
    return skills


def skill_menu(skills):
    """Return the system-prompt lines listing each skill and its description."""
    return "\n".join(
        f"- {name}: {skill['description']}" for name, skill in skills.items()
    )


def schemas_by_name(tools):
    """Return each tool's parameter schema keyed by tool name."""
    return {tool["function"]["name"]: tool["function"]["parameters"] for tool in tools}
