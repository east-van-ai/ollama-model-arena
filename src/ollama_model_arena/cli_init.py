"""
        Ollama Model Arena -- Init

https://github.com/east-van-ai/ollama-model-arena

Makes a project folder, ollama-model-arena/, inside PATH, with a copy of the
latest built-in suite to read: its cases, toolsets, skillsets, and the
PROMPTS.md that explains every prompt. run then writes one folder per run
beside the copy, and show lists them.

The copy is for reading. run always uses the built-in suite unless --suite
names a folder, such as ollama-model-arena/stage-1/. init refuses a folder
that already exists, so an edited copy is never overwritten.
"""

from . import project

HELP = "make a project folder with a copy of the latest suite"
USAGE = "ollama-model-arena init PATH"
SLOTS = ("PATH",)


def run(path, parsed):
    """Make the project folder and say what landed where."""
    target, copy = project.create(path)
    print(f"made {target}")
    print(f"copied the {copy.name} suite to {copy}")
