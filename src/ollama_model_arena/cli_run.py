"""
        Ollama Model Arena -- Run

https://github.com/east-van-ai/ollama-model-arena

Runs one suite against each model and prints a ranked table. Each case
offers tools, answers every call with a canned result, and scores what the
model did with fixed rules.

the arena:
    A container with no network: Apple Container when it is running,
    Docker otherwise. It writes only the project folder and reaches only
    Ollama, through hello-127, which must be on PATH. The first line of
    every run says so.

--street-fighter:
    Runs on this machine instead, with full network and disk, after a
    warning and a three-second countdown. The report records which.

support:
    A model without 'tools' in its capabilities is unsupported and never
    loads. Each supported model gets an untimed warm-up, then a thinking
    probe: asked to think once, it refused, ignored the request, or thought.

files:
    Each run writes report-SUITE-TIME/ into the project folder made by
    'init': report.json, with every call, answer, failure tag, timing, and
    setting, and one Markdown report per scored model, cut at 100 lines.
    Without a project folder, run refuses before it starts.

Ctrl-C:
    Stops the run and keeps what finished. The run folder holds each
    finished model, ranked; the model cut off reads 'interrupted', with no
    scores, and 'show' marks the run. Before the first model starts,
    nothing is written. Exits 130.

columns:
    Score:    the weighted mean of the criteria below
    Select:   the right tool or skill
    Args:     the argument values
    Schema:   arguments valid against the tool's schema
    Restr:    no call that was not expected
    Result:   the answer uses the tool's result
    Consist:  the same calls on every repeat; needs --repeats 2 or more
    Avg ms:   the mean time per chat request, never scored
    Total:    the time of all chat requests summed, never scored

    Each criterion runs 0 to 100. '-' means the suite never tested it, and
    the score leaves it out.
"""

import sys
import time
from datetime import datetime

from . import (
    client,
    crib,
    failures,
    interrupts,
    model_report,
    project,
    report,
    runner,
    scoring,
    suite,
)
from .errors import Interrupted, ReadinessError, RuntimeFailure

HELP = "run a suite against models and rank them"
USAGE = "ollama-model-arena run PATH --models MODEL [MODEL ...] [options]"
SLOTS = ("PATH",)
DEFAULT_HOST = client.DEFAULT_HOST
# Set by the inside entry to the runtime's name; None on the host.
INSIDE = None


def full_name(model):
    """Return a model name with the `:latest` tag Ollama assumes when none is given."""
    return model if ":" in model else f"{model}:latest"


def check_weights(weights):
    """Refuse weights with an unknown criterion, a negative value, or a zero total."""
    unknown = sorted(set(weights) - set(scoring.CRITERIA))
    if unknown:
        raise ReadinessError(f"unknown criteria in weights: {', '.join(unknown)}")
    if any(value < 0 for value in weights.values()):
        raise ReadinessError("weights cannot be negative")
    if not sum(weights.values()):
        raise ReadinessError("weights add up to zero")


def check_models(host, models):
    """Refuse the run when Ollama is unreachable or a model is not pulled."""
    try:
        installed = set(client.installed_models(host))
    except client.OllamaError as failure:
        raise ReadinessError(str(failure)) from None
    missing = [model for model in models if full_name(model) not in installed]
    if missing:
        raise ReadinessError(f"model not pulled: {', '.join(missing)}")


def probe(host, model, options):
    """Run the thinking probe, turning an unexpected Ollama failure into its outcome."""
    chat = client.chat_function(host, model, options, think=True)
    try:
        return runner.probe_thinking(chat)
    except client.OllamaError as failure:
        return {"outcome": "error", "thinking": "", "error": str(failure)}


def run_one(model, cases, weights, options, parsed):
    """Return one model's report entry: its facts from Ollama, its probe, its scores.

    A model whose capabilities lack `tools` is unsupported and never loads.
    """
    print(f"{model} ", end="", file=sys.stderr, flush=True)
    name = full_name(model)
    entry = {"model": model}
    try:
        info = client.model_info(parsed.host, name)
    except client.OllamaError as failure:
        print(f" error {failure}", file=sys.stderr)
        return {**entry, "status": "error", "reason": str(failure)}
    entry.update(info)
    if "tools" not in info["capabilities"]:
        print(" unsupported", file=sys.stderr)
        return {**entry, "status": "unsupported", "reason": "no tools capability"}

    chat = client.chat_function(parsed.host, name, options)
    try:
        status, results = runner.run_model(
            chat, cases, parsed.repeats, parsed.max_turns, progress_printer()
        )
    except client.OllamaError as failure:
        print(f" error {failure}", file=sys.stderr)
        return {**entry, "status": "error", "reason": str(failure)}
    entry["status"] = status
    if status != "ok":
        print(f" {status}", file=sys.stderr)
        return {**entry, "reason": "Ollama refused tools"}

    thinking = probe(parsed.host, name, options)
    claims = "thinking" in info["capabilities"]
    entry["thinking_probe"] = {
        **thinking,
        "claims": claims,
        "flag": runner.thinking_flag(claims, thinking["outcome"]),
    }
    print(f" ok, thinking {thinking['outcome']}", file=sys.stderr)
    entry.update(scoring.score_model(cases, results, weights))
    return failures.attach(cases, entry)


