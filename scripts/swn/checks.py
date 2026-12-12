"""Ordinary SWN skill checks; Revised Free Edition, printed page 47."""

from copy import deepcopy

from .state import RULESET, VERSION, fields, integer, string

RULE_REFERENCE = {
    "title": "Stars Without Number: Revised Edition, Free Edition",
    "printed_page": 47,
    "pdf_page": 51,
    "source_sha256": "22ef6826a5b350d66888eef386b3c7f8bf02f091c18183a241e52c3cf2f44a3f",
}


def skill_check(request):
    fields(request, "command_id dice modifiers target at exception")
    string(request["command_id"])
    integer(request["at"])
    if type(request["dice"]) is not list or not all(
        type(die) is int for die in request["dice"]
    ):
        raise ValueError("Explicit integer dice required")
    if type(request["modifiers"]) is not dict or not all(
        type(key) is str and type(value) is int
        for key, value in request["modifiers"].items()
    ):
        raise ValueError("Named integer modifiers required")
    modifiers = request["modifiers"]
    if not {
        "skill",
        "attribute",
    } <= modifiers.keys() or not modifiers.keys() <= {
        "skill",
        "attribute",
        "circumstance",
    }:
        raise ValueError(
            "Explicit skill/attribute and optional circumstance required"
        )
    integer(modifiers["skill"], -1)
    integer(request["target"])
    if request["exception"] is not None:
        string(request["exception"])
    result = {
        "command_id": request["command_id"],
        "ruleset_id": RULESET,
        "ruleset_version": VERSION,
        "inputs": deepcopy(request),
        "at": request["at"],
        "status": "unsupported",
        "reason": "Only ordinary checks without exceptions are supported",
        "total": None,
        "outcome": None,
        "rule_reference": deepcopy(RULE_REFERENCE),
        "delta": {},
    }
    if request["exception"] is not None:
        return result
    if len(request["dice"]) != 2 or any(
        die < 1 or die > 6 for die in request["dice"]
    ):
        raise ValueError(
            "Ordinary checks require exactly two explicit d6 results"
        )
    total = sum(request["dice"]) + sum(modifiers.values())
    result.update(
        status="resolved",
        reason=None,
        total=total,
        outcome="success" if total >= request["target"] else "failure",
    )
    return result
