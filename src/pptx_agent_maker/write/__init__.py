"""Turning declared pages into files."""

from .measure import aspect
from .pptx import add_page, new_deck, save
from .properties import write_properties
from .sections import write_sections

__all__ = ["new_deck", "add_page", "save", "aspect", "write_sections", "write_properties"]
