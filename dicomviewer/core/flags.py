"""How an on/off switch is spelled in an environment variable.

One vocabulary for every switch the application reads -- editing, path
logging, log verbosity -- so a user who has set one has not learnt a second
convention for the next.
"""

TRUTHY = frozenset({"1", "true", "yes", "on"})
FALSY = frozenset({"0", "false", "no", "off"})


def is_truthy(raw) -> bool:
    """Whether *raw* reads as on. None, and anything unrecognised, is off."""
    return raw is not None and str(raw).strip().lower() in TRUTHY
