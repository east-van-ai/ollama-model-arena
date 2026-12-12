"""
# ==============================================
# East Van AI -- AI for the rest of us!
# https://github.com/east-van-ai/ollama-model-arena
# contact: east-van-ai@proton.me
# license: MIT
# ==============================================

        Ollama Model Arena (ollama-model-arena)

Ranks local Ollama models on agentic use: calling tools, driving MCP tools,
and picking and following skills. Not chat. It runs one suite against each
model, scores what each did with fixed rules, and prints a ranked table with
a JSON report beside it. Start with 'ollama-model-arena init .', then
'ollama-model-arena run . --models MODEL ...', and read a saved report
again with 'ollama-model-arena show . 1'.

Run a command with nothing after it for its own page.

piped input:
    ollama-model-arena reads none, and ignores anything piped in.

exit codes:
    0:     success, and documentation
    1:     its own error: a missing suite, model, run, or project folder,
           Ollama unreachable
    2:     an unknown command, an unknown option, or a bad value
    130:   stopped by Ctrl-C
"""

import sys
from collections import namedtuple

from . import args, cli_init, cli_models, cli_run, cli_show, cli_suites, crib, errors

# 2 is argparse's: it exits on its own and never returns through main.
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_ARGPARSE = 2
EXIT_INTERRUPTED = 130

Command = namedtuple("Command", "bare usage slots optional action")
"""A command word's answer to being typed alone, its usage line, the path slots it
needs, the ones it may take after them, and the action a full invocation runs.

`bare` returns the text for the bare word; `action` runs the command. For `version`,
running the command answers the bare word; `models` and `suites` print their
page, then run.
"""


def command_page(module, add_command):
    """Return a command's answer to its bare word: its docstring, then its --help."""
    doc = module.__doc__.strip("\n")  # not strip(): the title's indent is layout
    return f"{doc}\n\n{args.command_help(add_command).rstrip()}"


COMMANDS = {
    "init": Command(
        lambda: command_page(cli_init, args.add_init),
        cli_init.USAGE,
        cli_init.SLOTS,
        (),
        lambda paths, parsed: cli_init.run(*paths, parsed),
    ),
    "run": Command(
        lambda: f"{command_page(cli_run, args.add_run)}\n\n{crib.needs_on_path()}",
        cli_run.USAGE,
        cli_run.SLOTS,
        (),
        lambda paths, parsed: cli_run.run(*paths, parsed),
    ),
    "show": Command(
        lambda: command_page(cli_show, args.add_show),
        cli_show.USAGE,
        cli_show.SLOTS,
        cli_show.OPTIONAL,
        lambda paths, parsed: cli_show.run(*paths, *[None] * (2 - len(paths)), parsed),
    ),
    "models": Command(
        lambda: (
            f"{command_page(cli_models, args.add_models)}\n\n"
            f"{cli_models.listing(cli_run.DEFAULT_HOST)}"
        ),
        cli_models.USAGE,
        cli_models.SLOTS,
        (),
        lambda paths, parsed: cli_models.run(parsed),
    ),
    "suites": Command(
        lambda: (
            f"{command_page(cli_suites, args.add_suites)}\n\n{cli_suites.listing()}"
        ),
        cli_suites.USAGE,
        cli_suites.SLOTS,
        (),
        lambda paths, parsed: cli_suites.run(parsed),
    ),
    "version": Command(
        args.version_line,
        "ollama-model-arena version",
        (),
        (),
        lambda paths, parsed: print(args.version_line()),
    ),
}


def usage_error(usage, message):
    """Report a command line the tool could not read, with the matching usage."""
    sys.stdout.flush()
    print(f"{args.PROG}: {message}", file=sys.stderr)
    print(f"Usage: {usage}", file=sys.stderr)
    return EXIT_ERROR


def readiness_error(message):
    """Report what the run needed and did not find, with no usage line."""
    sys.stdout.flush()
    print(f"{args.PROG}: {message}", file=sys.stderr)
    return EXIT_ERROR


def runtime_error(message):
    """Report a run that stopped partway, naming what was written."""
    sys.stdout.flush()
    print(f"{args.PROG}: {message}", file=sys.stderr)
    return EXIT_ERROR


def interrupted(failure):
    """Report a run stopped by Ctrl-C, naming the run folder it kept, if any."""
    sys.stdout.flush()
    if not failure.reported:
        kept = f", kept {failure.kept}" if failure.kept else ""
        print(f"{args.PROG}: interrupted{kept}", file=sys.stderr)
    return EXIT_INTERRUPTED


def main(argv=None):
    """Parse arguments, run the matching command, return an exit code."""
    tokens = list(sys.argv[1:] if argv is None else argv)

    if not tokens:
        print(f"{__doc__.strip()}\n\n{args.build_parser().format_help().rstrip()}")
        return EXIT_OK

    # A command word and nothing else is a question, and its own page answers.
    if len(tokens) == 1 and tokens[0] in COMMANDS:
        try:
            print(COMMANDS[tokens[0]].bare())
        except errors.ReadinessError as failure:
            return readiness_error(str(failure))
        return EXIT_OK

    parser = args.build_parser()
    parsed, extras = parser.parse_known_args(tokens)

    if any(extra.startswith("-") for extra in extras):
        parser.parse_args(tokens)  # argparse names the flag better, exit 2

    paths = args.leading_paths(tokens[1:])

    command = COMMANDS[parsed.command]

    if len(paths) < len(command.slots):
        needed = " and ".join(command.slots)
        if len(command.slots) > 1:
            needed = f"both {needed}"
        return usage_error(command.usage, f"{parsed.command} needs {needed}")

    # A word past the slots is a stray, and so is one argparse left over after a flag.
    every_slot = command.slots + command.optional
    strays = paths[len(every_slot) :] or extras
    if strays:
        last = every_slot[-1] if every_slot else "it"
        return usage_error(
            command.usage,
            f"{parsed.command} takes nothing after {last}: {strays[0]!r}",
        )

    try:
        command.action(paths, parsed)
    except errors.ReadinessError as failure:
        return readiness_error(str(failure))
    except errors.RuntimeFailure as failure:
        return runtime_error(str(failure))
    except errors.Interrupted as failure:
        return interrupted(failure)
    except KeyboardInterrupt:
        print(file=sys.stderr)  # Ctrl-C leaves the cursor after ^C
        return interrupted(errors.Interrupted())

    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
