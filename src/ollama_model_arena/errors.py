"""The two failure categories a command raises and the CLI reports."""


class ReadinessError(Exception):
    """Something the run needs is missing, found before the first chat."""


class RuntimeFailure(Exception):
    """The run broke partway, after models were already being called."""
