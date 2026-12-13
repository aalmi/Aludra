"""What the plugin manager raises towards the surfaces (the routes of the API)."""

from __future__ import annotations


class UnknownPluginError(KeyError):
    """There is no (usable) plugin with this id."""


class SearchError(RuntimeError):
    """A search could not be answered. `setup` holds the sentence if something is missing."""

    def __init__(self, message: str, setup: str | None = None) -> None:
        """Remember the reason and, if the plugin named one, what is missing."""
        super().__init__(message)
        self.setup = setup


class SearchBusyError(SearchError):
    """SEARCHES_AT_ONCE (manager.py) searches or checks run. This one was not started."""


class EntryRefusedError(SearchError):
    """The data part refused an entry it checked. `setup` holds the key of its sentence."""
