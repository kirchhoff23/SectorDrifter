"""RFE faction turns with explicit dice/defender choices and separate FacCreds."""

from copy import deepcopy

from . import sectors, ships, faction_hooks as hooks
from .characters import require
from .state import fields, integer, string

ATTRS = ("force", "cunning", "wealth")
GOALS = set(
    "military-conquest commercial-expansion intelligence-coup blood-the-enemy peaceable-kingdom invincible-valor expand-influence destroy-the-foe planetary-seizure inside-enemy-territory wealth-of-worlds".split()
)
HP_VALUES = (0, 1, 2, 4, 6, 9, 12, 16, 20)
TAGS = set(
    "colonists deep-rooted eugenics-cult exchange-consulate fanatical imperialists machiavellian mercenary-group perimeter-agency pirates plutocratic preceptor-archive psychic-academy savage scavengers secretive technical-expertise theocratic warlike".split()
)
TRANSPORT = {
    "smugglers": (2, 1, "special-forces", 1),
    "seductress": (1, 0, "self", 1),
    "covert-shipping": (3, 1, "special-forces", 1),
    "covert-transit-net": (3, 0, "special-forces", 10000),
    "heavy-drop-assets": (1, 1, "non-starship", 1),
    "beachhead-landers": (1, 1, "all", 10000),
    "extended-theater": (2, 1, "non-starship", 1),
    "deep-strike-landers": (3, 2, "non-starship", 1),
    "strike-fleet": (1, 0, "self", 1),
    "blockade-fleet": (1, 0, "self", 1),
    "space-marines": (1, 0, "self", 1),
    "capital-fleet": (3, 0, "self", 1),
    "freighter-contract": (2, 1, "non-force", 1),
    "shipping-combine": (2, 1, "non-force", 10000),
    "blockade-runners": (3, 2, "troops", 1),
    "surveyors": (2, 0, "self", 1),
    "mercenaries": (1, 0, "self", 1),
    "scavenger-fleet": (3, 0, "self", 1),
}


def empty():
    return dict(round=0, factions={}, assets={}, history=[])


def maximum(f):
    return 4 + sum(HP_VALUES[f["peak"][a]] for a in ATTRS)


def faction(state, key):
    require(key in state["space"]["factions"]["factions"], "Unknown faction")
    return state["space"]["factions"]["factions"][key]


def units(state):
    return state["space"]["factions"]["assets"]


def row(asset):
    return ships.DATA["assets"][asset["type"]]


def alive(state, asset):
    f = faction(state, asset["owner"])
    return (
        f["hp"] > 0
        and asset["hp"] > 0
        and asset["ready"] <= f["activated_round"]
        and asset["missed"] == 0
        and asset["disabled_cost"] == 0
        and asset["protected_by"] is None
        and asset["transit"] is None
    )


def local(state, owner, world, kind=None):
    return [
        (key, a)
        for key, a in units(state).items()
        if a["owner"] == owner
        and a["world"] == world
        and alive(state, a)
        and (kind is None or a["type"] == kind)
    ]


def spend(f, amount):
    integer(amount)
    require(f["faccreds"] >= amount, "Insufficient FacCreds")
    f["faccreds"] -= amount


def create(state, key, name, ratings, homeworld, tags, governments, faccreds):
    from .story import identifier, unique

    identifier(key)
    string(name)
    fs = state["space"]["factions"]
    require(key not in fs["factions"], "Faction already exists")
    fields(ratings, "force cunning wealth")
    for v in ratings.values():
        integer(v, 1)
        require(v <= 8, "Faction rating cap exceeded")
    unique(tags)
    unique(governments)
    require(set(tags) <= TAGS and len(tags) <= 2, "Unsupported faction tags")
    require(
        homeworld in state["space"]["worlds"]
        and set(governments) <= set(state["space"]["worlds"]),
        "Unknown faction world",
    )
    integer(faccreds)
    f = dict(
        name=name,
        ratings=deepcopy(ratings),
        peak=deepcopy(ratings),
        hp=0,
        faccreds=faccreds,
        xp6=0,
        homeworld=homeworld,
        tags=list(tags),
        governments=list(governments),
        bases={},
        goal=None,
        goal_progress=dict(
            kills=[],
            damage=0,
            quiet=0,
            expansions=[],
            seizures=[],
            contested=[],
        ),
        used=[],
        trained_worlds=[],
        discount=0,
        relocation=None,
        seizing=None,
        last_wealth_goal=0,
        activated_round=state["space"]["factions"]["round"],
        permission_blocked={},
    )
    f["hp"] = maximum(f)
    f["bases"][homeworld] = dict(hp=f["hp"], max_hp=f["hp"], ready=0)
    if "colonists" in tags and homeworld not in f["governments"]:
        f["governments"].append(homeworld)
    fs["factions"][key] = f
    return dict(faction=key, max_hp=f["hp"], source=ships.reference(212))


def effective_tl(state, owner, world, attribute):
    f = faction(state, owner)
    tl = state["space"]["worlds"][world]["tech_level"]
    if (
        ("colonists" in f["tags"] and world == f["homeworld"])
        or ("technical-expertise" in f["tags"] and world in f["bases"])
        or world in f["trained_worlds"]
        or local(state, owner, world, "laboratory")
    ):
        tl = max(tl, 4)
    if attribute in ("cunning", "wealth") and local(
        state, owner, world, "pretech-researchers"
    ):
        tl = max(tl, 5)
    if attribute == "wealth" and any(
        a["owner"] == owner
        and a["type"] == "rd-department"
        and alive(state, a)
        for a in units(state).values()
    ):
        tl = max(tl, 4)
    return tl


def permitted(state, owner, world, asset_type, permission, moving=False):
    f = faction(state, owner)
    r = ships.DATA["assets"][asset_type]
    need = r["permission"] and not (moving and asset_type == "capital-fleet")
    if need:
        require(type(permission) is bool, "Permission flag required")
        require(
            permission
            or world in f["governments"]
            or local(state, owner, world, "popular-movement"),
            "Planetary government permission required",
        )


