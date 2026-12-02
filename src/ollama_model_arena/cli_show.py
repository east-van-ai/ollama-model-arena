"""
        Ollama Model Arena -- Show

https://github.com/east-van-ai/ollama-model-arena

Reads the run folders in PATH's project folder, without calling any model.

With PATH alone, it lists the runs newest first, numbered from 1: number,
run name, start time, suite, models, and the top model. 1 is always the
newest, so the numbers shift as runs land; a run's name never does.

With RUN, a number from that list or a run name, it prints that run again:
its settings, the ranked table, then a case grid. The grid has one row per
case and one column per scored model, numbered in ranked order with a legend
above. Each cell is the case's score from 0 to 100, weighted with the run's
own weights. A "-" means nothing in that case applied.

Last comes the failures view: per model, each kind of failure with the case,
how many repeats showed it (3/3 is a habit, 1/3 a slip), and one real call
or answer as its example. Failures never feed the score.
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
    )


def print_run(run_folder):
    """Print one run's settings, its ranked table, and its case grid."""
    data = load_report(run_folder / "report.json")
    settings = data["settings"]
    print(report.settings_line(settings))
    print()
    print(report.table(data["models"]))
    print()
    print(report.case_grid(data["models"], settings["weights"]))
    print()
    print("failures:")
    print(failures.lines(data["models"]))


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
