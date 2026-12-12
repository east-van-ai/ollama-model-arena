"""The command line's vocabulary: the parser, flag types, and the version line."""

import argparse
import sys
from importlib import metadata

from . import cli_init, cli_models, cli_run, cli_show, cli_suites, suite
from .scoring import CRITERIA

PROG = "ollama-model-arena"
DIST = "ollama-model-arena"
MONOCHROME = {"color": False} if sys.version_info >= (3, 14) else {}

PATHS = """\
paths:
  PATH      the directory to work in. Use '.' for the current directory.
  RUN       a run's number from 'show PATH' (1 is newest), or its name.
  They come right after COMMAND, then options in any order."""


def leading_paths(tokens):
    """Return the tokens ahead of the first flag."""
    paths = []
    for token in tokens:
        if token.startswith("-"):
            break
        paths.append(token)
    return paths


def installed_version():
    """Return the version of the installed ollama-model-arena distribution."""
    try:
        return metadata.version(DIST)
    except metadata.PackageNotFoundError:
        return "unknown (not installed)"


def version_line():
    """Return the program name and the installed version on one line."""
    return f"{PROG} {installed_version()}"


def positive_int(text):
    """Parse a whole number of at least 1."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1: {text!r}")
    return value


def temperature(text):
    """Parse a sampling temperature between 0 and 2."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not 0 <= value <= 2:
        raise argparse.ArgumentTypeError(f"must be between 0 and 2: {text!r}")
    return value


def seed(text):
    """Parse a sampling seed, any whole number."""
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {text!r}") from None


def weights(text):
    """Parse `name=value` pairs, comma-separated, into criterion weights."""
    parsed = {}
    for pair in text.split(","):
        name, sep, value = pair.partition("=")
        name = name.strip()
        if not sep or name not in CRITERIA:
            raise argparse.ArgumentTypeError(
                f"expected NAME=VALUE with NAME one of {', '.join(CRITERIA)}: {pair!r}"
            )
        try:
            parsed[name] = float(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"not a number: {pair!r}") from None
        if parsed[name] < 0:
            raise argparse.ArgumentTypeError(f"a weight cannot be negative: {pair!r}")
    return parsed


def add_init(subparsers):
    """Add the `init` subparser and return it."""
    init = subparsers.add_parser(
        "init", help=cli_init.HELP, usage=cli_init.USAGE, allow_abbrev=False
    )
    paths = init.add_argument_group("paths")
    paths.add_argument(
        "path", nargs="?", metavar="PATH", help="the directory to make it in"
    )
    return init


def add_run(subparsers):
    """Add the `run` subparser and return it."""
    run = subparsers.add_parser(
        "run", help=cli_run.HELP, usage=cli_run.USAGE, allow_abbrev=False
    )
    run.add_argument(
        "--models",
        nargs="+",
        required=True,
        metavar="MODEL",
        help="the Ollama models to compare",
    )
    run.add_argument(
        "--suite",
        default=suite.LATEST_SUITE,
        metavar="NAME",
        help="a built-in suite, or a suite folder when it holds a slash "
        f"(default: {suite.LATEST_SUITE}; see 'suites')",
    )
    run.add_argument(
        "--repeats",
        type=positive_int,
        default=3,
        metavar="N",
        help="times the whole suite runs per model (default: 3)",
    )
    run.add_argument(
        "--temperature",
        type=temperature,
        default=0.6,
        metavar="T",
        help="sampling temperature (default: 0.6)",
    )
    run.add_argument(
        "--seed", type=seed, metavar="N", help="sampling seed (default: none)"
    )
    run.add_argument(
        "--num-ctx",
        type=positive_int,
        default=8192,
        metavar="N",
        help="context window in tokens (default: 8192)",
    )
    run.add_argument(
        "--max-turns",
        type=positive_int,
        default=6,
        metavar="N",
        help="model turns allowed per case (default: 6)",
    )
    run.add_argument(
        "--report-tokens",
        type=positive_int,
        default=4096,
        metavar="N",
        help="the most tokens a model may write in its own report (default: 4096)",
    )
    run.add_argument(
        "--weights",
        type=weights,
        default={},
        metavar="LIST",
        help="criterion weights to override, as NAME=VALUE,...",
    )
    run.add_argument(
        "--street-fighter",
        action="store_true",
        help="run outside the arena: full network, full disk "
        "(default: inside the arena)",
    )
    run.add_argument(
        "--host",
        default=cli_run.DEFAULT_HOST,
        metavar="URL",
        help=f"the Ollama server (default: {cli_run.DEFAULT_HOST})",
    )
    paths = run.add_argument_group("paths")
    paths.add_argument(
        "path", nargs="?", metavar="PATH", help="the directory to work in"
    )
    return run


def add_show(subparsers):
    """Add the `show` subparser and return it."""
    show = subparsers.add_parser(
        "show", help=cli_show.HELP, usage=cli_show.USAGE, allow_abbrev=False
    )
    paths = show.add_argument_group("paths")
    paths.add_argument(
        "path", nargs="?", metavar="PATH", help="the directory holding the project"
    )
    paths.add_argument(
        "run",
        nargs="?",
        metavar="RUN",
        help="a run's number in the listing (1 is newest) or its name",
    )
    return show


def add_models(subparsers):
    """Add the `models` subparser and return it."""
    models = subparsers.add_parser(
        "models", help=cli_models.HELP, usage=cli_models.USAGE, allow_abbrev=False
    )
    models.add_argument(
        "--host",
        default=cli_run.DEFAULT_HOST,
        metavar="URL",
        help=f"the Ollama server (default: {cli_run.DEFAULT_HOST})",
    )
    return models


def add_suites(subparsers):
    """Add the `suites` subparser and return it."""
    return subparsers.add_parser(
        "suites", help=cli_suites.HELP, usage=cli_suites.USAGE, allow_abbrev=False
    )


def build_parser():
    """Return the top-level parser with every command."""
    parser = argparse.ArgumentParser(
        prog=PROG,
        usage=(
            f"{cli_init.USAGE}\n       {cli_run.USAGE}\n"
            f"       {cli_show.USAGE}\n       {cli_models.USAGE}\n       {cli_suites.USAGE}\n"
            f"       {PROG} version"
        ),
        epilog=PATHS,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
        **MONOCHROME,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=version_line(),
        help="print the installed version and exit",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    add_init(subparsers)
    add_run(subparsers)
    add_show(subparsers)
    add_models(subparsers)
    add_suites(subparsers)
    subparsers.add_parser(
        "version", help="print the installed version and exit", allow_abbrev=False
    )
    return parser


def command_help(add_command):
    """Return one command's own `--help` text, as argparse prints it."""
    subparsers = argparse.ArgumentParser(prog=PROG, **MONOCHROME).add_subparsers()
    return add_command(subparsers).format_help()
