"""Empty pictures (spec document-tags): a crop with no writing on it. The measure is the share of ink pixels inside the
crop, a margin in from its edges (a cutter's frame or a neighbour's stroke at the edge is not writing). It lists
candidates in every catalogue build; it keeps lines out only once a decision record adopts it with its evaluation on
the owner's six "no text" crops (records file `empty_pictures.toml`)."""
import io
import tomllib

from PIL import Image

from .roots import records_home
from .split import SplitError, check_source

MARGIN = 4          # pixels left out at each edge; a named value, measured on the owner's six crops in (c)
INK_LEVEL = 128     # a grey level darker than this is ink; a named value, measured in (c)
EMPTY_INK = 0.001   # a crop with a smaller share of ink inside the margin is empty; a named value, measured in (c)
OWNER_CROPS = 6     # the owner's "no text" crops of 2026-11-29 the measure must find before it is adopted
LABELLED_EMPTY_BAR = 0.02   # at most this share of the crops the owner typed text on may be called empty; this
                            # session's proposed value (2026-11-30), listed for the owner in approval.md


class EmptyError(Exception):
    pass


def ink_share(png):
    with Image.open(io.BytesIO(png)) as image:
        grey = image.convert("L")
    w, h = grey.size
    if w <= 2 * MARGIN or h <= 2 * MARGIN:
        return 0.0
    inside = grey.crop((MARGIN, MARGIN, w - MARGIN, h - MARGIN))
    dark = sum(inside.histogram()[:INK_LEVEL])            # pixels darker than INK_LEVEL
    return dark / ((w - 2 * MARGIN) * (h - 2 * MARGIN))


def is_empty(png):
    return ink_share(png) < EMPTY_INK


def adopted(cfg, ledger_count):
    """True when a decision adopts the measure with its evaluation on the owner's six crops; else False."""
    path = records_home(cfg, "empty_pictures.toml")
    if not path.is_file():
        return False
    row = tomllib.loads(path.read_text(encoding="utf-8"))
    if not row.get("adopted"):
        return False
    try:
        check_source("the empty-picture check", row.get("source"), records_home(cfg, "decisions"), ledger_count)
    except SplitError as e:
        raise EmptyError(str(e)) from None
    evaluation = row.get("evaluation")
    if not evaluation or not evaluation.get("file"):
        raise EmptyError("the empty-picture check is adopted only with its evaluation on the owner's six 'no text' "
                         "crops")
    if not evaluation.get("labelled") or evaluation.get("labelled_called_empty") is None:
        raise EmptyError("the empty-picture evaluation must say how many of the owner-labelled crops it calls empty")
    share = evaluation["labelled_called_empty"] / evaluation["labelled"]
    if share > LABELLED_EMPTY_BAR:
        raise EmptyError(f"the empty-picture check calls {share * 100:.1f} % of the owner-labelled crops empty; the bar "
                         f"is at most {LABELLED_EMPTY_BAR * 100:.0f} %")
    if (evaluation.get("found"), evaluation.get("of")) != (OWNER_CROPS, OWNER_CROPS):
        raise EmptyError(f"the empty-picture check found {evaluation.get('found')} of {evaluation.get('of')} of the "
                         f"owner's crops; it is adopted only when it finds all {OWNER_CROPS}")
    return True
