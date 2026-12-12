# Ollama Model Arena

![CI](https://github.com/east-van-ai/ollama-model-arena/actions/workflows/ci.yaml/badge.svg)

Which small local model should drive your agent? Ollama Model Arena ranks
local models on agentic use: calling tools, driving MCP tools, and picking
and following skills. It is not a chat benchmark. A model that writes lovely
prose and fumbles a tool call ranks low here, on purpose.

Every model you name runs the same obstacle course. Code scores what each
one did, with fixed rules, and prints a ranked table. It tests the work an
agent actually does:

- picking the right tool out of three, or out of eighteen;
- filling its arguments with the right values, valid against the schema;
- holding back when no tool fits;
- using what the tool returned in the final answer;
- choosing the right skill from a menu full of look-alikes, reading it, and
  following its steps. A skill holds facts the model cannot guess, so
  skipping it shows.

A score says who won. The arena also says how each model lost: it grabbed a
tool nobody needed, skipped a step, fell for the decoy skill, or wrote its
tool call out as text instead of making it. Each model then writes its own
short report about its run, and you can check its story against the facts.

## Safe to run

The arena uses the Kiosk and Crib pattern: the Crib is the arena, a
container with no network, checked on every run. A run inside it can write
only its own project folder and reach only Ollama, through
[hello-127](https://github.com/east-van-ai/hello-127). Every tool call gets
a canned answer, so nothing real happens either way. Street-fighter mode
runs without the arena, after a warning and a countdown.

## Install

Requires Python 3.14, [uv](https://docs.astral.sh/uv/), a running
[Ollama](https://ollama.com) with the models pulled, and, for the arena,
[Apple Container](https://github.com/apple/container) or
[Docker](https://www.docker.com/products/docker-desktop/) running, plus
[hello-127](https://github.com/east-van-ai/hello-127) on PATH.

```bash
uv tool install hello-127
git clone https://github.com/east-van-ai/ollama-model-arena
cd ollama-model-arena
uv sync
```

`uv run ollama-model-arena run` ends with what the arena needs on PATH, and
what it found.

## Run

See what you have first:

```bash
uv run ollama-model-arena models
```

It prints a table of every model with its size, context length, and what
Ollama says it can do. Models without `tools` come last, as not available:
run skips them.

Make a project folder, then run:

```bash
uv run ollama-model-arena init .
uv run ollama-model-arena run . --models granite4:3b llama3.2
```

Each model runs the latest stage three times. The table ranks them, with a
column per criterion and the average response time beside it, which never
counts. Inside the project folder, the run leaves a folder of its own:
`report.json` with every call and answer, and one Markdown report per model.
Without `init`, the run refuses at once and names the command that makes one.

Read the runs back, newest first:

```bash
uv run ollama-model-arena show .
uv run ollama-model-arena show . 1
```

`show . 1` prints the newest run again: the table, a grid of case scores
with what each case asks, and the failures, each with a real call or
answer as its example. A legend says what each kind of failure means.

Pin the sampling to compare like with like across days:

```bash
uv run ollama-model-arena run . --models granite4:3b --temperature 0.2 --seed 7
```

## Read the stage

`suites` lists the built-in stages, with what each one tests. `init` copies
the latest into `ollama-model-arena/stage-1/`: every case, the fake tools
and skills, and a `PROMPTS.md` that explains each prompt a model sees and
why it reads that way. The copy is for reading. Runs use the built-in stage
unless `--suite` names a folder.

## Give it to your agent

[skills/ollama-model-arena/SKILL.md](skills/ollama-model-arena/SKILL.md)
tells an agent when to reach for the arena and how. Copy the
`skills/ollama-model-arena` folder to wherever your harness keeps skills,
which for Claude Code means `~/.claude/skills/`. The agent then checks that
Ollama is idle, runs in the background, and reads numbers from the report,
never from a model's own prose.

## More documentation

Each command typed alone prints its own page, such as
`uv run ollama-model-arena run`.

- [Design](docs/DESIGN.md): the arena, the scoring, the failure tags, and
  the reasons
- [Prompts](src/ollama_model_arena/suites/stage-1/PROMPTS.md): every prompt in
  stage 1, and why it reads that way
- [Skill](skills/ollama-model-arena/SKILL.md): the command line, written for
  an agent
- [Changelog](CHANGELOG.md): project history and releases

## Use of AI

Code and documentation are written in collaboration with remote and local AI; design
decisions, code review, semantic and auditory review, and final judgement stay human.

---

**East Van AI** · AI for the rest of us! · Vancouver, BC, Canada

[github.com/east-van-ai](https://github.com/east-van-ai) · <east-van-ai@proton.me>

Copyright (c) 2026 Go Nakamaru
