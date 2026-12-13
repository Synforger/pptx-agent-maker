"""Drawing only the pages of a deck that changed: a key for each page, the plan of which keep their picture, and the deck LibreOffice draws."""

from pptx_live_preview.pages.page_keys import page_keys
from pptx_live_preview.pages.reuse_plan import ReusePlan, plan_reuse
from pptx_live_preview.pages.stub_deck import stub_deck

__all__ = ["ReusePlan", "page_keys", "plan_reuse", "stub_deck"]
