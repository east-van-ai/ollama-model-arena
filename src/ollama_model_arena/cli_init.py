"""
        Ollama Model Arena -- Init

https://github.com/east-van-ai/ollama-model-arena

Makes ollama-model-arena/ inside PATH: the project folder where 'run'
writes one folder per run, and where 'show' finds them. It refuses a folder
that already exists, so an edited copy is never overwritten.

the copy:
    The latest built-in suite, to read: its cases, toolsets, skillsets, and
    PROMPTS.md, which explains every prompt. 'run' uses the built-in suite
    unless --suite names the copy, such as ollama-model-arena/stage-1/.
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
