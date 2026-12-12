"""
        Ollama Model Arena -- Suites

https://github.com/east-van-ai/ollama-model-arena

Lists the suites built into ollama-model-arena: how many cases of each
kind they hold, and what each one tests. 'run' uses the one marked
(default) unless --suite names another.

columns:
    NAME:         the name to give 'run --suite'
    CASES:        the number of cases
    NATIVE:       cases that offer plain function tools
    MCP:          cases that offer MCP tools
    SKILL:        cases that offer skills to pick and follow
    DESCRIPTION:  what the suite tests
"""

from . import columns, suite

HELP = "list the built-in suites with their cases by kind"
USAGE = "ollama-model-arena suites"
SLOTS = ()

HEADER = ("NAME", "CASES", *(kind.upper() for kind in suite.TYPES), "DESCRIPTION")
RIGHT = set(HEADER[1:-1])


def listing():
    """Return the built-in suites as a table, the default marked."""
    rows = []
    for name in suite.built_in():
        loaded = suite.load(name)
        kinds = [case["type"] for case in loaded["cases"]]
        rows.append(
            (
                name,
                len(kinds),
                *(kinds.count(kind) for kind in suite.TYPES),
                loaded["description"],
            )
        )
    header, *body = columns.aligned(HEADER, rows, RIGHT)
    marked = [
        f"{line}  (default)" if row[0] == suite.LATEST_SUITE else line
        for row, line in zip(rows, body)
    ]
    return "\n".join(["built-in suites:", header, *marked])


def run(parsed):
    """Print the listing."""
    print(listing())
