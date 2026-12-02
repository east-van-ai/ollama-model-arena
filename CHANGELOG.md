# Changelog

## [Unreleased]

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
