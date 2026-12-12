"""
        Ollama Model Arena -- Models

https://github.com/east-van-ai/ollama-model-arena

Lists the models pulled into Ollama. A model without 'tools' in its
CAPABILITIES is listed last, as not available: 'run' skips it.

columns:
    NAME:          the name to give 'run --models'
    PARAMS:        the number of parameters
    QUANT:         the quantization
    CONTEXT:       the most tokens the model can take at once
    CAPABILITIES:  what Ollama says the model can do

    '-' means Ollama gave no value.
"""

from . import client, columns
from .errors import ReadinessError

HELP = "list the models pulled into Ollama, with their capabilities"
USAGE = "ollama-model-arena models [--host URL]"
SLOTS = ()

HEADER = ("NAME", *columns.FACTS)


def rows(host):
    """Return each pulled model's column values and whether it has tools, by name."""
    try:
        names = client.installed_models(host)
        infos = [(name, client.model_info(host, name)) for name in sorted(names)]
    except client.OllamaError as failure:
        raise ReadinessError(str(failure)) from None
    return [
        ((name, *columns.facts(info)), "tools" in info["capabilities"])
        for name, info in infos
    ]


def listing(host):
    """Return the whole listing: the models run can use, then those it skips."""
    found = rows(host)
    if not found:
        return "no models pulled"
    usable = [values for values, tools in found if tools]
    skipped = [values for values, tools in found if not tools]
    header, *body = columns.aligned(HEADER, usable + skipped, columns.FACTS_RIGHT)
    lines = ["pulled models:", header, *body[: len(usable)]]
    if skipped:
        lines += ["", "not available for ollama-model-arena:", *body[len(usable) :]]
    return "\n".join(lines)


def run(parsed):
    """Print the listing."""
    print(listing(parsed.host))
