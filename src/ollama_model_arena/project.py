"""The project folder: where init puts a suite copy and run puts its run folders."""

import re
import shutil
from importlib import resources
from pathlib import Path

from . import suite
from .errors import ReadinessError

PROJECT_DIR = "ollama-model-arena"
RUN_PREFIX = "report-"


def check_path(path):
    """Refuse a PATH that is not an existing directory."""
    if not Path(path).is_dir():
        raise ReadinessError(f"not a directory: {path}")


def check_project(path):
    """Refuse a PATH with no project folder, naming the command that makes one."""
    if not folder(path).is_dir():
        raise ReadinessError(
            f"no project folder in {path}: make one with `ollama-model-arena init {path}`"
        )


def folder(path):
    """Return the project folder under PATH, whether or not it exists."""
    return Path(path) / PROJECT_DIR


def create(path):
    """Make the project folder under PATH with a copy of the latest suite.

    Refuse when the folder exists, so a second init never overwrites an edited
    copy. Return the folder and the copied suite folder.
    """
    check_path(path)
    target = folder(path)
    if target.exists():
        raise ReadinessError(f"already a project folder: {target}")
    target.mkdir()
    copy = target / suite.LATEST_SUITE
    with resources.as_file(suite.SUITES / suite.LATEST_SUITE) as source:
        shutil.copytree(source, copy)
    return target, copy


def file_name(model):
    """Return a model name as a safe file stem: `/` and `:` become `-`."""
    return re.sub(r"[/:]", "-", model)


def run_name(suite_name, started):
    """Return a run folder's name: the suite's last path part and the start time."""
    return f"{RUN_PREFIX}{Path(suite_name.rstrip('/')).name}-{started:%Y%m%d-%H%M%S}"


def runs(path):
    """Return the run folders under PATH's project folder, newest first.

    Refuse a PATH with no project folder. Each name ends in its start time,
    YYYYMMDD-HHMMSS, so sorting on that suffix sorts by time across suites.
    """
    check_project(path)
    target = folder(path)
    found = [
        entry
        for entry in target.iterdir()
        if entry.is_dir() and entry.name.startswith(RUN_PREFIX)
    ]
    return sorted(found, key=lambda entry: entry.name[-15:], reverse=True)


def find_run(path, ref):
    """Return one run folder by its number in the listing (1 is newest) or its name."""
    found = runs(path)
    if ref.isdigit():
        number = int(ref)
        if 1 <= number <= len(found):
            return found[number - 1]
    else:
        for entry in found:
            if entry.name == ref.rstrip("/"):
                return entry
    raise ReadinessError(
        f"no run {ref} in {folder(path)}: list them with `ollama-model-arena show {path}`"
    )
