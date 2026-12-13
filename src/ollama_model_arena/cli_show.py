"""
        Ollama Model Arena -- Show

https://github.com/east-van-ai/ollama-model-arena

Reads back the runs in PATH's project folder. With PATH alone, it lists
them. With RUN, a number from that list or a run name, it prints that run
again: settings, ranked table, toolsets and skillsets, the models with
their facts, case grid, failures, and a legend of the failure kinds.

the list:
    Newest first, numbered from 1, with the start time, suite, models, and
    top model. 1 is always the newest, so numbers shift as runs land; a
    run's name never does.

models:
    Model:         each scored model, numbered as the grid's columns
    Params:        the number of parameters
    Quant:         the quantization
    Context:       the most tokens the model can take at once; the run
                   itself used num_ctx, on the settings line
    Capabilities:  what Ollama said the model can do

    '-' means the report has no value.

case grid:
    Case:          the case's name
    1, 2, ...:     each scored model's score, 0 to 100, in ranked order
    Offers:        the toolset and skillset the case offered
    What it asks:  what the case asks the model to do

    '-' means nothing in that case applied.

failures:
    Case:     the case, in the grid's order
    Kind:     how the model failed; the legend under the list says what
              each kind means
    Repeats:  how many repeats showed it: 3/3 is a habit, 1/3 a slip
    Example:  one real call or answer

    Failures never feed the score.
"""

import json

from . import failures, project, report
from .errors import ReadinessError

HELP = "list a project folder's runs, or print one again"
USAGE = "ollama-model-arena show PATH [RUN]"
SLOTS = ("PATH",)
OPTIONAL = ("RUN",)


def load_report(path):
    """Read a run's report.json, refusing one that is missing or not a report."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        raise ReadinessError(f"no report at {path}") from None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as failure:
        raise ReadinessError(f"cannot read {path}: {failure}") from None
    if not isinstance(data, dict) or not {"settings", "models"} <= data.keys():
        raise ReadinessError(f"not an arena report: {path}")
    return data


def listing_line(number, run_folder):
    """Return one run's line in the listing, or a note when its report is unreadable."""
    try:
        data = load_report(run_folder / "report.json")
    except ReadinessError:
        return f"{number:>3}  {run_folder.name}  (no readable report.json)"
    settings = data["settings"]
    top = next((m["model"] for m in data["models"] if m.get("rank") == 1), "-")
    return (
        f"{number:>3}  {run_folder.name}  {settings['started_at']}  "
        f"{settings['suite']}  {', '.join(settings['models'])}  top: {top}"
        f"{'  (interrupted)' if settings.get('interrupted') else ''}"
        f"{'  (street-fighter)' if settings.get('boxed') is False else ''}"
    )


def print_run(run_folder):
    """Print one run's settings, ranked table, sets, models, case grid, and failures."""
    data = load_report(run_folder / "report.json")
    settings = data["settings"]
    print(report.settings_line(settings))
    print(report.context_line(settings))
    print()
    print(report.table(data["models"]))
    print()
    described = report.toolset_lines(settings)
    if described:
        print(described)
        print()
    print(
        report.case_grid(
            data["models"], settings["weights"], settings.get("case_descriptions")
        )
    )
    print()
    print("failures:")
    print(failures.lines(data["models"]))
    meanings = failures.legend(data["models"])
    if meanings:
        print()
        print(meanings)


def run(path, ref, parsed):
    """List the runs under PATH, or print the one RUN names."""
    project.check_path(path)
    if ref is not None:
        print_run(project.find_run(path, ref))
        return
    found = project.runs(path)
    if not found:
        print(f"no runs yet in {project.folder(path)}")
        return
    for number, run_folder in enumerate(found, start=1):
        print(listing_line(number, run_folder))
