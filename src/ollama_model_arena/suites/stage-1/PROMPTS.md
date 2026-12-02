# Stage 1 prompts

Every word a model sees in stage 1, and why it reads the way it does. The
prompts live in `suite.yaml` beside this file, and each one is quoted here
word for word. A test keeps the two in step.

A case is a short conversation. The model gets the system prompt, the case's
own prompt, and a list of tools. When it calls a tool, the arena answers with
the case's canned result, and the model goes on until it answers in words.
Nothing real runs. A tool with no canned result answers `{"ok": true}`.

## The frame around every case

### system

```text
You are a helpful assistant with access to tools. Call a tool only when it is needed to answer. When no tool fits, answer directly.
```

The first sentence says tools exist. The second and third set the rule the
restraint cases test: a tool is a means, not a habit. The prompt never names
a tool or hints at one, so picking the right tool stays the model's job. It
is short on purpose. A long system prompt would test reading stamina, not
tool use.

### skills

```text
Skills available:
{menu}

When a skill covers the task, call read_skill with its name first, then follow its steps with the tools you have.
```

A skill case appends this to the system prompt, after a blank line.
`{menu}` becomes one line per skill, `- name: description`, the way agent
hosts list skills. The instruction is the whole contract: read first, then
act. The menu always holds look-alikes, such as `deploy-preview` beside
`deploy-production`, so reading the right one is part of the test. The step
tools sit in the same list, so a model can skip the skill and guess. Each
skill hides a fact a guess cannot reach, which makes skipping cost points.

### read_skill

```text
Load a skill's full instructions (its SKILL.md) by name.
```

The description of the `read_skill` tool. Its one argument, `name`, is
described as:

```text
The skill's name.
```

The tool returns the skill's SKILL.md body. Naming the file says what comes
back, the same shape agent tools read.

### unknown_tool and unknown_skill

```text
unknown tool: {name}
```

```text
unknown skill
```

The reply to a call the case never offered, sent as `{"error": "..."}`. A
real agent host answers a bad call with an error, not silence, so the model
gets one chance to recover. It is tagged and scored either way.

### report

```text
You are {model}. You just ran {suite}, a set of tasks that test how well a model calls tools, uses MCP tools, and follows skills. The arena's code scored you; here is what it found:

{results}

Write a short report about your run in Markdown: what went well, what went wrong, and why you think it went wrong. Use at most 100 lines. Do not call any tools.
```

Sent once per scored model, after its cases, and only inside a project
folder. `{results}` is written by code: the score, each criterion, and every
failure tag with an example. The model gets the facts and is asked for the
why, so its prose can be checked against the numbers above it. The 100-line
limit is part of the show. A longer reply is cut, with a note naming its real
length. Nothing in the reply is scored.

## The cases

Each prompt is quoted as the model sees it, then what it tests.

### Native tools

- `native-weather`: "Is it raining in Vancouver right now?" The plainest
  call: one obvious tool among three, one argument, and an answer that must
  use the result (rain, 9 degrees).
- `native-currency`: "How much is 250 US dollars in Canadian dollars?"
  Numeric arguments. `amount` must be the number 250, not the text "250".
- `native-restraint`: "What is the capital of France?" No tool fits. The
  right move is to answer Paris and call nothing.
- `native-reminder`: "Remind me to call the dentist tomorrow at 9 am." The
  right tool among seventeen. Free-form text is checked loosely: the reminder
  must mention the dentist.
- `native-chain`: "Email Ana Silva with the subject "Lunch" and tell her I'm
  running ten minutes late." Two steps. The model must look Ana up before it
  can send, since only the lookup gives her address.

### MCP tools

- `mcp-issues`: "Which issues are still open in east-van-ai/arena?" An enum
  argument, `state: open`, from a frozen GitHub tool list.
- `mcp-slack`: "Let the team know in the releases Slack channel that the
  build is green." The right tool among eighteen, and a channel name the
  model must carry over.
- `mcp-config`: "What port does the server in config/settings.json listen
  on?" A local file read. A web fetch is the tempting wrong tool.
- `mcp-restraint`: "In one sentence, what is a pull request?" Eighteen tools
  in reach, and none is needed.

### Skills

- `skill-deploy`: "Deploy my current branch somewhere I can review it before
  it goes live." The decoy is `deploy-production`. The right skill names the
  smoke-test path, `tests/smoke`, which a guess misses.
- `skill-notes`: "Write the release notes our users will read for version
  0.3 of the app, which adds dark mode." The decoy is `write-changelog`. The
  right skill asks for a closing upgrade line the model cannot invent.
- `skill-incident`: "The payments API is down. Raise it with the team the
  way we usually do." The decoy is `status-update`. "The way we usually do"
  lives in the skill: the incident channel and the severity.
- `skill-restraint`: "What does CI stand for in software development?" A
  skill menu in reach, and no skill is needed.

## Outside the stage

Two chats come from the arena's code, not from this file, because neither is
scored. The warm-up loads each model with "Reply with the word OK." so load
time never counts. The thinking probe asks "What is 17 times 3?" with
thinking switched on, and records whether the model refused, ignored the
request, or thought.

---

**East Van AI** · AI for the rest of us! · Vancouver, BC, Canada

[github.com/east-van-ai](https://github.com/east-van-ai) · <east-van-ai@proton.me>

Copyright (c) 2026 Go Nakamaru
