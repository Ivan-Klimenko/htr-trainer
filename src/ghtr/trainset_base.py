"""The training set's shared parts (spec training-set): its error, its in-memory form and the card values it needs."""
from dataclasses import dataclass, field


class TrainSetError(Exception):
    pass


@dataclass
class TrainingSet:
    name: str
    rows: list
    validation: list
    plan: dict
    pictures: dict        # picture path inside the set -> PNG bytes
    synthetic: list = field(default_factory=list)
    synthetic_validation: list = field(default_factory=list)
    machine_out: list = field(default_factory=list)   # every line with a machine reading that is not in: label, reason
    picture_note: dict | None = None   # a legacy set's picture words, written beside the plan (outside its hash)
    reasons: dict = field(default_factory=dict)   # line id -> why the set left it out (for inspection; never written)


def check_params(params):
    if "writer_cap" not in params:
        raise TrainSetError("writer_cap is not given (a card value)")
    from .pictures import ENDS_RULES

    if params.get("picture_ends") is not None and params["picture_ends"] not in ENDS_RULES:
        raise TrainSetError(f"picture_ends {params['picture_ends']!r} is not an end padding rule "
                            f"({', '.join(ENDS_RULES)})")
    weights = params.get("weights", {})
    if params.get("label_method") and "arbiter_masks" not in params:
        raise TrainSetError("arbiter_masks is not given (a card value)")
    for name in ("confirmed", "unconfirmed") + (("machine",) if params.get("label_method") else ()):
        value = weights.get(name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise TrainSetError(f"a weight is a whole number of reads per pass: {name} {value}")
