"""The error `theme_from` and `Theme.with_use` raise for a look that cannot be read. Read by the theme and the settings reader."""

from __future__ import annotations


class ThemeError(ValueError):
    """The project asked for a look that cannot be read."""
