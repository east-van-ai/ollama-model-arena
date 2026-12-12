"""Suite folders: the built-in one loads, and malformed suites and cases are refused."""

import shutil

import pytest

from ollama_model_arena import suite, toolsets

STAGE_1 = suite.SUITES / "stage-1"
PROMPTS = suite.load("stage-1")["prompts"]


def test_built_in_suite_resolves_every_case():
    """stage-1 loads with every case resolved to tools and expected calls."""
    loaded = suite.load("stage-1")
    cases = loaded["cases"]
    assert loaded["name"] == "stage-1"
    assert loaded["weights"] == {}
    assert {case["type"] for case in cases} == {"native", "mcp", "skill"}
    assert any(len(case["tools"]) >= 15 for case in cases)
    assert any(len(case["tools"]) <= 4 for case in cases)


def test_built_in_toolsets_are_described():
    """Every built-in toolset carries a description, listed kind/name in first-use order."""
    described = suite.load("stage-1")["toolsets"]
    on_disk = {
        f"{path.parent.name}/{path.stem}" for path in STAGE_1.glob("toolsets/*/*.json")
    }
    assert set(described) == on_disk
    assert all(described.values())
    assert next(iter(described)) == "native/basic-3"


def test_built_in_skillsets_are_described():
    """Every skillset stage-1 uses carries a description from its suite.yaml."""
    described = suite.load("stage-1")["skillsets"]
    assert list(described) == ["dev-skills"]
    assert all(described.values())


def test_suite_without_description(tmp_path):
    """A suite with no description: line still loads, its description ""."""
    copy = tmp_path / "copy"
    shutil.copytree(STAGE_1, copy)
    text = (copy / "suite.yaml").read_text()
    start = text.index("description:")
    end = text.index("\n", start)
    (copy / "suite.yaml").write_text(text[:start] + text[end + 1 :])
    assert suite.load(str(copy))["description"] == ""


def test_skillset_without_description(tmp_path):
    """A suite with no skillsets map still loads, each skillset described as ""."""
    copy = tmp_path / "copy"
    shutil.copytree(STAGE_1, copy)
    text = (copy / "suite.yaml").read_text()
    start = text.index("skillsets:")
    end = text.index("\n\n", start)
    (copy / "suite.yaml").write_text(text[:start] + text[end + 2 :])
    assert suite.load(str(copy))["skillsets"] == {"dev-skills": ""}


def test_built_in_cases_are_described():
    """Every built-in case carries a description, with its toolset as kind/name."""
    described = suite.load("stage-1")["case_descriptions"]
    assert all(note["description"] for note in described.values())
    assert described["native-currency"]["toolset"] == "native/basic-3"
    assert described["skill-notes"]["toolset"] is None
    assert described["skill-notes"]["skillset"] == "dev-skills"
    assert described["native-currency"]["skillset"] is None


def test_toolset_without_description(tmp_path):
    """A toolset file with no description still loads, its description empty."""
    (tmp_path / "toolsets" / "native").mkdir(parents=True)
    (tmp_path / "toolsets" / "native" / "t.json").write_text('{"tools": []}')
    assert toolsets.load_toolset(tmp_path, "native", "t") == ([], "")


def test_skill_case_prepends_read_skill():
    """A skill expectation becomes a read_skill call ahead of the step calls."""
    calls = suite.expected_calls(
        "x", {"skill": "deploy", "calls": [{"tool": "deploy"}]}
    )
    assert calls == [
        {"tool": "read_skill", "args": {"name": "deploy"}},
        {"tool": "deploy", "args": {}},
    ]


def test_tool_none_means_no_calls():
    """`tool: none` expects zero calls."""
    assert suite.expected_calls("x", {"tool": "none"}) == []


def test_mcp_conversion():
    """An MCP tools/list entry becomes an Ollama function with its inputSchema."""
    converted = toolsets.mcp_to_ollama(
        {"name": "read_file", "description": "Read.", "inputSchema": {"type": "object"}}
    )
    assert converted == {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read.",
            "parameters": {"type": "object"},
        },
    }


