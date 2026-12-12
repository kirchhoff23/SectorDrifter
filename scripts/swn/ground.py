"""Pure Phase 3 calculation previews, not campaign actions or legality checks."""

from copy import deepcopy

from .checks import RULE_REFERENCE
from .state import fields, integer, string


def require(value, message):
    if not value:
        raise ValueError(message)


def signed(value):
    require(type(value) is int, "Integer modifier required")


def boolean(value):
    require(type(value) is bool, "Boolean required")


def dice(values, count, sides):
    require(type(values) is list and len(values) == count, "Wrong dice count")
    for value in values:
        integer(value, 1)
        require(value <= sides, "Die outside range")
    return sum(values)


def reference(page):
    return dict(RULE_REFERENCE, printed_page=page, pdf_page=page + 4)


def check(request):
    fields(request, "dice reroll replacements modifier target mode")
    signed(request["modifier"])
    integer(request["target"])
    mode = request["mode"]
    require(
        mode
        in (
            "ordinary",
            "specialist-1",
            "specialist-2",
            "expert-reroll",
            "diplomat",
        ),
        "Unsupported check mode",
    )
    count = 3 if mode == "specialist-1" else 4 if mode == "specialist-2" else 2
    dice(request["dice"], count, 6)
    require(
        type(request["reroll"]) is list
        and type(request["replacements"]) is list,
        "Explicit roll lists required",
    )
    values = list(request["dice"])
    page = 47
    if mode == "diplomat":
        page = 21
        replacements = request["replacements"]
        dice(replacements, values.count(1), 6)
        replacements = iter(replacements)
        values = [
            next(replacements) if value == 1 else value for value in values
        ]
    else:
        require(not request["replacements"], "Unused replacement dice")
    if mode.startswith("specialist"):
        page = 22
        values = sorted(values)[-2:]
    total = sum(values) + request["modifier"]
    if mode == "expert-reroll":
        page = 17
        require(
            total < request["target"], "Expert reroll requires a failed check"
        )
        total = max(total, dice(request["reroll"], 2, 6) + request["modifier"])
    else:
        require(not request["reroll"], "Unused reroll")
    return dict(
        total=total,
        outcome="success" if total >= request["target"] else "failure",
        rule_reference=reference(page),
    )


def attack(request):
    fields(
        request,
        "roll hit_bonus ac damage_dice damage_sides damage_bonus melee shock shock_ac shock_bonus shock_blocked weapon_effective",
    )
    dice([request["roll"]], 1, 20)
    signed(request["hit_bonus"])
    integer(request["ac"])
    integer(request["damage_sides"], 1)
    require(
        type(request["damage_dice"]) is list and request["damage_dice"],
        "Explicit weapon damage dice required",
    )
    rolled = dice(
        request["damage_dice"],
        len(request["damage_dice"]),
        request["damage_sides"],
    )
    signed(request["damage_bonus"])
    signed(request["shock_bonus"])
    integer(request["shock"])
    integer(request["shock_ac"])
    for key in ("melee", "shock_blocked", "weapon_effective"):
        boolean(request[key])
    total = request["roll"] + request["hit_bonus"]
    hit = total >= request["ac"]
    shock = (
        max(0, request["shock"] + request["shock_bonus"])
        if request["melee"]
        and request["shock"] > 0
        and request["ac"] <= request["shock_ac"]
        and not request["shock_blocked"]
        else 0
    )
    damage = max(0, rolled + request["damage_bonus"], shock) if hit else shock
    if not request["weapon_effective"]:
        damage = 0
    return dict(
        total=total,
        hit=hit,
        damage=damage,
        shock_floor=shock,
        rule_reference=reference(49),
    )


def initiative(request):
    fields(request, "actors tie_order")
    require(
        type(request["actors"]) is list and request["actors"],
        "Actors required",
    )
    require(
        type(request["tie_order"]) is list,
        "Explicit same-side tie order required",
    )
    rows = {}
    for actor in request["actors"]:
        fields(actor, "id die dexterity pc")
        string(actor["id"])
        require(actor["id"] not in rows, "Duplicate actor")
        signed(actor["dexterity"])
        boolean(actor["pc"])
        rows[actor["id"]] = dict(
            total=dice([actor["die"]], 1, 8) + actor["dexterity"],
            pc=actor["pc"],
        )
    order = request["tie_order"]
    require(
        all(type(key) is str for key in order)
        and len(order) == len(rows)
        and set(order) == set(rows),
        "Tie order must enumerate actors once",
    )
    return dict(
        order=sorted(
            rows,
            key=lambda key: (
                -rows[key]["total"],
                -int(rows[key]["pc"]),
                order.index(key),
            ),
        ),
        scores=rows,
        rule_reference=reference(48),
    )


