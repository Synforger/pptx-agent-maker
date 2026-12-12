"""The parts a cell of `compose` may hold: one file a part, registered here one line a part.

部品を足す時は、ここに file を 1 つ書き (= `core/part.py` の `Part` を継ぐ)、下の並びに 1 行足す。並びの順は、何も
持たないマスを止める文が部品を並べる順になる。
"""

from ..core.part import register
from .board import Board
from .body import Body
from .card import Card
from .chart import Chart
from .chevron import Chevron
from .figure import Figure
from .grid import Grid
from .legend import Legend
from .numbered import Numbered
from .outline import Outline
from .overlap import Overlap
from .panel import Panel
from .points import Points
from .ring import Ring
from .rows import Rows
from .table import Table
from .text import Text
from .tree import Tree
from .voices import Voices

register(Rows())
register(Card())
register(Panel())
register(Figure())
register(Table())
register(Text())
register(Points())
register(Chart())
register(Voices())
register(Ring())
register(Tree())
register(Overlap())
register(Legend())
register(Chevron())
register(Outline())
register(Numbered())
register(Body("figures"))
register(Body("figure_grid"))
register(Body("flow"))
register(Body("roadmap"))
register(Body("timeline"))
register(Board())
register(Body("agenda"))
register(Grid())
