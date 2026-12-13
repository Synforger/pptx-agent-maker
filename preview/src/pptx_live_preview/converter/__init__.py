"""How a deck becomes a PDF: one soffice for each conversion (`Spawned`), or one kept running (`Resident`)."""

from pptx_live_preview.converter._converter import Converter
from pptx_live_preview.converter._resident import Resident
from pptx_live_preview.converter._spawned import Spawned
from pptx_live_preview.converter.choice import chosen
from pptx_live_preview.converter.deck_pdf import to_pdf

__all__ = ["Converter", "Resident", "Spawned", "chosen", "to_pdf"]
