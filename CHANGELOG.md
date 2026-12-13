# Changelog

## [Unreleased]

## [0.2.1] - 2026-12-13

### Added

- The ranked table gains `Total` after `Avg ms`: each model's chat requests summed,
  as `1m 56s`. Older reports show it too.
- The settings line in `run` and `show PATH RUN` names `max_turns` and
  `report_tokens`.
- A line under it says when and where the run ran: the start time, how long it took
  (`took 2m 21s`), `boxed (docker)` or `street-fighter, not boxed`, and the Ollama
  and arena versions. The `show` listing marks an unboxed run `(street-fighter)`.
- Above its line, each model's Markdown report gives its rank, the run's two settings
  lines, and its row of the ranked table.

### Changed

- The settings line holds only what shapes the scores. The start time moved to the
  line under it.

## [0.2.0] - 2026-12-12

### Added

- `suites` lists the built-in suites, their cases by kind, and what each one tests.
- Suites, toolsets, skillsets, and cases carry a one-line `description`, kept in
  `report.json`.
- `show PATH RUN` prints the sets a run used, each model's facts above the case grid,
  each grid row's sets and prompt, and a legend of the failure kinds the run hit.
  Each model's Markdown report ends with the same legend.
- A boxed `run` proves the box reaches no outside address before any model runs.
- Ctrl-C stops `run` with exit 130. A started run keeps its folder, marked
  `interrupted` in `show`: finished models ranked, the one cut off unscored.

### Changed

- `list` became `models`: a table of the pulled models, those without tools last.
- hello-127 is no longer installed with the arena. A boxed `run` needs 0.2.2 or later
  on PATH, and bare `run` shows what it found.
- The runtime is Apple Container when running, Docker otherwise. `--runtime` is gone.
- `run` refuses a PATH with no project folder, rather than print an unsaved table.
- `show PATH RUN` lists failures case first, in the grid's order.
- Command pages open with one paragraph, then labelled sections to look up.

### Fixed

- A boxed `run` no longer leaves its container behind when Ctrl-C lands as it starts.

## [0.1.0] - 2026-12-02

### Added

- `ollama-model-arena run PATH --models ...` ranks local Ollama models on tool
  calling, MCP tools, and skills, and prints a ranked table.
- `init PATH` makes a project folder, where each run writes a report folder.
  `show PATH [RUN]` reads runs back. `list` prints installed models and suites.
- Runs happen in a no-network container that reaches only Ollama, through
  hello-127. `--street-fighter` runs on the host, after a warning and a countdown.
- `stage-1`, a 13-case suite. Every prompt lives in its `suite.yaml`, explained in
  its `PROMPTS.md`.
- Six weighted criteria score each model. Failure tags show how it failed, unscored.
- Model facts from Ollama, and a thinking probe that checks each model's claim.
- Each model writes its own Markdown report, under a header of facts from code.
- Every sampling setting is a flag, recorded in the report.
- An agent skill, and CI on Python 3.14 and 3.15.
