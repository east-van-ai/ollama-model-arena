"""
        Ollama Model Arena -- List

https://github.com/east-van-ai/ollama-model-arena

Lists what a run can use: every installed Ollama model with its capabilities,
size, and quantization, then the built-in suites with their case counts.
Calls no model and writes nothing.

A model without `tools` among its capabilities is listed but marked
unsupported: run would skip it. `list` alone runs, like `version`, since it
takes nothing; `list --help` prints this page.
"""

from . import client, suite
from .errors import ReadinessError

HELP = "list installed models with their capabilities, and the built-in suites"
USAGE = "ollama-model-arena list [--host URL]"
SLOTS = ()


def model_lines(host):
    """Return one aligned line per installed model, from Ollama's own answers."""
    try:
        names = client.installed_models(host)
        infos = [(name, client.model_info(host, name)) for name in sorted(names)]
    except client.OllamaError as failure:
        raise ReadinessError(str(failure)) from None
    width = max((len(name) for name, _ in infos), default=0)
    lines = []
    for name, info in infos:
        mark = "" if "tools" in info["capabilities"] else "  unsupported"
        lines.append(
            f"{name.ljust(width)}  {', '.join(sorted(info['capabilities']))}  "
            f"{info['parameter_size']}  {info['quantization']}{mark}"
        )
    return lines or ["no models installed"]


def suite_lines():
    """Return one line per built-in suite with its case count, latest marked."""
    lines = []
    for name in suite.built_in():
        count = len(suite.load(name)["cases"])
        latest = "  (default)" if name == suite.LATEST_SUITE else ""
        lines.append(f"{name}  {count} cases{latest}")
    return lines


def listing(host):
    """Return the whole listing: models, a blank line, suites."""
    return "\n".join(["models:", *model_lines(host), "", "suites:", *suite_lines()])


def run(parsed):
    """Print the listing."""
    print(listing(parsed.host))