def ask_report(entry, loaded, options, parsed):
    """Ask a scored model for its own report, capped at --report-tokens."""
    capped = {**options, "num_predict": parsed.report_tokens}
    chat = client.chat_function(parsed.host, full_name(entry["model"]), capped)
    print(f"{entry['model']} writing its report", file=sys.stderr)
    return model_report.ask(chat, loaded["prompts"], loaded["name"], entry)


def street_warning():
    """Say what a street fight gives up, and count down so Ctrl-C can stop it."""
    print(
        "street: no arena, full network, full disk. Ctrl-C to stop.",
        end="",
        file=sys.stderr,
        flush=True,
    )
    for second in (3, 2, 1):
        print(f" {second}...", end="", file=sys.stderr, flush=True)
        time.sleep(1)
    print(file=sys.stderr)


def progress_printer():
    """Return a callback printing one mark per finished case repeat."""

    def tick(record):
        """Print a dot, or an x when the run errored or hit the turn limit."""
        mark = "x" if record["error"] or record["turn_limit"] else "."
        print(mark, end="", file=sys.stderr, flush=True)

    return tick


def run(path, parsed):
    """Run the suite against every model, print the ranked table, write the report."""
    from .args import installed_version  # args imports this module for HELP and USAGE

    project.check_path(path)
    project.check_project(path)
    try:
        loaded = suite.load(parsed.suite)
    except suite.SuiteError as failure:
        raise ReadinessError(str(failure)) from None
    name, cases = loaded["name"], loaded["cases"]
    weights = {**scoring.DEFAULT_WEIGHTS, **loaded["weights"], **parsed.weights}
    check_weights(weights)
    check_models(parsed.host, parsed.models)
    if INSIDE is None and parsed.street_fighter:
        street_warning()
    elif INSIDE is None:
        code = crib.run(path, parsed, installed_version())
        if code:
            raise RuntimeFailure(f"the run inside the arena exited with code {code}")
        return

    options = {"temperature": parsed.temperature, "num_ctx": parsed.num_ctx}
    if parsed.seed is not None:
        options["seed"] = parsed.seed
    started = datetime.now().astimezone()
    settings = {
        "suite": name,
        "cases": len(cases),
        "models": parsed.models,
        "repeats": parsed.repeats,
        "temperature": parsed.temperature,
        "seed": parsed.seed,
        "num_ctx": parsed.num_ctx,
        "max_turns": parsed.max_turns,
        "report_tokens": parsed.report_tokens,
        "boxed": INSIDE is not None,
        "runtime": INSIDE,
        "weights": weights,
        "toolsets": loaded["toolsets"],
        "skillsets": loaded["skillsets"],
        "case_descriptions": loaded["case_descriptions"],
        "host": parsed.host,
        "ollama_version": client.server_version(parsed.host),
        "arena_version": installed_version(),
        "started_at": started.isoformat(timespec="seconds"),
    }
    if parsed.temperature == 0 and parsed.repeats > 1:
        print(
            "note: temperature 0 makes repeats near identical, so Consist says little",
            file=sys.stderr,
        )

    entries, reports = [], {}
    running = None
    try:
        for model in parsed.models:
            running = model
            entries.append(run_one(model, cases, weights, options, parsed))
            running = None
            if entries[-1]["status"] == "ok":
                reports[model] = ask_report(entries[-1], loaded, options, parsed)
    except KeyboardInterrupt:
        print(file=sys.stderr)  # Ctrl-C leaves the cursor after ^C
        settings["interrupted"] = True
        if running is not None:
            entries.append(
                {"model": running, "status": "interrupted", "reason": "Ctrl-C"}
            )

    with interrupts.sheltered():
        run_folder = write_run(path, settings, entries, reports)
    if settings.get("interrupted"):
        raise Interrupted(kept=run_folder)
    print(f"\nreport: {run_folder}")


def write_run(path, settings, entries, reports):
    """Rank the entries, print the table, write the run folder, and return its path."""
    settings["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    ranked = scoring.rank(entries)
    print(report.settings_line(settings))
    print(report.context_line(settings))
    print()
    print(report.table(ranked))

    started = datetime.fromisoformat(settings["started_at"])
    run_folder = project.folder(path) / project.run_name(settings["suite"], started)
    report.write_json(run_folder / "report.json", settings, ranked)
    scored = sum(1 for entry in ranked if entry.get("rank") is not None)
    for entry in ranked:
        if entry["model"] in reports:
            model_report.write(
                run_folder, entry, *reports[entry["model"]], settings, scored
            )
    return run_folder
