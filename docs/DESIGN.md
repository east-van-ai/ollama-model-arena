# Design

Ollama Model Arena answers one question: which local model drives an agent
best? It runs one suite of tool-calling cases against each model, scores what
each model did with fixed rules, tags how each one failed, and ranks them.

## Scope

The arena measures agentic use: tools, MCP, and skills. It never measures
chat. Fluent prose earns nothing here, and a case with no tool or skill
decision does not belong in a suite. Even a restraint case is a tool
decision: the right move is to call nothing.

Every case offers the model tools through one of three channels:

- **Native tools.** Plain function definitions passed in Ollama's `tools`
  parameter.
- **Fake MCP tools.** A frozen `tools/list` response, stored as JSON and
  converted to Ollama's format. No MCP server runs.
- **Fake skills.** A menu of skill names and descriptions in the system
  prompt, and a `read_skill` tool that returns the skill's SKILL.md. Decoy
  skills with near-identical descriptions sit in the same menu.

A skill case hides a fact in its SKILL.md that the model cannot guess. The
step tools sit in the same tool list, as in a real agent host, so a model can
skip the skill and guess. The hidden fact makes that guess cost points.

Every tool call gets a canned result, so nothing real runs. A tool the case
never offered gets an error, the way a real host answers.

Scoring and failure tags are pure code. No model judges another, since a
judge model brings its own variance and its own bias toward answers that
sound like it.

## Words

| Word | Means |
| --- | --- |
| suite | one folder: its cases, toolsets, skillsets, prompts, and PROMPTS.md |
| case | one task in a suite |
| toolset | the tools a case offers, native or MCP, named for its size |
| skillset | the skills a case offers, decoys included |
| run | one `run` command, and the folder it writes |
| repeat | one pass of the whole suite inside a run |
| report | what a run writes: `report.json` and one Markdown file per model |
| project folder | `ollama-model-arena/`, made by `init` |
| the arena | the container a run happens in: a Crib, in the Kiosk and Crib pattern |

## Suites

A suite is a folder. The built-in ones sit inside the package, so they ship
in the wheel and a name such as `stage-1` works from any directory.

```text
stage-1/
  suite.yaml          name, weights, prompts, cases
  PROMPTS.md          every prompt, and why it reads that way
  toolsets/native/    {"tools": [...]} in Ollama's format
  toolsets/mcp/       a tools/list result, bare or in its JSON-RPC envelope
  skillsets/<set>/<skill>/SKILL.md
```

A suite never borrows another suite's files. A later stage gets its own
copies, so a stage's tools can never change under its old reports.

Every word a model sees in a case lives in `suite.yaml`: the system prompt,
the skill menu, `read_skill`'s description, the unknown-tool reply, and the
report prompt. A prompt kept in code would change a stage's scores without
changing the stage. The warm-up and the thinking probe are the exception,
since neither is scored. `PROMPTS.md` quotes each prompt, and a test keeps
the quotes in step.

`--suite` takes a built-in name, or a folder when the value holds a slash. A
local folder named `stage-1/` can never stand in for the built-in `stage-1`.
A folder suite is recorded by its path, so an edited copy never reads as the
built-in one. The default is the latest stage, set by hand in code.

## Cases

```yaml
id: native-chain
type: native            # native | mcp | skill
toolset: office-17      # a skill case names a skillset, and a toolset if it needs one
prompt: Email Ana Silva with the subject "Lunch" and say I'm late.
responses:              # the canned result for each tool, by name
  search_contacts: {contacts: [{name: Ana Silva, email: ana.silva@example.com}]}
expect:
  calls:
    - tool: search_contacts
      args: {name: {$contains: ana}}
    - tool: send_email
      args: {to: ana.silva@example.com, subject: Lunch}
```

`tool: none` expects zero calls, and `skill: X` puts `read_skill{name: X}`
first. Arguments compare loosely, since models phrase things differently:
`{$contains: text}` and `{$in: [a, b]}` widen a value. A suite is checked
whole before any model runs.

## Commands

`init PATH`, `run PATH`, and `show PATH` all take the folder to work in.

- **init** makes the project folder with a copy of the latest suite, to
  read. It refuses an existing folder, so an edited copy is never
  overwritten. run uses the built-in suite unless `--suite` names the copy.
- **run** inside a project folder writes `report-SUITE-TIME/` there. Outside
  one, it prints the table and writes nothing, and asks no model for a
  report. A quick look leaves no files behind.
- **show PATH** lists the runs newest first, numbered from 1. `show PATH 1`
  is always the newest. Numbers shift as runs land, a name never does, so a
  document cites a run by name.
- **list** prints the installed models with their capabilities, then the
  built-in suites. It takes no path, so typed alone it runs, the way
  `version` does, rather than printing its page. This extends the house CLI
  style, where a bare command word prints its page.

## The arena

A stranger has no reason to trust this code on day one. "The arena runs
nothing dangerous" is a claim nobody can check, so a run happens in a box
that makes it checkable. The arena uses the Kiosk and Crib pattern: the Crib
is the arena, a container started with `--network none`. The Kiosk is the
small host side in `crib.py`, short enough to read in one sitting.

