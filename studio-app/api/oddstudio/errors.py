"""Errors the API turns into readable messages."""


class StudioError(Exception):
    """A request that cannot be carried out; the message is shown to the owner."""
    status = 409


class NotConfigured(StudioError):
    """An integration is awaiting credentials."""
    status = 424


class BudgetExceeded(StudioError):
    status = 402
