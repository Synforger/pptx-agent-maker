"""Checks that read the manifest, not the built deck. Each has a NAME and a run(manifest, theme, config).

焼いた deck からは分からない事が在る ― どの頁が宣言で組まれたか、どの文字の枠が題か、その頁が
出所を書いたか。宣言を読めば全部書いてある。頁の番号は manifest の並びの番号で、焼いた deck の頁の
番号と同じ (= 1 つの宣言が 1 頁)。
"""

from . import (agenda_match, compared_order, long_card, long_title, loose_picture, many_notes, numbering_way,
               other_scales, reading_order, section_agenda, shade_order, unnamed_axis, unnamed_pictures,
               unsourced, untitled_chart, untoned_cards)

ALL = (long_title, unsourced, unnamed_axis, section_agenda, untoned_cards)
ALL += (long_card, loose_picture, agenda_match, many_notes, other_scales, untitled_chart, reading_order,
        numbering_way, unnamed_pictures, shade_order, compared_order)

__all__ = ["ALL", "agenda_match", "compared_order", "long_card", "long_title", "loose_picture", "many_notes",
           "numbering_way", "other_scales", "reading_order", "section_agenda", "shade_order", "unnamed_axis",
           "unnamed_pictures", "unsourced", "untitled_chart", "untoned_cards"]