def saving_throw(request):
    fields(request, "die target bonus")
    signed(request["bonus"])
    integer(request["target"])
    total = dice([request["die"]], 1, 20) + request["bonus"]
    return dict(
        total=total,
        success=total >= request["target"],
        rule_reference=reference(5),
    )


def stabilization(request):
    fields(request, "dice modifier rounds tools")
    signed(request["modifier"])
    integer(request["rounds"])
    require(request["rounds"] < 6, "Six-round mortality deadline reached")
    require(
        request["tools"] in ("none", "medkit", "lazarus"),
        "Unsupported trauma tools",
    )
    target = {"none": 10, "medkit": 8, "lazarus": 6}[
        request["tools"]
    ] + request["rounds"]
    total = dice(request["dice"], 2, 6) + request["modifier"]
    return dict(
        total=total,
        target=target,
        stabilized=total >= target,
        patches_spent=int(request["tools"] == "lazarus"),
        rule_reference=reference(53),
    )


def effort(request):
    fields(request, "maximum commitments operation id duration")
    integer(request["maximum"])
    require(
        type(request["commitments"]) is dict, "Commitment inventory required"
    )
    for key, value in request["commitments"].items():
        string(key)
        require(
            value in ("ongoing", "scene", "day"), "Unknown commitment duration"
        )
    require(
        len(request["commitments"]) <= request["maximum"],
        "Overcommitted Effort",
    )
    updated = deepcopy(request["commitments"])
    op = request["operation"]
    if op == "commit":
        string(request["id"])
        require(request["id"] not in updated, "Commitment ID already used")
        require(
            request["duration"] in ("ongoing", "scene", "day"),
            "Unknown duration",
        )
        require(len(updated) < request["maximum"], "No available Effort")
        updated[request["id"]] = request["duration"]
    elif op == "release":
        require(request["duration"] is None, "Unused duration")
        require(
            type(request["id"]) is str
            and updated.get(request["id"]) == "ongoing",
            "Only ongoing Effort can be voluntarily released",
        )
        del updated[request["id"]]
    else:
        require(
            request["id"] is None and request["duration"] is None,
            "Unused recovery inputs",
        )
        require(
            op in ("scene-end", "night-rest"), "Unsupported Effort operation"
        )
        updated = (
            {}
            if op == "night-rest"
            else {k: v for k, v in updated.items() if v != "scene"}
        )
    return dict(
        commitments=updated,
        available=request["maximum"] - len(updated),
        rule_reference=reference(31),
    )


def strain(request):
    fields(request, "current constitution addition rested fed healthy")
    for key in ("current", "addition"):
        integer(request[key])
    integer(request["constitution"], 3)
    require(
        request["current"] <= request["constitution"],
        "Strain already exceeds Constitution",
    )
    for key in ("rested", "fed", "healthy"):
        boolean(request[key])
    require(
        not request["rested"] or request["addition"] == 0,
        "Separate recovery and application",
    )
    permitted = (
        request["current"] + request["addition"] <= request["constitution"]
    )
    new = (
        request["current"] + request["addition"]
        if permitted
        else request["current"]
    )
    if request["rested"] and request["fed"] and request["healthy"]:
        new = max(0, new - 1)
    return dict(permitted=permitted, strain=new, rule_reference=reference(32))


def preview(request):
    fields(request, "operation payload")
    operations = dict(
        check=check,
        attack=attack,
        initiative=initiative,
        save=saving_throw,
        stabilize=stabilization,
        effort=effort,
        strain=strain,
    )
    require(
        type(request["operation"]) is str
        and request["operation"] in operations,
        "Unsupported ground preview",
    )
    result = operations[request["operation"]](request["payload"])
    return dict(
        status="preview",
        inputs=deepcopy(request),
        result=result,
        campaign_mutated=False,
        legality_validated=False,
    )
