"""The arena's entry inside the box: the same CLI, already boxed.

The launcher runs `python -m ollama_model_arena.inside run ...` in the
container. It is not a console script. The version and runtime come from the
launcher, since the mounted package carries no installed metadata.
"""

import os
import sys

from . import args, cli, cli_run


def main():
    """Run the CLI as a boxed run, and return its exit code."""
    cli_run.INSIDE = os.environ.get("OLLAMA_MODEL_ARENA_RUNTIME", "unknown")
    version = os.environ.get("OLLAMA_MODEL_ARENA_VERSION")
    if version:
        args.installed_version = lambda: version
    return cli.main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