def test_skillset_reads_frontmatter():
    """Each skill's name and description come from its SKILL.md frontmatter."""
    skills = toolsets.load_skillset(STAGE_1, "dev-skills")
    assert "deploy-preview" in skills
    assert skills["deploy-preview"]["body"].startswith("# Deploy a preview")


@pytest.mark.parametrize(
    "case, message",
    [
        ({"id": "a", "type": "native", "prompt": "p"}, "a: missing expect"),
        (
            {"id": "a", "type": "rpc", "prompt": "p", "expect": {}},
            "a: type must be one of",
        ),
        (
            {"id": "a", "type": "mcp", "prompt": "p", "expect": {}},
            "a: a mcp case needs a toolset",
        ),
        (
            {
                "id": "a",
                "type": "native",
                "toolset": "nope",
                "prompt": "p",
                "expect": {"tool": "none"},
            },
            "a: no toolset at native/nope.json",
        ),
        (
            {
                "id": "a",
                "type": "native",
                "toolset": "basic-3",
                "prompt": "p",
                "expect": {"tool": "fly"},
            },
            "a: expects tools it does not offer: fly",
        ),
        (
            {
                "id": "a",
                "type": "skill",
                "skillset": "dev-skills",
                "prompt": "p",
                "expect": {"skill": "ghost"},
            },
            "a: expects skill ghost",
        ),
    ],
)
def test_malformed_cases(case, message):
    """Each malformed case raises a SuiteError naming the case and the fault."""
    with pytest.raises(suite.SuiteError, match=message):
        suite.resolve(case, STAGE_1, PROMPTS)


def test_unknown_suite():
    """A suite name with no built-in folder is refused by name."""
    with pytest.raises(suite.SuiteError, match="no built-in suite named stage-9"):
        suite.load("stage-9")


def test_folder_suite_is_named_by_its_path(tmp_path):
    """A copied suite loads from a path with a slash and records that path."""
    copy = tmp_path / "stage-1"
    shutil.copytree(STAGE_1, copy)
    assert suite.load(f"{copy}/")["name"] == f"{copy}/"


def test_folder_without_suite_yaml(tmp_path):
    """A folder path with no suite.yaml is refused by path."""
    with pytest.raises(suite.SuiteError, match="no suite.yaml in"):
        suite.load(f"{tmp_path}/")


def test_prompts_come_from_the_suite(tmp_path):
    """Changing a prompt in a copy changes what the model sees; nothing in code."""
    copy = tmp_path / "stage-1"
    shutil.copytree(STAGE_1, copy)
    text = (copy / "suite.yaml").read_text()
    text = text.replace("You are a helpful assistant", "You are a terse assistant")
    (copy / "suite.yaml").write_text(text)
    case = suite.load(f"{copy}/")["cases"][0]
    assert case["system"].startswith("You are a terse assistant")


def test_missing_prompt_key(tmp_path):
    """A suite without a prompt the engine needs is refused, naming the key."""
    copy = tmp_path / "stage-1"
    shutil.copytree(STAGE_1, copy)
    text = (copy / "suite.yaml").read_text().replace("  unknown_skill:", "  unused:")
    (copy / "suite.yaml").write_text(text)
    with pytest.raises(suite.SuiteError, match="prompts missing: unknown_skill"):
        suite.load(f"{copy}/")


def test_prompts_md_quotes_every_prompt_and_names_every_case():
    """PROMPTS.md quotes each prompt as suite.yaml has it, and names every case."""
    doc = " ".join((STAGE_1 / "PROMPTS.md").read_text().split())
    loaded = suite.load("stage-1")
    for key, text in loaded["prompts"].items():
        assert " ".join(text.split()) in doc, key
    for case in loaded["cases"]:
        assert f"`{case['id']}`" in doc
        assert " ".join(case["prompt"].split()) in doc, case["id"]