- **What the box sees.** The installed package, read-only, so it runs exactly
  the host's code. The project folder, read-write, at its own path. A folder
  suite, read-only. The host's local time, read-only. Nothing else.
- **How it reaches Ollama.** hello-127 carries one port, 11434, over the
  runtime's exec pipe. The box keeps no network, and both ends stay on
  loopback. A non-loopback `--host` is refused.
- **What it says.** Every boxed run prints its boundary first: the runtime,
  no network, what it writes, and that it reaches only Ollama.
- **The image.** `python:3.14-slim` with PyYAML and jsonschema, built once
  per version. Docker by default, Apple Container with `--runtime container`.
- **Inside.** The box runs `python -m ollama_model_arena.inside`, the same CLI
  marked as already boxed. Running that module by hand skips the box too.
  The honest claim is a smaller trusted part, not none: the Kiosk and
  hello-127 still run on the host.

`--street-fighter` is the only way out of the arena: full network, full disk,
on the host. It always prints a warning and counts down three seconds, so
Ctrl-C can stop it. The report records `boxed` and the runtime, so a boxed
run and a street fight are always told apart. There is no `--arena` flag: a
flag for the default does nothing when typed.

## Models

Before any chat, Ollama's `/api/show` gives each model's capabilities,
family, size, and quantization. They land in the report. A model without
`tools` is `unsupported`, with the reason, and never loads.

Thinking stays at each model's default in scored cases, the way an agent
would run it. A separate thinking probe asks every supported model to think
once and records the outcome beside the claim:

| Outcome | Seen on Ollama 0.33.3 |
| --- | --- |
| `refused` | granite4:3b: Ollama answers "does not support thinking" |
| `ignored` | qwen3:4b-instruct-2507: claims `thinking`, never thinks |
| `thought` | a reply carries a `thinking` part, kept in the report |

A claim and an outcome that disagree are flagged. The capability is a label,
and the probe is the behaviour.

## Scoring

Each repeat of a case gets five criteria, each from 0 to 1.

| Criterion | Rule |
| --- | --- |
| Selection | matched expected calls over expected calls |
| Arguments | over expected calls with args, the share of args matching |
| Schema | actual calls to offered tools whose args pass the JSON schema |
| Restraint | actual calls that match an expected call, over all actual calls |
| Result Use | the `answer.contains` strings found in the final answer |

Consistency is per case: the share of repeats whose calls equal the most
common pattern. A criterion with nothing to measure is N/A, not a full mark,
since counting it as full would flatter a model on a suite that never tests
it. The overall score is the weighted mean of the applicable criteria.

| Selection | Arguments | Schema | Restraint | Result Use | Consistency |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 25 | 15 | 15 | 10 | 5 |

Consistency weighs least, because sampling shapes it as much as the model.
Latency and the warm-up chat, which loads each model, never enter the score.

## Failure tags

A score says who won. The tags say how each model lost, and that is often
the more useful lesson. Each repeat gets zero or more kinds, each from a
plain rule over its calls and answer: `extra-call`, `skipped-step`,
`wrong-tool`, `skipped-skill`, `decoy-skill`, `schema-fail`, `call-as-text`,
`hallucinated-tool`, `silent`, `turn-limit`, and `error`.

Each tag carries its count over the repeats: three of three is a habit, one
a slip. One tag may explain another. A model that skips a skill also skips
the step the skill named, and both tags show. Tags never feed the score.

## Model reports

Each scored model writes its own Markdown report, as the last chat of a run
inside a project folder. Code writes the top: the model's name, "written
by", its facts from Ollama, the probe, and its failure tags. Below the line
is the model's prose, asked for in at most 100 lines.

Every number in a report comes from code. Nothing is read back from the
prose, which is never scored, since a model often misstates its own figures.
Whether it can explain its own mistakes is part of the show. A reply past
100 lines is cut with a note naming its real length, and `--report-tokens`
caps the reply well above that, so the overrun stays measurable.

## Fairness

- **Sampling is explicit.** Temperature, seed, context size, turn limit, and
  the report cap are flags with recorded defaults.
- **Context size is pinned.** An 18-tool list runs to a few thousand tokens,
  and a small server default would truncate it for some models only.
- **Repeats interleave.** Each repeat runs the whole suite, so a case's
  repeats are never back to back.

## Dependencies

- **PyYAML** reads suites and SKILL.md frontmatter.
- **jsonschema** decides Schema. A hand-rolled subset would disagree with
  real MCP schemas on whatever keywords it skips.
- **hello-127** carries Ollama into the arena.

The HTTP client is the standard library. The `ollama` package would pull
httpx and pydantic for three endpoints. The tests drive the runner with
canned replies and fake the runtime's commands, so CI needs no Ollama, no
model, and no container.

## Use of AI

Both the use of AI and its disclosure are deliberate. Code and documentation in
this project are written in collaboration with Artificial Intelligence (AI). The
division of labour: the AI explores, challenges assumptions and edge cases, and
drafts; the human initiates, drafts the designs, explores alongside the AI,
reviews every change, and decides what gets committed.

---

**East Van AI** · AI for the rest of us! · Vancouver, BC, Canada

[github.com/east-van-ai](https://github.com/east-van-ai) · <east-van-ai@proton.me>

Copyright (c) 2026 Go Nakamaru
