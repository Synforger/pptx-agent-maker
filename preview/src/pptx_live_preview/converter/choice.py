"""Which converter the preview uses: the resident soffice, or the one-soffice-per-conversion that is always there."""

from __future__ import annotations

import sys
from collections.abc import Mapping

from pptx_live_preview.converter._converter import Converter
from pptx_live_preview.converter._resident import Resident
from pptx_live_preview.converter._spawned import Spawned

#: Set to `spawned` to have every conversion start a soffice of its own, as the preview did before it had a
#: resident one; unset (or `auto`), the preview keeps one soffice running where it can.
CONVERTER_VARIABLE = "PPTX_LIVE_PREVIEW_CONVERTER"
SPAWNED = "spawned"
AUTO = "auto"


def chosen(environ: Mapping[str, str]) -> Converter:
    """The converter `environ` asks for: `Spawned` when it says so, else a `Resident` that falls back to `Spawned`."""
    wanted = environ.get(CONVERTER_VARIABLE, AUTO).strip().lower() or AUTO
    if wanted == SPAWNED:
        return Spawned()
    if wanted != AUTO:
        print(f"{CONVERTER_VARIABLE}={wanted!r} is not `{SPAWNED}` or `{AUTO}`; using `{AUTO}`", file=sys.stderr)
    return Resident(Spawned())
