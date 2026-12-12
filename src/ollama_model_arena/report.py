"""The ranked table for the terminal and the JSON report for the record."""

import json

from . import columns, scoring

HEADERS = (
    "Rank",
    "Model",
    "Score",
    "Select",
    "Args",
    "Schema",
    "Restr",
    "Result",
    "Consist",
    "Avg ms",
)


def percent(value):
    """Return a 0-1 criterion as a whole percentage, or "-" when it is N/A."""
    return "-" if value is None else f"{100 * value:.0f}"


def table_rows(entries):
    """Return one row of cell text per ranked model entry."""
    rows = []
    for entry in entries:
        if entry["status"] != "ok":
            rows.append(
                ["-", entry["model"], entry["status"], *["-"] * (len(HEADERS) - 3)]
            )
            continue
        avg_ms = entry["avg_ms"]
        rows.append(
            [
                str(entry["rank"]),
                entry["model"],
                f"{entry['score']:.1f}",
                *(percent(entry["criteria"][name]) for name in scoring.CRITERIA),
                "-" if avg_ms is None else f"{avg_ms:.0f}",
            ]
        )
    return rows


def table(entries):
    """Return the ranked table as fixed-width text, model names left-aligned."""
    rows = [list(HEADERS), *table_rows(entries)]
    widths = [max(len(row[column]) for row in rows) for column in range(len(HEADERS))]

    def line(row):
        """Join one row's cells, padding the model column right and the rest left."""
        cells = [
            cell.ljust(width) if column == 1 else cell.rjust(width)
            for column, (cell, width) in enumerate(zip(row, widths))
        ]
        return "  ".join(cells).rstrip()

    rule = "  ".join("-" * width for width in widths)
    return "\n".join([line(rows[0]), rule, *(line(row) for row in rows[1:])])


def settings_line(settings):
    """Return the run settings that shape the scores, on one line."""
    seed = "none" if settings["seed"] is None else settings["seed"]
    return (
        f"{settings['suite']}, {settings['cases']} cases x "
        f"{settings['repeats']} repeats, temperature {settings['temperature']}, "
        f"seed {seed}, num_ctx {settings['num_ctx']}, "
        f"started {settings['started_at']}"
        f"{', interrupted' if settings.get('interrupted') else ''}"
    )


def toolset_lines(settings):
    """Return the run's toolsets and skillsets with their descriptions.

    A header row names the columns: the kind (the folder under `toolsets/`,
    or `skill`), the set's name as the case grid names it, and its
    description. Skillsets follow the toolsets. "" for a report older than
    recorded toolsets.
    """
    found = settings.get("toolsets")
    if not found:
        return ""
    rows = [("Kind", "Set", "Description")]
    rows += [(*key.split("/", 1), text) for key, text in found.items()]
    rows += [
        ("skill", name, text) for name, text in settings.get("skillsets", {}).items()
    ]
    widths = [max(len(row[column]) for row in rows) for column in range(2)]
    lines = [
        f"  {kind.ljust(widths[0])}  {name.ljust(widths[1])}  {text}".rstrip()
        for kind, name, text in rows
    ]
    return "\n".join(["toolsets:", *lines])


def write_json(path, settings, entries):
    """Write the full report: run settings, then every model's scores and records."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"settings": settings, "models": entries}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def case_grid(entries, weights, described=None):
    """Return a grid of case scores: one row per case, one column per scored model.

    Columns follow the ranked order and are numbered, with a table above
    naming each and giving its facts from Ollama. A cell is the case's
    weighted score; "-" when nothing applied. With `described`, a report's
    case descriptions, each row ends with the sets the case offers and what
    it asks.
    """
    scored = [entry for entry in entries if entry["status"] == "ok"]
    if not scored:
        return "no scored models"
    header = ("", "Model", *(name.title() for name in columns.FACTS))
    right = {"", *(name.title() for name in columns.FACTS_RIGHT)}
    legend = columns.aligned(
        header,
        [
            (number, entry["model"], *columns.facts(entry))
            for number, entry in enumerate(scored, start=1)
        ],
        right,
    )
    numbers = [str(number) for number in range(1, len(scored) + 1)]
    tail = ["Offers", "What it asks"] if described else []
    rows = [["Case", *numbers, *tail]]
    for index, case in enumerate(scored[0]["cases"]):
        cells = []
        for entry in scored:
            value = scoring.overall(entry["cases"][index]["criteria"], weights)
            cells.append("-" if value is None else f"{value:.0f}")
        if described:
            note = described.get(case["id"], {})
            offers = [note.get("toolset"), note.get("skillset")]
            names = [name.split("/")[-1] for name in offers if name]
            cells += [" + ".join(names) or "-", note.get("description", "")]
        rows.append([case["id"], *cells])
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]
    scores = range(1, len(scored) + 1)
    lines = [
        "  ".join(
            cell.rjust(max(width, 3)) if column in scores else cell.ljust(width)
            for column, (cell, width) in enumerate(zip(row, widths))
        ).rstrip()
        for row in rows
    ]
    return "\n".join(["models:", *legend, "", *lines])
