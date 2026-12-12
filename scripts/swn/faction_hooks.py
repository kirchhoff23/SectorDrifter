"""Explicit faction reaction dice, arrivals and once-per-turn exceptions."""

from . import sectors, ships
from .characters import require
from .state import fields, integer


def input_for(state, key, required=False):
    values = state["space"]["factions"].get("_reactions", {})
    require(
        not required or key in values, "Missing faction reaction input: " + key
    )
    return values.pop(key, None)


def test(
    state,
    key,
    actor,
    defender,
    world,
    attack="cunning",
    defense="cunning",
    required=True,
    extra=0,
):
    from . import factions as f

    p = input_for(state, key, required)
    if p is None:
        return False
    fields(p, "attack defense attack_tags defense_tags")
    # Tag choices remain bound to the owning faction, never caller bonuses.
    at = f.roll(state, actor, attack, world, p["attack"], p["attack_tags"])
    de = f.roll(
        state, defender, defense, world, p["defense"], p["defense_tags"], True
    )
    if extra:
        value = input_for(state, key + ":extra", True)
        de = max(
            de,
            ships.ground.dice([value], 1, 10)
            + f.faction(state, defender)["ratings"][defense],
        )
    return at > de


def permission(state, owner, world, typ, moving=False):
    from . import factions as f

    r = ships.DATA["assets"][typ]
    if not r["permission"] or moving and typ == "capital-fleet":
        return True
    target = f.faction(state, owner)
    if target["permission_blocked"].get(world, 0) > target["activated_round"]:
        return False
    for key, a in list(f.units(state).items()):
        if (
            a["owner"] != owner
            and a["world"] == world
            and a["type"] == "lobbyists"
            and f.alive(state, a)
        ):
            if test(
                state,
                "lobby:" + key + ":" + owner + ":" + world,
                a["owner"],
                owner,
                world,
                required=False,
            ):
                target["permission_blocked"][world] = (
                    target["activated_round"] + 1
                )
                return False
    return True


def arrived(state, key):
    from . import factions as f

    a = f.units(state)[key]
    world = a["world"]
    owner = a["owner"]
    for other, unit in list(f.units(state).items()):
        if (
            unit["owner"] != owner
            and unit["world"] == world
            and unit["type"] == "tripwire-cells"
            and f.alive(state, unit)
            and a["stealth"]
        ):
            if test(
                state,
                "tripwire:" + other + ":" + key,
                unit["owner"],
                owner,
                world,
            ):
                a["stealth"] = False
    for rival, ff in state["space"]["factions"]["factions"].items():
        if (
            rival != owner
            and ff["hp"] > 0
            and "pirates" in ff["tags"]
            and world in ff["bases"]
        ):
            f.spend(f.faction(state, owner), 1)
            ff["faccreds"] += 1


def move(state, key, destination, permission_granted=True):
    from . import factions as f

    a = f.units(state)[key]
    owner = a["owner"]
    require(a["world"] != destination, "Asset is already on destination world")
    if not a["stealth"]:
        if permission_granted:
            if not permission(state, owner, destination, a["type"], True):
                return False
    locks = [
        k
        for k, v in f.units(state).items()
        if v["world"] == destination
        and v["owner"] != owner
        and owner in v["lock_targets"]
        and f.alive(state, v)
    ]
    if locks:
        # Source gives a fee and a one-turn wait. Multiple records of the same
        # restriction do not silently multiply either penalty.
        fee = input_for(state, "lockdown:" + key, True)
        f.spend(f.faction(state, owner), ships.ground.dice([fee], 1, 4))
        a["transit"] = dict(
            destination=destination,
            arrives=state["space"]["factions"]["round"] + 1,
        )
        a["ready"] = max(a["ready"], a["transit"]["arrives"])
    else:
        a["world"] = destination
        arrived(state, key)


