"""Aligned plain-text tables for the listing commands, and the model facts they share."""

FACTS = ("PARAMS", "QUANT", "CONTEXT", "CAPABILITIES")
FACTS_RIGHT = {"PARAMS", "CONTEXT"}


def facts(info):
    """Return a model's FACTS values from its Ollama info or report entry.

    A fact the source lacks is None, so it prints as '-'.
    """
    return (
        info.get("parameter_size"),
        info.get("quantization"),
        info.get("context_length"),
        ", ".join(sorted(info.get("capabilities") or [])) or None,
    )


def aligned(header, rows, right):
    """Return the header and one line per row, indented, with `right` columns right-aligned.

    A None value prints as '-'. Trailing spaces are dropped.
    """
    cells = [tuple(header)] + [
        tuple("-" if value is None else str(value) for value in row) for row in rows
    ]
    widths = [max(len(line[column]) for line in cells) for column in range(len(header))]
    lines = []
    for line in cells:
        padded = [
            value.rjust(width) if heading in right else value.ljust(width)
            for heading, value, width in zip(header, line, widths)
        ]
        lines.append("  " + "  ".join(padded).rstrip())
    return lines
