---
name: ollama-model-arena
description: Rank local Ollama models on agentic use (tool calling, MCP tools, and following skills) with `ollama-model-arena`. Use it when the user asks which local or small model should drive an agent, wants Ollama models compared on tool calling, asks whether a model supports tools or thinking, asks to run the arena, or wants a past arena run read back or explained. Not for chat quality or general benchmarks; it never measures prose.
---

# ollama-model-arena: which local model drives an agent best

`ollama-model-arena` runs one suite of tool-calling cases against each named
Ollama model, scores what each did with fixed rules, and tags how each one
failed. No model grades another. A run happens in the arena, a container
with no network, so it is safe to start on the user's machine.

## When to reach for it

- "Which of my local models should drive my agent?"
- "Compare granite4 and llama3.2 on tool calling."
- "Does this model support tools? Does it really think?"
- "Show me the last arena run" or "why did llama3.2 lose?"

Skip it for chat quality, writing style, or speed alone. Latency is shown
but never scored.

## Before a run

A run is slow and heavy. On a laptop, each model takes a few minutes per
repeat of the suite, and the container and the model share the machine's
memory.

1. `ollama-model-arena models` shows the pulled models with their
   capabilities and context length. Models without `tools` come last, under
   "not available for ollama-model-arena": run would skip them.
2. `ollama ps` should list nothing. A loaded model takes memory the run
   needs, and skews the timings.
3. Check for an existing run first: `ollama-model-arena show .` lists them.
   If one already answers the question, read it instead of running again.
4. Tell the user which models, how many repeats, and that it takes minutes.
5. Run it in the background, then read the result when it finishes.

## Usage

```bash
ollama-model-arena init PATH
ollama-model-arena run PATH --models MODEL [MODEL ...] [--suite NAME] [options]
ollama-model-arena show PATH [RUN]
ollama-model-arena models [--host URL]
ollama-model-arena suites
```

PATH comes right after the command, then flags in any order. `.` is the
current directory. No flag abbreviates.

| Command line | Result | Exit |
| --- | --- | --- |
| `ollama-model-arena init .` | makes `./ollama-model-arena/` with a suite copy | 0 |
| `ollama-model-arena run . --models granite4:3b` | boxed: table, run folder | 0 |
| `ollama-model-arena show .` | the runs, newest first, numbered from 1 | 0 |
| `ollama-model-arena show . 1` | the newest run in full | 0 |
| `ollama-model-arena models` | its page, then the pulled models as a table | 0 |
| `ollama-model-arena suites` | its page, then the built-in suites as a table | 0 |
| a command word alone, such as `run` | that command's page | 0 |
| an unknown suite, model, run, or a missing project folder | error | 1 |
| neither Apple Container nor Docker running | error naming `--street-fighter` | 1 |
| an unknown flag or a bad value | argparse's error | 2 |
| Ctrl-C during a run | `interrupted`, naming the run folder kept, if any | 130 |

Run flags, each with its default:

| Flag | Decides | Default |
| --- | --- | --- |
| `--models` | the models to compare, as Ollama names them | required |
| `--suite` | a built-in suite, or a suite folder when it holds a `/` | latest |
| `--repeats` | times the whole suite runs per model | 3 |
| `--temperature` | sampling temperature, 0 to 2 | 0.6 |
| `--seed` | sampling seed | none |
| `--num-ctx` | context window in tokens | 8192 |
| `--max-turns` | model turns allowed per case | 6 |
| `--report-tokens` | the most tokens a model may write in its report | 4096 |
| `--weights` | criterion weights, as `selection=40,restraint=20` | built in |
| `--host` | the Ollama server, loopback only when boxed | `localhost:11434` |
| `--street-fighter` | run without the arena | off |

Consistency needs `--repeats 2` or more. Every setting lands in the report.
A model name without a tag means `:latest`, as in Ollama. `models` takes only
`--host`. `suites` takes nothing.

`--street-fighter` runs without the arena, with full network and disk, after
a three-second countdown. Never pass it unless the user asks for it by name:
it gives up the box that makes a run safe to start.

## Reading a run

A run folder, `ollama-model-arena/report-SUITE-TIME/`, holds:

- `report.json`: every number, call, answer, and failure tag. Take numbers
  from here and nowhere else.
- One `.md` per scored model. The part above the `---` line comes from code:
  the rank, the run's settings, the model's row of the ranked table, and its
  failures. The part below is the model's own prose about its run, never
  scored, and often wrong about its own numbers. Quote it as the model's
  view, never as fact.

A run stopped by Ctrl-C is kept and marked `interrupted` in `show`'s
listing and on the line under the settings. Its finished models are ranked
as usual. The model cut off reads `interrupted`, unscored, and models never
started are missing. Say it was interrupted whenever you cite it.

A run made with `--street-fighter` is marked `(street-fighter)` in the
listing and `street-fighter, not boxed` under the settings line. Say it ran
outside the box whenever you cite it.

`show PATH RUN` prints, in order:

1. the settings, a line on when and where the run ran (start, duration,
   box, Ollama and arena versions), and the ranked table;
2. the toolsets and skillsets, a line on each;
3. the scored models, numbered as the grid's columns, with their
   parameters, quantization, context length, and capabilities;
4. a grid of case scores, each row ending in what the case asks;
5. the failures per model, in the grid's case order: the kind, how many
   repeats showed it (3/3 is a habit, 1/3 a slip), and one real call or
   answer;
6. a legend of the failure kinds the run hit.

What each failure kind means, in the legend's words:

| Kind | What it means |
| --- | --- |
| `extra-call` | called a tool nobody needed |
| `skipped-step` | left out a step, then made a later one |
| `wrong-tool` | called another tool where the expected one was due |
| `skipped-skill` | acted without reading the skill first |
| `decoy-skill` | read a look-alike skill instead of the right one |
| `schema-fail` | sent arguments the tool's schema refuses |
| `call-as-text` | wrote the call out as text instead of making it |
| `hallucinated-tool` | called a tool that was never offered |
| `silent` | made no call and gave an empty answer |
| `turn-limit` | kept calling tools until the turn limit stopped it |
| `error` | the request to Ollama failed |

When explaining a result, lead with the failure kinds, not the score.
"llama3.2 grabs a tool on every restraint case" says more than "68.6".

Each model's entry also records its claimed capabilities and the thinking
probe: `refused`, `ignored`, or `thought`. A model that claims thinking and
ignores the request is flagged.

## Why it works this way

The reasons behind the arena, the scoring, and the failure tags are in
[DESIGN](https://github.com/east-van-ai/ollama-model-arena/blob/main/docs/DESIGN.md).
Read it before arguing with a refusal.

## If it is not installed

Check with `ollama-model-arena --version`. If it is missing, install it with
uv, which fetches its own Python:

```bash
uv tool install "git+https://github.com/east-van-ai/ollama-model-arena.git"
uv tool install hello-127
```

It needs Ollama running on this machine, and Apple Container or Docker
running for the arena. It uses Apple Container when both run. Bare
`ollama-model-arena run` ends with what it needs on PATH and what it found.
If uv is not on PATH, install nothing: say so, and leave the choice to the
user.
