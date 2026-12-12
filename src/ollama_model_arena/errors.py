"""The failure categories a command raises and the CLI reports, and the interrupt."""


class ReadinessError(Exception):
    """Something the run needs is missing, found before the first chat."""


class RuntimeFailure(Exception):
    """The run broke partway, after models were already being called."""


class Interrupted(Exception):
    """The user pressed Ctrl-C. `kept` names the run folder written, or None.

    `reported` is True when the boxed arena already said so, so the host stays quiet.
    """

    def __init__(self, kept=None, reported=False):
        """Hold what was kept and whether the interrupt was already reported."""
        super().__init__(kept)
        self.kept = kept
        self.reported = reported
