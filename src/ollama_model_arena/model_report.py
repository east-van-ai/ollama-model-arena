"""Each model's own Markdown report: a header of facts from code, then its prose.

The prose is never scored, and nothing reads a figure back from it.
"""

from . import client, failures, project, report

MAX_LINES = 100


def results_text(entry):
    """Return the facts the model is told about its own run, all from code."""
    criteria = ", ".join(
        f"{name} {'-' if value is None else round(100 * value)}"
        for name, value in entry["criteria"].items()
    )
    lines = [f"Score: {entry['score']:.1f} of 100.", f"Criteria (0-100): {criteria}."]
    rows = entry.get("failures", [])
    if rows:
        lines.append("Failures (kind, case, repeats that showed it, an example):")
        lines += [
            f"- {row['kind']}, {row['case']}, {row['count']}/{row['repeats']}: "
            f"{row['example']}"
            for row in rows
        ]
    else:
        lines.append("No failures were tagged.")
    return "\n".join(lines)


def ask(chat, prompts, suite_name, entry):
    """Ask the model for its report and return its reply text, or why there is none."""
    prompt = prompts["report"].format(
        model=entry["model"], suite=suite_name, results=results_text(entry)
    )
    try:
        message, _ = chat([{"role": "user", "content": prompt}], [])
    except client.OllamaError as failure:
        return None, f"the model wrote no report: {failure}"
    text = (message.get("content") or "").strip()
    if not text:
        return None, "the model wrote nothing"
    return text, None


def cut(text):
    """Return the text cut at MAX_LINES, with a note naming the real length."""
    lines = text.splitlines()
    if len(lines) <= MAX_LINES:
        return text
    kept = "\n".join(lines[:MAX_LINES])
    return f"{kept}\n\n> cut here: the model wrote {len(lines)} lines"


def header(entry, settings, scored):
    """Return the code-written top of the file: who wrote it and the facts.

    The facts open with the model's rank among the `scored` models. The Run
    block holds the lines `show` prints for the run, then this model's row
    of the ranked table. The failures block ends with what each kind this
    model hit means.
    """
    probe = entry.get("thinking_probe", {})
    meanings = failures.legend([entry])
    lines = [
        f"# {entry['model']}",
        "",
        (
            f"Written by {entry['model']}, never scored. Everything above the line "
            "comes from Ollama and the arena's code; everything below it is the "
            "model's own."
        ),
        "",
        f"- Rank {entry['rank']} of {scored} scored model{'' if scored == 1 else 's'}",
        f"- Capabilities: {', '.join(sorted(entry.get('capabilities', [])))}",
        (
            f"- Family {entry.get('family')}, {entry.get('parameter_size')}, "
            f"{entry.get('quantization')}"
        ),
        f"- Thinking probe: {probe.get('outcome', '-')}"
        + (f" ({probe['flag']})" if probe.get("flag") else ""),
        "",
        "Run:",
        "",
        "```text",
        report.settings_line(settings),
        report.context_line(settings),
        "",
        report.table([entry]),
        "```",
        "",
        "Failures:",
        "",
        "```text",
        failures.lines([entry]).split("\n", 1)[-1],
        *(["", meanings] if meanings else []),
        "```",
        "",
        "---",
        "",
        "",
    ]
    return "\n".join(lines)


def write(run_folder, entry, text, note, settings, scored):
    """Write the model's file into the run folder and return its path.

    `scored` is how many models in the run have a rank.
    """
    body = cut(text) if text else f"> {note}"
    path = run_folder / f"{project.file_name(entry['model'])}.md"
    path.write_text(header(entry, settings, scored) + body + "\n")
    return path