def start(state, owner):
    from . import factions as f

    now = state["space"]["factions"]["round"]
    for key, a in list(f.units(state).items()):
        if (
            a["owner"] == owner
            and a["transit"] is not None
            and a["transit"]["arrives"] <= now
        ):
            a["world"] = a["transit"]["destination"]
            a["transit"] = None
            arrived(state, key)
        if a["owner"] == owner and a["disabled_cost"]:
            pay = input_for(state, "settle:" + key)
            if pay is not None:
                require(
                    pay is True,
                    "Explicit disabled-asset settlement must be true",
                )
                f.spend(f.faction(state, owner), a["disabled_cost"])
                a["disabled_cost"] = 0
    for key, matrix in list(f.units(state).items()):
        if (
            matrix["owner"] != owner
            or matrix["type"] != "panopticon-matrix"
            or not f.alive(state, matrix)
        ):
            continue
        for target, a in list(f.units(state).items()):
            if (
                a["owner"] == owner
                or not a["stealth"]
                or a["world"] != matrix["world"]
                or a["transit"] is not None
            ):
                continue
            extra = int("perimeter-agency" in f.faction(state, owner)["tags"])
            # The asset's owner must win to remain hidden.
            if not test(
                state,
                "panopticon:" + key + ":" + target,
                a["owner"],
                owner,
                a["world"],
                extra=extra,
            ):
                a["stealth"] = False


def rerolls(state, owner, world, dice, requests, sides=10):
    from . import factions as f

    actual = list(dice)
    require(type(requests) is list, "Reroll choices must be a list")
    for p in requests:
        fields(p, "source owner index value")
        integer(p["index"])
        require(p["index"] < len(actual), "Reroll index outside dice")
        ships.ground.dice([p["value"]], 1, sides)
        ff = f.faction(state, p["owner"])
        if p["source"] == "psychic-academy":
            require(
                p["owner"] != owner
                and "psychic-academy" in ff["tags"]
                and sides == 10,
                "Psychic Academy can force an enemy d10 reroll",
            )
            f.used(ff, "psychic-academy")
        else:
            require(
                p["source"]
                in dict(f.local(state, p["owner"], world, "book-of-secrets")),
                "Usable local Book of Secrets required",
            )
            f.used(ff, "book-of-secrets")
        actual[p["index"]] = p["value"]
    return actual


def transit_web(state, owner, operations):
    from . import factions as f

    require(type(operations) is list, "Transit Web operations must be a list")
    for p in operations:
        fields(p, "web assets destination permission")
        require(p["web"] in f.units(state), "Unknown Transit Web")
        web = f.units(state)[p["web"]]
        require(
            web["owner"] == owner
            and web["type"] == "transit-web"
            and f.alive(state, web),
            "Usable Transit Web required",
        )
        require(
            type(p["assets"]) is list
            and p["assets"]
            and len(p["assets"]) == len(set(p["assets"])),
            "Unique transport assets required",
        )
        require(
            p["destination"] in state["space"]["worlds"],
            "Unknown transit destination",
        )
        center = state["space"]["worlds"][web["world"]]
        require(
            sectors.distance(
                center, state["space"]["worlds"][p["destination"]]
            )
            <= 3,
            "Web destination outside radius",
        )
        f.spend(f.faction(state, owner), 1)
        for key in p["assets"]:
            require(key in f.units(state), "Unknown web passenger")
            a = f.units(state)[key]
            r = f.row(a)
            require(
                a["owner"] == owner
                and f.alive(state, a)
                and r["stat"] in ("cunning", "wealth")
                and r["kind"] != "starship"
                and sectors.distance(
                    center, state["space"]["worlds"][a["world"]]
                )
                <= 3,
                "Invalid web passenger",
            )
            if not a["stealth"]:
                f.permitted(
                    state,
                    owner,
                    p["destination"],
                    a["type"],
                    p["permission"],
                    True,
                )
            move(state, key, p["destination"])
