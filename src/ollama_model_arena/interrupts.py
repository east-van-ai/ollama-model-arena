"""Ctrl-C, shared by the run and the box: what must finish before an interrupt lands."""

import signal
from contextlib import contextmanager


@contextmanager
def sheltered():
    """Ignore Ctrl-C inside the block, then restore the handler that was in place.

    For work that must finish once started: writing the run folder, removing the box.
    """
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)