def quote(state, owner, world, asset_type, permission, pretech=False):
    require(asset_type in ships.DATA["assets"], "Unknown faction asset")
    f = faction(state, owner)
    require(
        f["hp"] > 0 and f["bases"],
        "Asset purchase requires a surviving faction and Base of Influence",
    )
    r = ships.DATA["assets"][asset_type]
    require(
        world in state["space"]["worlds"]
        and (
            world == f["homeworld"]
            or world in f["bases"]
            and f["bases"][world]["ready"]
            <= state["space"]["factions"]["round"]
        ),
        "A ready Base of Influence is required",
    )
    require(
        r["rank"] <= f["ratings"][r["stat"]],
        "Faction cannot support asset rating",
    )
    require(
        r["tl"] <= effective_tl(state, owner, world, r["stat"])
        or pretech
        and r["stat"] == "force"
        and r["tl"] <= 5,
        "World cannot manufacture asset",
    )
    require(
        asset_type != "gengineered-slaves" or "eugenics-cult" in f["tags"],
        "Eugenics Cult required",
    )
    if r["kind"] == "starship":
        w = state["space"]["worlds"][world]
        require(
            w["shipyard"]
            or "technical-expertise" in f["tags"]
            and w["population"] >= 10000
            or "colonists" in f["tags"]
            and world == f["homeworld"]
            and w["population"] >= 100000,
            "Starship infrastructure/support required",
        )
    permitted(state, owner, world, asset_type, permission)
    cost = r["cost"]
    if pretech:
        cost = ships.rounded_up(cost * 3, 2)
    if "preceptor-archive" in f["tags"] and r["tl"] >= 4:
        cost = max(0, cost - 1)
    if f["discount"]:
        cost = max(cost // 2, cost - f["discount"])
    if any(
        a["owner"] != owner
        and a["world"] == world
        and a["type"] == "local-investments"
        and alive(state, a)
        for a in units(state).values()
    ):
        cost += 1
    return cost


def add_asset(
    state, owner, key, asset_type, world, permission, pay=True, pretech=False
):
    from .story import identifier

    identifier(key)
    require(key not in units(state), "Asset ID already exists")
    cost = quote(state, owner, world, asset_type, permission, pretech)
    f = faction(state, owner)
    if pay:
        spend(f, cost)
    f["discount"] = 0
    units(state)[key] = dict(
        type=asset_type,
        owner=owner,
        world=world,
        hp=ships.DATA["assets"][asset_type]["hp"],
        ready=state["space"]["factions"]["round"] + int(pay),
        missed=0,
        stealth="secretive" in f["tags"] or asset_type == "psychic-assassins",
        known_to=[],
        ability_blocked_until=0,
        sedition_target=None,
        protected_by=None,
        disabled_cost=0,
        lock_targets=[],
        transit=None,
    )
    if pay:
        hooks.arrived(state, key)
    return cost


def used(f, name):
    require(name not in f["used"], "Faction ability already used this turn")
    f["used"].append(name)


def roll(
    state,
    owner,
    attribute,
    world,
    values,
    choices,
    defending=False,
    enemy_asset=None,
    own_asset=None,
):
    """Optional tag choices are explicit; mandatory asset bonuses are derived."""
    fields(values, "dice ones" + (" rerolls" if "rerolls" in values else ""))
    f = faction(state, owner)
    require(
        type(choices) is list and len(choices) == len(set(choices)),
        "Unique tag choices required",
    )
    count = 1
    if enemy_asset != "blackmail":
        for tag in choices:
            require(tag in f["tags"], "Faction does not own tag")
            valid = (
                (
                    tag == "deep-rooted"
                    and defending
                    and world == f["homeworld"]
                )
                or (
                    tag == "exchange-consulate"
                    and defending
                    and attribute == "wealth"
                )
                or (
                    tag == "theocratic"
                    and defending
                    and attribute == "cunning"
                )
                or (
                    tag == "machiavellian"
                    and not defending
                    and attribute == "cunning"
                )
                or (
                    tag == "plutocratic"
                    and not defending
                    and attribute == "wealth"
                )
                or (
                    tag == "warlike" and not defending and attribute == "force"
                )
                or (
                    tag == "savage"
                    and defending
                    and own_asset is not None
                    and ships.DATA["assets"][own_asset]["tl"] == 0
                )
                or (
                    tag == "perimeter-agency"
                    and not defending
                    and enemy_asset is not None
                    and ships.DATA["assets"][enemy_asset]["tl"] == 5
                )
                or (
                    tag == "imperialists"
                    and not defending
                    and f["seizing"] is not None
                )
                or (
                    tag == "eugenics-cult"
                    and own_asset == "gengineered-slaves"
                )
            )
            require(valid, "Tag does not apply to this test")
            if tag not in ("deep-rooted", "imperialists"):
                used(f, tag)
            count += 1
    else:
        require(not choices, "Blackmail suppresses tag dice")
    if attribute == "cunning" and local(
        state, owner, world, "panopticon-matrix"
    ):
        count += 1
    ships.ground.dice(values["dice"], count, 10)
    require(
        type(values["ones"]) is list,
        "Explicit fanatic replacement dice required",
    )
    selected = hooks.rerolls(
        state, owner, world, values["dice"], values.get("rerolls", [])
    )
    replacements = iter(values["ones"])
    actual = []
    for die in selected:
        if "fanatical" in f["tags"]:
            while die == 1:
                die = next(replacements, None)
                require(
                    die is not None, "Fanatical needs replacement for every1"
                )
                ships.ground.dice([die], 1, 10)
        actual.append(die)
    require(
        next(replacements, None) is None, "Unused fanatic replacement dice"
    )
    return max(actual) + f["ratings"][attribute]


def destroy(state, key, credit=None, options=None):
    if key not in units(state):
        return
    a = units(state)[key]
    owner = a["owner"]
    f = faction(state, owner)
    options = options or {}
    if options.get("false_front"):
        other = options["false_front"]
        require(
            other in dict(local(state, owner, a["world"], "false-front"))
            and other != key,
            "No usable False Front",
        )
        destroy(state, other)
        a["hp"] = max(1, a["hp"])
        return
    holes = local(state, owner, a["world"], "boltholes")
    if holes and row(a)["kind"] in ("military", "special-forces"):
        a["hp"] = 0
        a["protected_by"] = holes[0][0]
        return
    if options.get("medical_center"):
        center = options["medical_center"]
        require(
            center in dict(local(state, owner, a["world"], "medical-center"))
            and row(a)["kind"] in ("military", "special-forces"),
            "Medical Center cannot salvage asset",
        )
        used(f, "medical:" + center)
        spend(f, row(a)["cost"] // 2)
        a["hp"] = 1
        return
    kind = a["type"]
    stat = row(a)["stat"]
    rank = row(a)["rank"]
    del units(state)[key]
    if "scavengers" in f["tags"]:
        f["faccreds"] += 1
    if credit is not None and credit != owner:
        victor = faction(state, credit)
        victor["goal_progress"]["kills"].append(
            dict(id=key, stat=stat, rank=rank)
        )
        if "scavengers" in victor["tags"]:
            victor["faccreds"] += 1
    for protected in [
        k for k, v in units(state).items() if v["protected_by"] == key
    ]:
        del units(state)[protected]
    for v in units(state).values():
        if v["sedition_target"] not in units(state):
            v["sedition_target"] = None
        if v["protected_by"] not in units(state):
            v["protected_by"] = None


def erase(state, key):
    """Loss/sale/adventure outcomes bypass damage-only rescue reactions."""
    units(state).pop(key, None)
    for child in [
        k for k, v in units(state).items() if v["protected_by"] == key
    ]:
        units(state).pop(child)
    for a in units(state).values():
        if a["sedition_target"] not in units(state):
            a["sedition_target"] = None


def damage_dice(state, owner, values, expression):
    """Fanatical rerolls every die showing1, including damage dice."""
    if type(values) is list:
        values = dict(dice=values, ones=[])
    fields(values, "dice ones")
    import re

    count, sides, bonus = re.fullmatch(
        r"(\d+)d(\d+)([+-]\d+)?", expression
    ).groups()
    ships.ground.dice(values["dice"], int(count), int(sides))
    replacements = iter(values["ones"])
    actual = []
    for die in values["dice"]:
        if "fanatical" in faction(state, owner)["tags"]:
            while die == 1:
                die = next(replacements, None)
                require(
                    die is not None,
                    "Fanatical damage needs replacement for every1",
                )
                ships.ground.dice([die], 1, int(sides))
        actual.append(die)
    require(next(replacements, None) is None, "Unused damage replacement dice")
    return max(0, sum(actual) + int(bonus or 0))


def hurt(state, key, amount, credit=None, options=None):
    integer(amount)
    if key not in units(state) or not amount:
        return 0
    a = units(state)[key]
    before = a["hp"]
    if amount >= before and options and options.get("false_front"):
        other = options["false_front"]
        require(
            other in dict(local(state, a["owner"], a["world"], "false-front"))
            and other != key,
            "No usable False Front",
        )
        destroy(state, other)
        return 0
    a["hp"] = max(0, before - amount)
    if credit is not None:
        faction(state, credit)["goal_progress"]["damage"] += min(
            before, amount
        )
    if a["hp"] == 0:
        destroy(state, key, credit, options)
    return min(before, amount)


def base_damage(state, owner, world, amount, credit=None):
    f = faction(state, owner)
    require(world in f["bases"], "No defending base")
    loss = min(f["bases"][world]["hp"], amount)
    f["bases"][world]["hp"] -= loss
    f["hp"] = max(0, f["hp"] - loss)
    if credit is not None:
        faction(state, credit)["goal_progress"]["damage"] += loss
    if f["bases"][world]["hp"] == 0:
        del f["bases"][world]
    return loss


def battle(state, owner, op):
    fields(
        op,
        "attacker defender_faction defender bypass attack defense attack_tags defense_tags damage counter side_effect rescue",
    )
    aa = op["attacker"]
    other = op["defender_faction"]
    require(
        aa in units(state)
        and units(state)[aa]["owner"] == owner
        and alive(state, units(state)[aa]),
        "Unavailable attacking asset",
    )
    a = units(state)[aa]
    r = row(a)
    world = a["world"]
    require(
        r["attack"] is not None
        and other != owner
        and faction(state, other)["hp"] > 0,
        "Illegal faction attack",
    )
    require(
        not any(
            v["sedition_target"] == aa
            and alive(state, v)
            and v["world"] == world
            for v in units(state).values()
        ),
        "Sedition prevents this asset attacking",
    )
    defender = op["defender"]
    if defender == "base":
        require(
            world in faction(state, other)["bases"],
            "Defending base unavailable",
        )
        d = None
        dr = None
    elif defender is None:
        require(
            a["type"] in ("informers", "transport-lockdown"),
            "This attack requires a defending asset",
        )
        d = None
        dr = None
    else:
        require(defender in units(state), "Unknown defending asset")
        d = units(state)[defender]
        dr = row(d)
        require(
            d["owner"] == other and d["world"] == world and alive(state, d),
            "Defender unavailable/remote",
        )
        require(
            not d["stealth"] or owner in d["known_to"],
            "Attacker does not know stealthed target",
        )
        require(
            d["type"] != "seductress" or r["kind"] == "special-forces",
            "Only Special Forces can attack Seductress",
        )
        require(
            d["type"] != "planetary-defenses" or r["kind"] == "starship",
            "Planetary defenses can only defend vs starships",
        )
        require(
            d["type"] != "integral-protocols" or r["defense"] == "cunning",
            "Integral Protocols can only defend Cunning",
        )
        require(
            a["type"] != "lawyers" or dr["stat"] != "force",
            "Lawyers cannot attack Force assets",
        )
    at = roll(
        state,
        owner,
        r["attack"],
        world,
        op["attack"],
        op["attack_tags"],
        False,
        d["type"] if d else None,
        a["type"],
    )
    de = roll(
        state,
        other,
        r["defense"],
        world,
        op["defense"],
        op["defense_tags"],
        True,
        a["type"],
        d["type"] if d else None,
    )
    if d and d["type"] == "integral-protocols":
        # Integral Protocols' mandatory extra die is supplied separately.
        fields(op["side_effect"], "integral_die")
        ships.ground.dice([op["side_effect"]["integral_die"]], 1, 10)
        de = max(
            de,
            op["side_effect"]["integral_die"]
            + faction(state, other)["ratings"][r["defense"]],
        )
    tie = at == de
    hit = at > de or tie and "fanatical" not in faction(state, owner)["tags"]
    counter = (
        at < de or tie and "fanatical" not in faction(state, other)["tags"]
    )
    a["stealth"] = False
    if d:
        d["stealth"] = False
    inflicted = retaliation = 0
    if a["type"] == "saboteurs" and d:
        d["ability_blocked_until"] = state["space"]["factions"]["round"] + 1
    if hit:
        if r["damage"] == "special":
            require(op["damage"] == [], "Unused damage dice")
            if a["type"] in ("informers", "seductress"):
                for _, v in local(state, other, world):
                    v["stealth"] = False
            elif a["type"] == "treachery":
                require(d is not None, "Treachery requires an asset")
                d["owner"] = owner
                destroy(state, aa)
                faction(state, owner)["faccreds"] += 5
            elif a["type"] == "transport-lockdown":
                if other not in a["lock_targets"]:
                    a["lock_targets"].append(other)
            elif a["type"] == "lobbyists":
                raise ValueError(
                    "Lobbyists operate through permission reactions, not a damage attack"
                )
            else:
                raise ValueError("Unsupported special attack")
        else:
            amount = damage_dice(state, owner, op["damage"], r["damage"])
            if d and a["type"] == "hostile-takeover" and amount >= d["hp"]:
                inflicted = d["hp"] - 1
                d["hp"] = 1
                d["owner"] = owner
            elif defender == "base" or op["bypass"]:
                inflicted = base_damage(state, other, world, amount, owner)
            else:
                inflicted = hurt(state, defender, amount, owner, op["rescue"])
            if a["type"] in ("franchise", "blockade-fleet"):
                f = faction(state, other)
                att = faction(state, owner)
                flag = "loss:" + a["type"]
                if flag not in f["used"]:
                    loss = (
                        1
                        if a["type"] == "franchise"
                        else ships.ground.dice(
                            op["side_effect"].get("theft", []), 1, 4
                        )
                    )
                    banks = local(state, other, world, "bank")
                    selected = op["side_effect"].get("bank")
                    if selected:
                        require(selected in dict(banks), "No usable Bank")
                        used(f, "bank:" + selected)
                        loss = 0
                    loss = min(loss, f["faccreds"])
                    f["faccreds"] -= loss
                    att["faccreds"] += loss
                    f["used"].append(flag)
    else:
        require(op["damage"] == [], "Unused attack damage dice")
    if (
        counter
        and d
        and dr["counter"] is not None
        and not (d["type"] == "lawyers" and r["stat"] == "force")
    ):
        if dr["counter"] == "special":
            c = op["side_effect"].get("cracked")
            fields(c, "attack defense attack_tags defense_tags damage counter")
            aa_score = roll(
                state,
                owner,
                r["attack"],
                world,
                c["attack"],
                c["attack_tags"],
                False,
                a["type"],
                a["type"],
            )
            dd_score = roll(
                state,
                owner,
                r["defense"],
                world,
                c["defense"],
                c["defense_tags"],
                True,
                a["type"],
                a["type"],
            )
            require(
                r["damage"] != "special" and r["counter"] != "special",
                "Self-attack special effects need GM adjudication",
            )
            retaliation = (
                damage_dice(state, owner, c["damage"], r["damage"])
                if aa_score >= dd_score
                else 0
            ) + (
                damage_dice(state, owner, c["counter"], r["counter"])
                if aa_score <= dd_score and r["counter"]
                else 0
            )
        else:
            retaliation = damage_dice(
                state, other, op["counter"], dr["counter"]
            )
        hurt(state, aa, retaliation, other)
    else:
        require(op["counter"] == [], "Unused counterattack dice")
    if a["type"] == "zealots" and hit:
        hurt(
            state,
            aa,
            ships.ground.dice(op["side_effect"].get("zealot", []), 1, 4),
        )
    if d and d["type"] == "zealots" and counter:
        hurt(
            state,
            defender,
            ships.ground.dice(
                op["side_effect"].get("zealot_counter", []), 1, 4
            ),
        )
    return dict(
        attacker=aa,
        attack=at,
        defense=de,
        hit=hit,
        counter=counter,
        damage=inflicted,
        retaliation=retaliation,
        source=ships.reference(214),
    )


def action(state, owner, kind, ops):
    f = faction(state, owner)
    now = state["space"]["factions"]["round"]
    require(type(ops) is list, "Faction operations list required")
    results = []
    acted = set()
    ability_types = []
    if f["seizing"] is not None:
        require(
            kind in ("seize", "wait"), "Continue Seize Planet until resolved"
        )
    if kind == "wait":
        require(not ops, "Wait has no operations")
    elif kind == "attack":
        for op in ops:
            require(
                op["attacker"] not in acted,
                "Asset can attack only once per turn",
            )
            acted.add(op["attacker"])
            results.append(battle(state, owner, op))
    elif kind == "buy":
        require(len(ops) == 1, "Only one asset purchase per turn")
        p = ops[0]
        fields(p, "id type world permission")
        if not hooks.permission(state, owner, p["world"], p["type"]):
            return [dict(permission_withdrawn=True, world=p["world"])]
        results.append(
            dict(
                spent=add_asset(
                    state,
                    owner,
                    p["id"],
                    p["type"],
                    p["world"],
                    p["permission"],
                )
            )
        )
    elif kind == "sell":
        for p in ops:
            fields(p, "asset")
            key = p["asset"]
            require(
                key in units(state) and units(state)[key]["owner"] == owner,
                "Cannot sell another faction's asset",
            )
            f["faccreds"] += row(units(state)[key])["cost"] // 2
            erase(state, key)
    elif kind == "repair":
        for p in ops:
            fields(p, "asset blocks rounding")
            integer(p["blocks"], 1)
            if p["asset"] == "faction":
                require(
                    "faction" not in acted,
                    "Faction healing cannot be repeated within a turn",
                )
                acted.add("faction")
                require(p["blocks"] == 1, "Faction healing cannot be hurried")
                vals = list(f["ratings"].values())
                n = min(vals) + max(vals)
                require(
                    p["rounding"] in ("up", "down"),
                    "Explicit average rounding adjudication required",
                )
                heal = (n + int(p["rounding"] == "up")) // 2
                spend(f, 1)
                f["hp"] = min(maximum(f), f["hp"] + heal)
            else:
                key = p["asset"]
                require(
                    key not in acted
                    and key in units(state)
                    and units(state)[key]["owner"] == owner,
                    "Invalid/duplicate asset repair",
                )
                acted.add(key)
                a = units(state)[key]
                r = row(a)
                require(
                    r["rank"] <= f["ratings"][r["stat"]],
                    "Unsupported acquired asset cannot be repaired",
                )
                cost = p["blocks"] * (p["blocks"] + 1) // 2
                if r["kind"] in ("military", "special-forces") and local(
                    state, owner, a["world"], "medical-center"
                ):
                    cost = max(0, cost - 1)
                spend(f, cost)
                a["hp"] = min(
                    r["hp"], a["hp"] + p["blocks"] * f["ratings"][r["stat"]]
                )
                if a["protected_by"] and a["hp"] == r["hp"]:
                    a["protected_by"] = None
    elif kind == "refit":
        for p in ops:
            fields(p, "asset type permission")
            key = p["asset"]
            require(
                key not in acted
                and key in units(state)
                and units(state)[key]["owner"] == owner,
                "Invalid refit",
            )
            acted.add(key)
            a = units(state)[key]
            old = row(a)
            new = ships.DATA["assets"].get(p["type"])
            require(
                new and new["kind"] == old["kind"],
                "Refit must retain asset type",
            )
            quote(state, owner, a["world"], p["type"], p["permission"])
            spend(f, max(0, new["cost"] - old["cost"]))
            a["hp"] = max(1, new["hp"] - (old["hp"] - a["hp"]))
            a["type"] = p["type"]
            a["ready"] = now + 1
    elif kind == "expand":
        for p in ops:
            fields(p, "world hp contest")
            w = p["world"]
            integer(p["hp"], 1)
            require(
                w in state["space"]["worlds"] and p["hp"] <= maximum(f),
                "Invalid base capacity",
            )
            require(
                w in f["bases"] or local(state, owner, w),
                "Expansion needs a local asset",
            )
            old = f["bases"].get(w)
            require(
                not (w == f["homeworld"] and old and p["hp"] < old["max_hp"]),
                "Cannot shrink homeworld base",
            )
            spend(f, max(0, p["hp"] - (old["max_hp"] if old else 0)))
            f["bases"][w] = dict(
                hp=(
                    p["hp"]
                    if not old
                    else max(1, p["hp"] - (old["max_hp"] - old["hp"]))
                ),
                max_hp=p["hp"],
                ready=now + 1,
            )
            if not old:
                f["goal_progress"]["expansions"].append(w)
            # Every resident rival gets an explicit contest; their optional attack is supplied.
            rivals = {
                a["owner"]
                for a in units(state).values()
                if a["world"] == w and a["owner"] != owner and alive(state, a)
            } | {
                k
                for k, v in state["space"]["factions"]["factions"].items()
                if k != owner and w in v["bases"] and v["hp"] > 0
            }
            require(
                type(p["contest"]) is dict and set(p["contest"]) == rivals,
                "Expansion contests must cover every resident faction",
            )
            if rivals and w not in f["goal_progress"]["contested"]:
                f["goal_progress"]["contested"].append(w)
            for rival, test in p["contest"].items():
                fields(test, "actor rival retaliations")
                at = (
                    ships.ground.dice(
                        test["actor"],
                        1 + int(bool(local(state, owner, w, "surveyors"))),
                        10,
                    )
                    + f["ratings"]["cunning"]
                    if not local(state, owner, w, "surveyors")
                    else max(test["actor"]) + f["ratings"]["cunning"]
                )
                ships.ground.dice(
                    test["actor"],
                    1 + int(bool(local(state, owner, w, "surveyors"))),
                    10,
                )
                de = (
                    ships.ground.dice(test["rival"], 1, 10)
                    + faction(state, rival)["ratings"]["cunning"]
                )
                require(
                    not test["retaliations"] or de >= at,
                    "Rival failed influence contest",
                )
                for attack in test["retaliations"]:
                    results.append(battle(state, rival, attack))
    elif kind == "homeworld":
        require(len(ops) == 1, "One homeworld destination")
        fields(ops[0], "world")
        w = ops[0]["world"]
        require(
            w in f["bases"] and w != f["homeworld"],
            "New homeworld needs a base",
        )
        f["relocation"] = dict(
            origin=f["homeworld"],
            destination=w,
            remaining=sectors.distance(
                state["space"]["worlds"][w],
                state["space"]["worlds"][f["homeworld"]],
            ),
        )
    elif kind == "seize":
        require(len(ops) == 1, "Seize one world per continuing attempt")
        p = ops[0]
        fields(p, "world opposition attacks")
        w = p["world"]
        from .story import unique

        unique(p["opposition"])
        require(
            w in state["space"]["worlds"]
            and owner not in p["opposition"]
            and set(p["opposition"])
            <= set(state["space"]["factions"]["factions"]),
            "Invalid seizure opposition",
        )
        if f["seizing"] is None:
            f["seizing"] = dict(
                world=w, opposition=list(p["opposition"]), clear_at=None
            )
        require(
            f["seizing"]["world"] == w
            and f["seizing"]["opposition"] == p["opposition"],
            "Continue the same seizure",
        )
        for attack in p["attacks"]:
            require(
                attack["attacker"] not in acted
                and attack["attacker"] in units(state)
                and units(state)[attack["attacker"]]["world"] == w
                and attack["defender_faction"] in p["opposition"],
                "Invalid seizure attack",
            )
            acted.add(attack["attacker"])
            results.append(battle(state, owner, attack))
        own = local(state, owner, w)
        if not own:
            f["seizing"] = None
        else:
            resistance = any(
                v["owner"] in p["opposition"]
                and v["world"] == w
                and not v["stealth"]
                for v in units(state).values()
            )
            visible = any(not v["stealth"] for _, v in own)
            if resistance or not visible:
                f["seizing"]["clear_at"] = None
            elif f["seizing"]["clear_at"] is None:
                f["seizing"]["clear_at"] = now
            elif now - f["seizing"]["clear_at"] >= 3:
                if w not in f["governments"]:
                    f["governments"].append(w)
                if w not in f["goal_progress"]["seizures"]:
                    f["goal_progress"]["seizures"].append(w)
                for rival in p["opposition"]:
                    ff = faction(state, rival)
                    if w in ff["governments"]:
                        ff["governments"].remove(w)
                f["seizing"] = None
    elif kind == "teach":
        require(
            "preceptor-archive" in f["tags"] and len(ops) == 1,
            "Preceptor teaching requires one world",
        )
        p = ops[0]
        fields(p, "world die")
        require(
            p["world"] in state["space"]["worlds"], "Unknown teaching world"
        )
        spend(f, 2)
        if (
            ships.ground.dice([p["die"]], 1, 12) == 12
            and p["world"] not in f["trained_worlds"]
        ):
            f["trained_worlds"].append(p["world"])
    elif kind == "use":
        for p in ops:
            fields(p, "asset ability options")
            key = p["asset"]
            require(
                key not in acted and key in units(state),
                "Asset ability already used/unknown",
            )
            a = units(state)[key]
            require(
                a["owner"] == owner
                and alive(state, a)
                and a["ability_blocked_until"] <= now,
                "Asset ability unavailable",
            )
            acted.add(key)
            typ = a["type"]
            if typ not in ability_types:
                ability_types.append(typ)
            else:
                require(
                    ability_types[-1] == typ,
                    "Use all assets of one type before another type",
                )
            o = p["options"]
            ability = p["ability"]
            if ability in ("transport", "mercenary-move"):
                fields(o, "assets destination permission")
                require(
                    typ in TRANSPORT or "mercenary-group" in f["tags"],
                    "Asset has no transport ability",
                )
                limit, cost, allowed, maxcount = TRANSPORT.get(
                    typ, (1, 0, "self", 1)
                )
                if typ == "smugglers":
                    maxcount = 2
                if ability == "mercenary-move":
                    require(
                        "mercenary-group" in f["tags"],
                        "Mercenary Group tag required",
                    )
                    limit, cost, allowed, maxcount = 1, 0, "self", 1
                keys = o["assets"]
                require(
                    type(keys) is list
                    and len(keys) == len(set(keys))
                    and 1 <= len(keys) <= maxcount,
                    "Invalid transport selection",
                )
                destination = o["destination"]
                require(
                    destination in state["space"]["worlds"]
                    and sectors.distance(
                        state["space"]["worlds"][a["world"]],
                        state["space"]["worlds"][destination],
                    )
                    <= limit,
                    "Faction transport out of range",
                )
                for moved in keys:
                    require(
                        moved in units(state)
                        and units(state)[moved]["owner"] == owner
                        and alive(state, units(state)[moved]),
                        "Transport target unavailable",
                    )
                    if typ in (
                        "covert-shipping",
                        "covert-transit-net",
                        "extended-theater",
                        "deep-strike-landers",
                    ):
                        require(
                            sectors.distance(
                                state["space"]["worlds"][
                                    units(state)[moved]["world"]
                                ],
                                state["space"]["worlds"][a["world"]],
                            )
                            <= limit,
                            "Transport origin outside provider radius",
                        )
                    else:
                        require(
                            units(state)[moved]["world"] == a["world"],
                            "Transport target is remote",
                        )
                    v = units(state)[moved]
                    rr = row(v)
                    valid = (
                        allowed == "all"
                        or allowed == "self"
                        and moved == key
                        or allowed == "special-forces"
                        and (
                            rr["kind"] == "special-forces"
                            or typ == "smugglers"
                            and moved == key
                        )
                        or allowed == "non-starship"
                        and rr["kind"] != "starship"
                        or allowed == "non-force"
                        and rr["stat"] != "force"
                        or allowed == "troops"
                        and (
                            rr["kind"] in ("military", "special-forces")
                            or moved == key
                        )
                    )
                    require(valid, "Transport cannot carry this asset")
                    if not v["stealth"] and typ not in (
                        "deep-strike-landers",
                        "blockade-runners",
                        "space-marines",
                    ):
                        permitted(
                            state,
                            owner,
                            destination,
                            v["type"],
                            o["permission"],
                            True,
                        )
                allowed = all(
                    units(state)[moved]["stealth"]
                    or typ
                    in (
                        "deep-strike-landers",
                        "blockade-runners",
                        "space-marines",
                    )
                    or hooks.permission(
                        state,
                        owner,
                        destination,
                        units(state)[moved]["type"],
                        True,
                    )
                    for moved in keys
                )
                if not allowed:
                    results.append(dict(asset=key, permission_withdrawn=True))
                    continue
                if typ == "smugglers":
                    require(
                        len([k for k in keys if k != key]) <= 1,
                        "Smugglers carry at most one Special Forces asset",
                    )
                spend(f, cost * (1 if typ == "smugglers" else len(keys)))
                for moved in keys:
                    hooks.move(state, moved, destination, False)
            elif ability == "income":
                fields(o, "die" + (" ones" if "ones" in o else ""))
                require(
                    typ
                    in (
                        "harvesters",
                        "postech-industry",
                        "venture-capital",
                        "pretech-manufactory",
                    ),
                    "No income ability",
                )
                sides = (
                    8
                    if typ in ("venture-capital", "pretech-manufactory")
                    else 6
                )
                die = damage_dice(
                    state,
                    owner,
                    dict(dice=[o["die"]], ones=o.get("ones", [])),
                    "1d" + str(sides),
                )
                gain = (
                    int(die >= 3)
                    if typ == "harvesters"
                    else (
                        -1
                        if typ == "postech-industry" and die == 1
                        else (
                            1
                            if typ == "postech-industry" and die <= 4
                            else (
                                2
                                if typ == "postech-industry"
                                else (
                                    0
                                    if typ == "venture-capital" and die == 1
                                    else (
                                        1
                                        if typ == "venture-capital"
                                        and die <= 3
                                        else (
                                            2
                                            if typ == "venture-capital"
                                            and die <= 7
                                            else (
                                                3
                                                if typ == "venture-capital"
                                                else ships.rounded_up(die, 2)
                                            )
                                        )
                                    )
                                )
                            )
                        )
                    )
                )
                if (
                    typ == "venture-capital"
                    and die == 1
                    or gain < 0
                    and f["faccreds"] == 0
                ):
                    destroy(state, key)
                else:
                    f["faccreds"] += gain
                results.append(dict(asset=key, income=gain))
            elif ability == "broker":
                fields(o, "die")
                require(typ == "commodities-broker", "Wrong broker asset")
                f["discount"] = ships.ground.dice([o["die"]], 1, 8)
            elif ability == "monopoly":
                fields(o, "target sacrifice bank")
                require(typ == "monopoly", "Wrong monopoly asset")
                target = o["target"]
                ff = faction(state, target)
                candidates = [
                    k
                    for k, v in local(state, target, a["world"])
                    if not v["stealth"]
                ]
                require(
                    candidates, "Monopoly target has no visible local asset"
                )
                if o["bank"]:
                    require(
                        o["bank"]
                        in dict(local(state, target, a["world"], "bank")),
                        "Bank unavailable",
                    )
                    used(ff, "bank:" + o["bank"])
                elif ff["faccreds"]:
                    ff["faccreds"] -= 1
                    f["faccreds"] += 1
                else:
                    require(
                        o["sacrifice"] in candidates,
                        "Target chooses an asset to lose",
                    )
                    destroy(state, o["sacrifice"])
            elif ability == "sedition":
                fields(o, "target cost_die")
                require(typ == "seditionists", "Wrong sedition asset")
                target = o["target"]
                require(
                    target in units(state)
                    and units(state)[target]["world"] == a["world"]
                    and units(state)[target]["owner"] != owner,
                    "Sedition target unavailable",
                )
                spend(f, ships.ground.dice([o["cost_die"]], 1, 4))
                a["sedition_target"] = target
            elif ability == "pretech-purchase":
                fields(o, "id type permission")
                require(
                    typ == "pretech-logistics", "Pretech Logistics required"
                )
                used(f, "purchase")
                add_asset(
                    state,
                    owner,
                    o["id"],
                    o["type"],
                    a["world"],
                    o["permission"],
                    True,
                    True,
                )
            elif ability == "marketers":
                fields(o, "target attack defense attack_tags defense_tags pay")
                require(
                    typ == "marketers" and o["target"] in units(state),
                    "Marketers need a target asset",
                )
                target = units(state)[o["target"]]
                require(
                    target["owner"] != owner
                    and target["world"] == a["world"]
                    and (not target["stealth"] or owner in target["known_to"]),
                    "Unknown/remote marketer target",
                )
                at = roll(
                    state,
                    owner,
                    "cunning",
                    a["world"],
                    o["attack"],
                    o["attack_tags"],
                )
                de = roll(
                    state,
                    target["owner"],
                    "wealth",
                    a["world"],
                    o["defense"],
                    o["defense_tags"],
                    True,
                )
                if at > de:
                    price = row(target)["cost"] // 2
                    if o["pay"]:
                        spend(faction(state, target["owner"]), price)
                    else:
                        target["disabled_cost"] = price
            else:
                raise ValueError(
                    "Unsupported special asset activation; no generic fallback"
                )
    elif kind == "stealth":
        require(f["ratings"]["cunning"] >= 3, "Cunning3 required for Stealth")
        require(
            len(ops) == 1,
            "Stealth is the one purchased asset quality this turn",
        )
        for p in ops:
            fields(p, "asset")
            require(
                p["asset"] not in acted and p["asset"] in units(state),
                "Invalid Stealth target",
            )
            acted.add(p["asset"])
            a = units(state)[p["asset"]]
            require(
                a["owner"] == owner and row(a)["kind"] == "special-forces",
                "Stealth only applies to own Special Forces",
            )
            spend(f, 2)
            a["stealth"] = True
            a["known_to"] = []
    else:
        raise ValueError("Unsupported faction action")
    return results


def turn(state, p):
    fields(
        p,
        "type roster die_sides initiative plans"
        + (" reactions" if "reactions" in p else ""),
    )
    fs = state["space"]["factions"]
    require(type(p.get("reactions", {})) is dict, "Reaction map required")
    fs["_reactions"] = deepcopy(p.get("reactions", {}))
    roster = p["roster"]
    require(
        type(roster) is list
        and len(roster) == len(set(roster))
        and set(roster)
        == {k for k, v in fs["factions"].items() if v["hp"] > 0}
        and roster,
        "Roster must enumerate all living factions",
    )
    integer(p["die_sides"], len(roster))
    require(
        type(p["initiative"]) is list and p["initiative"],
        "Explicit initiative dice required",
    )
    ships.ground.dice(p["initiative"], len(p["initiative"]), p["die_sides"])
    require(
        all(v > len(roster) for v in p["initiative"][:-1])
        and p["initiative"][-1] <= len(roster),
        "Reroll initiative faces without a faction",
    )
    first = p["initiative"][-1] - 1
    order = roster[first:] + roster[:first]
    require(
        type(p["plans"]) is dict and set(p["plans"]) == set(roster),
        "Every faction needs an explicit plan",
    )
    fs["round"] += 1
    out = []
    initial = {k: v["owner"] for k, v in units(state).items()}
    for owner in order:
        f = faction(state, owner)
        if f["hp"] == 0:
            continue
        f["used"] = []
        f["activated_round"] = fs["round"]
        hooks.start(state, owner)
        plan = p["plans"][owner]
        fields(
            plan,
            "action operations upkeep_order upgrades goal abandon"
            + (
                " transit_before transit_after"
                if "transit_before" in plan or "transit_after" in plan
                else ""
            ),
        )
        require(type(plan["abandon"]) is bool, "Abandon flag required")
        income = (
            ships.rounded_up(f["ratings"]["wealth"], 2)
            + (f["ratings"]["force"] + f["ratings"]["cunning"]) // 4
        )
        income += len(
            [
                a
                for a in units(state).values()
                if a["owner"] == owner
                and a["type"] == "party-machine"
                and alive(state, a)
            ]
        )
        if not plan["abandon"]:
            f["faccreds"] += income
        own = {k for k, v in units(state).items() if v["owner"] == owner}
        require(
            type(plan["upkeep_order"]) is list
            and len(plan["upkeep_order"]) == len(set(plan["upkeep_order"]))
            and own <= set(plan["upkeep_order"])
            and all(
                k in own or initial.get(k) == owner
                for k in plan["upkeep_order"]
            ),
            "Upkeep priority must include every owned asset",
        )
        totals = {a: 0 for a in ATTRS}
        upkeep = 0
        lost = []
        for key in plan["upkeep_order"]:
            if key not in units(state) or units(state)[key]["owner"] != owner:
                continue
            a = units(state)[key]
            r = row(a)
            totals[r["stat"]] += 1
            cost = r["maintenance"] + int(
                totals[r["stat"]] > f["ratings"][r["stat"]]
            )
            if f["faccreds"] >= cost:
                spend(f, cost)
                upkeep += cost
                a["missed"] = 0
            else:
                a["missed"] += 1
                if a["missed"] >= 2:
                    lost.append(key)
                    erase(state, key)
        require(type(plan["upgrades"]) is list, "Upgrade list required")
        for attribute in plan["upgrades"]:
            require(
                attribute in ATTRS and f["ratings"][attribute] < 8,
                "Invalid faction improvement",
            )
            new = f["ratings"][attribute] + 1
            price = HP_VALUES[new] * 6
            require(f["xp6"] >= price, "Insufficient faction XP")
            f["xp6"] -= price
            oldmax = maximum(f)
            f["ratings"][attribute] = new
            f["peak"][attribute] = max(f["peak"][attribute], new)
            f["hp"] += maximum(f) - oldmax
            if f["homeworld"] in f["bases"]:
                base = f["bases"][f["homeworld"]]
                base["hp"] += maximum(f) - oldmax
                base["max_hp"] = maximum(f)
        if plan["abandon"]:
            require(
                f["goal"] is not None
                and plan["action"] == "wait"
                and not plan["operations"]
                and plan["goal"] is None,
                "Abandonment consumes the turn",
            )
            f["goal"] = None
            results = []
        else:
            if plan["goal"] is not None:
                require(f["goal"] is None, "Only one goal at a time")
                fields(plan["goal"], "kind target")
                require(
                    plan["goal"]["kind"]
                    in (
                        "military-conquest",
                        "commercial-expansion",
                        "intelligence-coup",
                        "blood-the-enemy",
                        "peaceable-kingdom",
                        "invincible-valor",
                        "expand-influence",
                        "destroy-the-foe",
                        "planetary-seizure",
                        "inside-enemy-territory",
                        "wealth-of-worlds",
                    ),
                    "Unsupported automatic faction goal",
                )
                g = plan["goal"]["kind"]
                check_goal(state, owner, g, plan["goal"]["target"])
                if g == "wealth-of-worlds":
                    require(
                        f["ratings"]["wealth"] > f["last_wealth_goal"],
                        "Raise Wealth before repeating Wealth of Worlds",
                    )
                    spend(f, 4 * f["ratings"]["wealth"])
                    f["last_wealth_goal"] = f["ratings"]["wealth"]
                excluded = [
                    k
                    for k, v in units(state).items()
                    if v["owner"] == owner
                    and v["stealth"]
                    and any(
                        k != owner and v["world"] in other["governments"]
                        for k, other in fs["factions"].items()
                    )
                ]
                difficulty = 6
                if g == "planetary-seizure":
                    require(
                        plan["goal"]["target"] in state["space"]["worlds"],
                        "Unknown seizure-goal world",
                    )
                    rulers = [
                        v
                        for k, v in fs["factions"].items()
                        if k != owner
                        and plan["goal"]["target"] in v["governments"]
                    ]
                    require(
                        len(rulers) <= 1,
                        "Choose a single governing faction before a planetary goal",
                    )
                    if rulers:
                        difficulty = sum(rulers[0]["ratings"].values())
                f["goal"] = dict(
                    plan["goal"],
                    started=fs["round"],
                    ratings=deepcopy(f["ratings"]),
                    excluded=excluded,
                    difficulty6=difficulty,
                )
                f["goal_progress"] = dict(
                    kills=[],
                    damage=0,
                    quiet=0,
                    expansions=[],
                    seizures=[],
                    contested=[],
                )
            if f["relocation"]:
                require(
                    plan["action"] == "wait" and not plan["operations"],
                    "Homeworld transfer consumes these turns",
                )
                f["relocation"]["remaining"] -= 1
                if f["relocation"]["remaining"] <= 0:
                    move = f["relocation"]
                    old = f["bases"].get(move["origin"])
                    new = f["bases"][move["destination"]]
                    if old:
                        f["bases"][move["origin"]] = deepcopy(new)
                    f["bases"][move["destination"]] = dict(
                        hp=maximum(f), max_hp=maximum(f), ready=fs["round"]
                    )
                    f["homeworld"] = move["destination"]
                    f["relocation"] = None
                    if "deep-rooted" in f["tags"]:
                        f["tags"].remove("deep-rooted")
                results = []
            else:
                hooks.transit_web(state, owner, plan.get("transit_before", []))
                results = action(
                    state, owner, plan["action"], plan["operations"]
                )
                hooks.transit_web(state, owner, plan.get("transit_after", []))
            f["goal_progress"]["quiet"] = (
                0
                if plan["action"] in ("attack", "seize")
                else f["goal_progress"]["quiet"] + 1
            )
            goal = f["goal"]
            if goal:
                gp = f["goal_progress"]
                g = goal["kind"]
                gain = 0
                stat = {
                    "military-conquest": "force",
                    "commercial-expansion": "wealth",
                    "intelligence-coup": "cunning",
                }.get(g)
                if (
                    stat
                    and len([k for k in gp["kills"] if k["stat"] == stat])
                    >= goal["ratings"][stat]
                ):
                    gain = goal["ratings"][stat] * 3
                elif g == "blood-the-enemy" and gp["damage"] >= sum(
                    goal["ratings"].values()
                ):
                    gain = 12
                elif g == "peaceable-kingdom" and gp["quiet"] >= 4:
                    gain = 6
                elif g == "invincible-valor" and any(
                    k["stat"] == "force"
                    and k["rank"] > goal["ratings"]["force"]
                    for k in gp["kills"]
                ):
                    gain = 12
                elif g == "expand-influence" and gp["expansions"]:
                    gain = 6 + 6 * int(
                        bool(set(gp["expansions"]) & set(gp["contested"]))
                    )
                elif (
                    g == "destroy-the-foe"
                    and goal["target"] in fs["factions"]
                    and faction(state, goal["target"])["hp"] == 0
                ):
                    gain = 6 + 2 * sum(
                        faction(state, goal["target"])["ratings"].values()
                    )
                elif (
                    g == "planetary-seizure"
                    and goal["target"] in gp["seizures"]
                ):
                    gain = goal["difficulty6"]
                elif g == "wealth-of-worlds":
                    gain = 12
                elif g == "inside-enemy-territory":
                    enemy_worlds = {
                        w
                        for k, ff in fs["factions"].items()
                        if k != owner
                        for w in ff["governments"]
                    }
                    if (
                        len(
                            [
                                k
                                for k, v in units(state).items()
                                if v["owner"] == owner
                                and v["stealth"]
                                and v["world"] in enemy_worlds
                                and k not in goal["excluded"]
                            ]
                        )
                        >= goal["ratings"]["cunning"]
                    ):
                        gain = 12
                if gain:
                    if (
                        g == "peaceable-kingdom"
                        and "exchange-consulate" in f["tags"]
                    ):
                        die = hooks.input_for(state, "exchange:" + owner, True)
                        if ships.ground.dice([die], 1, 6) >= 4:
                            gain += 6
                    f["xp6"] += gain
                    f["goal"] = None
        out.append(
            dict(
                faction=owner,
                income=0 if plan["abandon"] else income,
                upkeep=upkeep,
                lost=lost,
                action=plan["action"],
                results=results,
                faccreds=f["faccreds"],
                xp6=f["xp6"],
            )
        )
    require(not fs.pop("_reactions"), "Unused faction reaction inputs")
    fs["history"].append(
        dict(round=fs["round"], order=list(order), results=deepcopy(out))
    )
    return dict(
        round=fs["round"],
        order=order,
        factions=out,
        source=ships.reference(213),
    )


def check_goal(state, owner, kind, target):
    require(kind in GOALS, "Unknown faction goal")
    if kind == "planetary-seizure":
        require(
            type(target) is str and target in state["space"]["worlds"],
            "Unknown seizure-goal world",
        )
    elif kind == "destroy-the-foe":
        require(
            type(target) is str
            and target in state["space"]["factions"]["factions"]
            and target != owner,
            "Faction goal requires a rival",
        )
    else:
        require(target is None, "Unused faction goal target")


def validate(state):
    from .story import identifier, unique

    fs = state["space"]["factions"]
    fields(fs, "round factions assets history")
    integer(fs["round"])
    require(
        type(fs["factions"]) is dict
        and type(fs["assets"]) is dict
        and type(fs["history"]) is list,
        "Faction collections required",
    )
    for key, f in fs["factions"].items():
        identifier(key)
        fields(
            f,
            "name ratings peak hp faccreds xp6 homeworld tags governments bases goal goal_progress used trained_worlds discount relocation seizing last_wealth_goal activated_round permission_blocked",
        )
        string(f["name"])
        for values in (f["ratings"], f["peak"]):
            fields(values, "force cunning wealth")
            for n in values.values():
                integer(n, 1)
                require(n <= 8, "Faction rating exceeds8")
        require(
            all(f["peak"][a] >= f["ratings"][a] for a in ATTRS),
            "Peak rating mismatch",
        )
        for field in (
            "hp",
            "faccreds",
            "xp6",
            "discount",
            "last_wealth_goal",
            "activated_round",
        ):
            integer(f[field])
        require(f["hp"] <= maximum(f), "Faction HP exceeds maximum")
        for field in ("tags", "governments", "used", "trained_worlds"):
            unique(f[field])
        require(
            set(f["tags"]) <= TAGS
            and len(f["tags"]) <= 2
            and f["homeworld"] in state["space"]["worlds"]
            and set(f["governments"] + f["trained_worlds"])
            <= set(state["space"]["worlds"]),
            "Invalid faction tags/worlds",
        )
        require(type(f["bases"]) is dict, "Base map required")
        require(
            type(f["permission_blocked"]) is dict
            and set(f["permission_blocked"]) <= set(state["space"]["worlds"]),
            "Invalid blocked government permissions",
        )
        for due in f["permission_blocked"].values():
            integer(due)
        for world, base in f["bases"].items():
            fields(base, "hp max_hp ready")
            require(world in state["space"]["worlds"], "Unknown base world")
            integer(base["hp"], 1)
            integer(base["max_hp"], 1)
            integer(base["ready"])
            require(
                base["hp"] <= base["max_hp"] <= maximum(f),
                "Base HP bounds invalid",
            )
        fields(
            f["goal_progress"],
            "kills damage quiet expansions seizures contested",
        )
        for field in ("damage", "quiet"):
            integer(f["goal_progress"][field])
        require(
            type(f["goal_progress"]["kills"]) is list, "Kill record required"
        )
        for kill in f["goal_progress"]["kills"]:
            fields(kill, "id stat rank")
            string(kill["id"])
            require(kill["stat"] in ATTRS, "Invalid kill stat")
            integer(kill["rank"], 1)
        for field in ("expansions", "seizures", "contested"):
            unique(f["goal_progress"][field])
            require(
                set(f["goal_progress"][field])
                <= set(state["space"]["worlds"]),
                "Unknown goal world",
            )
        if f["goal"] is not None:
            fields(
                f["goal"], "kind target started ratings excluded difficulty6"
            )
            string(f["goal"]["kind"])
            integer(f["goal"]["started"])
            fields(f["goal"]["ratings"], "force cunning wealth")
            unique(f["goal"]["excluded"])
            integer(f["goal"]["difficulty6"], 1)
            check_goal(state, key, f["goal"]["kind"], f["goal"]["target"])
            require(f["goal"]["started"] <= fs["round"], "Future faction goal")
            for n in f["goal"]["ratings"].values():
                integer(n, 1)
                require(n <= 8, "Invalid goal snapshot")
        if f["relocation"] is not None:
            fields(f["relocation"], "origin destination remaining")
            integer(f["relocation"]["remaining"], 1)
            require(
                f["relocation"]["origin"] in state["space"]["worlds"]
                and f["relocation"]["destination"] in f["bases"],
                "Invalid homeworld transfer",
            )
        if f["seizing"] is not None:
            fields(f["seizing"], "world opposition clear_at")
            unique(f["seizing"]["opposition"])
            require(
                f["seizing"]["world"] in state["space"]["worlds"]
                and set(f["seizing"]["opposition"]) <= set(fs["factions"]),
                "Invalid seizure state",
            )
            if f["seizing"]["clear_at"] is not None:
                integer(f["seizing"]["clear_at"])
    for key, a in fs["assets"].items():
        identifier(key)
        fields(
            a,
            "type owner world hp ready missed stealth known_to ability_blocked_until sedition_target protected_by disabled_cost lock_targets transit",
        )
        require(
            a["type"] in ships.DATA["assets"]
            and a["owner"] in fs["factions"]
            and a["world"] in state["space"]["worlds"],
            "Unknown asset owner/type/world",
        )
        for field in (
            "hp",
            "ready",
            "missed",
            "ability_blocked_until",
            "disabled_cost",
        ):
            integer(a[field])
        require(
            a["hp"] <= row(a)["hp"]
            and a["missed"] <= 1
            and type(a["stealth"]) is bool,
            "Invalid asset condition",
        )
        unique(a["known_to"])
        unique(a["lock_targets"])
        require(
            set(a["lock_targets"]) <= set(fs["factions"]),
            "Unknown transport restriction target",
        )
        if a["transit"] is not None:
            fields(a["transit"], "destination arrives")
            integer(a["transit"]["arrives"])
            require(
                a["transit"]["destination"] in state["space"]["worlds"]
                and a["transit"]["arrives"]
                > faction(state, a["owner"])["activated_round"],
                "Invalid asset transit",
            )
        require(
            set(a["known_to"]) <= set(fs["factions"]), "Unknown asset observer"
        )
        for field in ("sedition_target", "protected_by"):
            require(
                a[field] is None or a[field] in fs["assets"],
                "Dangling asset dependency",
            )
        if a["protected_by"] is not None:
            require(
                fs["assets"][a["protected_by"]]["type"] == "boltholes",
                "Invalid protection source",
            )
    for index, record in enumerate(fs["history"], 1):
        fields(record, "round order results")
        require(
            type(record["round"]) is int and record["round"] == index,
            "Faction history sequence mismatch",
        )
        unique(record["order"])
        require(
            set(record["order"]) <= set(fs["factions"]),
            "Unknown historic faction",
        )
        ships.play.json_tree(record["results"])
    require(len(fs["history"]) == fs["round"], "Missing faction turn history")
