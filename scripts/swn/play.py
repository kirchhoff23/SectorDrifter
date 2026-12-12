"""Canonical ground-play runtime; explicit rules, time, dice and retry IDs."""

import re
from copy import deepcopy
from pathlib import Path

from . import ground, storage
from .characters import (
    DATA,
    SKILLS,
    derive,
    exact_equal,
    require,
    update_character,
)
from .state import fields, integer, string

# RFE pp.65,67,68. Values are original mechanical encodings.
WEAPONS = {
    "unarmed": (1, 2, 0, 0, 0, 0, False, 0, False),
    "small-primitive": (1, 4, 0, 1, 15, 0, False, 0, False),
    "medium-primitive": (1, 6, 1, 2, 13, 0, False, 0, False),
    "large-primitive": (1, 8, 1, 2, 15, 0, False, 0, True),
    "small-advanced": (1, 6, 0, 1, 15, 4, False, 0, False),
    "medium-advanced": (1, 8, 1, 2, 13, 4, False, 0, False),
    "large-advanced": (1, 10, 1, 2, 15, 4, False, 0, True),
    "stun-baton": (1, 8, 0, 1, 15, 4, False, 0, False),
    "revolver": (1, 8, 0, 0, 0, 2, True, 6, False),
    "rifle": (1, 10, 2, 0, 0, 2, True, 6, True),
    "combat-rifle": (1, 12, 0, 0, 0, 3, True, 30, True),
    "laser-pistol": (1, 6, 0, 0, 0, 4, True, 10, False),
    "laser-rifle": (1, 10, 0, 0, 0, 4, True, 20, True),
}
RANGES = {
    "revolver": (30, 100),
    "rifle": (200, 400),
    "combat-rifle": (100, 300),
    "laser-pistol": (100, 300),
    "laser-rifle": (300, 500),
}
CONDITIONS = (
    "healthy",
    "dying",
    "stabilized",
    "fragile",
    "incapacitated",
    "dead",
)


def empty():
    return dict(
        actors={},
        scene=0,
        combat=False,
        order=[],
        cursor=0,
        round=0,
        distances={},
        engaged=[],
        effects={},
        oracles={},
    )


def meta():
    return dict(
        npc=None,
        condition="healthy",
        down_at=None,
        recover_at=None,
        care_days=0,
        care_tl=0,
        strain=0,
        commitments={},
        ammo={},
        loose_rounds=0,
        used_scene=[],
        used_day=[],
        main=False,
        move=False,
        defense=False,
        withdrawn=False,
        shield_round=-1,
        teleport_round=-1,
        attacked=[],
        surprised=False,
        wielded=None,
        melee_hit_round=-1,
        melee_hitter=None,
        medical_death_at=None,
    )


def pc(state, key):
    return state["characters"].get(key)


def actor(state, key):
    require(
        type(key) is str and key in state["ground"]["actors"],
        "Unknown ground actor",
    )
    return state["ground"]["actors"][key]


def hp(state, key):
    a = actor(state, key)
    return pc(state, key)["hp"] if pc(state, key) else a["npc"]["hp"]


def maximum(state, key):
    return (
        pc(state, key)["record"]["max_hp"]
        if pc(state, key)
        else actor(state, key)["npc"]["max_hp"]
    )


def set_hp(state, key, value):
    require(
        type(value) is int and 0 <= value <= maximum(state, key),
        "Invalid HP change",
    )
    if pc(state, key):
        state["characters"][key]["hp"] = value
    else:
        actor(state, key)["npc"]["hp"] = value


def focus(state, key, name, skill=None):
    if not pc(state, key):
        return 0
    foci = pc(state, key)["record"]["foci"]
    return foci.get(
        name + (":" + skill if name == "specialist" else ""), {}
    ).get("level", 0)


def skill(state, key, name):
    if pc(state, key):
        return pc(state, key)["record"]["skills"].get(name, -1)
    if name not in SKILLS:
        return -1
    n = actor(state, key)["npc"]
    return n["skill"] if name in n["skills"] else 0


def mod(state, key, name):
    return (
        pc(state, key)["record"]["derived"]["modifiers"][name]
        if pc(state, key)
        else 0
    )


def class_is(state, key, name):
    return bool(pc(state, key) and pc(state, key)["record"]["class"] == name)


def require_active(state, key):
    require(
        actor(state, key)["condition"] in ("healthy", "fragile")
        and hp(state, key) > 0,
        "Actor cannot act",
    )


def action(state, key, kind="main", instant=False):
    require_active(state, key)
    g = state["ground"]
    if not g["combat"]:
        return
    require(key in g["order"], "Actor not in encounter")
    if not instant:
        require(g["order"][g["cursor"]] == key, "Not actor's turn")
        require(
            not actor(state, key)["surprised"],
            "Surprised actor has only Instant actions",
        )
    if kind in ("main", "move"):
        require(not actor(state, key)[kind], "Action already spent")
        actor(state, key)[kind] = True


def use(state, key, name, day=False):
    bucket = actor(state, key)["used_day" if day else "used_scene"]
    require(name not in bucket, "Ability already used")
    bucket.append(name)


def consume(state, key, item, quantity=1):
    require(
        pc(state, key) is not None,
        "NPC supply consumption needs a player inventory",
    )
    state["characters"][key] = update_character(
        pc(state, key), dict(type="consume", item=item, quantity=quantity)
    )


def pair(a, b):
    return "|".join(sorted([a, b]))


def distance(state, a, b):
    if a == b:
        return 0
    key = pair(a, b)
    require(
        key in state["ground"]["distances"], "Unspecified fictional distance"
    )
    return state["ground"]["distances"][key]


def adjacent(state, a, b):
    return pair(a, b) in state["ground"]["engaged"]


def weapon(state, key, item):
    if item == "telekinetic-weapon":
        require(
            key + ":telekinetic-armory" in state["ground"]["effects"],
            "Telekinetic Armory is not active",
        )
        return WEAPONS[
            state["ground"]["effects"][key + ":telekinetic-armory"]["weapon"]
        ]
    require(item in WEAPONS, "Unsupported personal weapon")
    if pc(state, key):
        if item != "unarmed":
            entries = [
                e
                for e in pc(state, key)["record"]["inventory"]
                if e["item"] == item and e["location"] == "readied"
            ]
            require(
                len(entries) == 1 and entries[0]["quantity"] == 1,
                "Exactly one matching Readied weapon required",
            )
    else:
        require(
            actor(state, key)["npc"]["weapon"] == item,
            "NPC does not possess this weapon",
        )
    return WEAPONS[item]


def armor(state, key, ignore_primitive=False):
    if not pc(state, key):
        n = actor(state, key)["npc"]
        shield = n["shield"] and not ignore_primitive
        ac = 10 if ignore_primitive and n["armor"] == "primitive" else n["ac"]
        return max(13, ac + 1) if shield else ac, n["armor"], shield
    record = deepcopy(pc(state, key)["record"])
    entries = record["inventory"]
    worn = [
        e["item"]
        for e in entries
        if e["location"] == "readied"
        and DATA["equipment"][e["item"]]["kind"] == "armor"
    ]
    shield = any(
        e["location"] == "readied"
        and DATA["equipment"][e["item"]]["kind"] == "shield"
        for e in entries
    )
    kind = (
        "primitive"
        if worn
        and worn[0] in ("hide-armor", "primitive-cuirass", "full-plate")
        else "modern"
    )
    if ignore_primitive:
        record["inventory"] = [
            e
            for e in entries
            if e["item"]
            not in (
                "hide-armor",
                "primitive-cuirass",
                "full-plate",
                "primitive-shield",
            )
        ]
        shield = False
    ac = derive(record)["armor_class"]
    if focus(state, key, "ironhide") >= 2:
        kind = "powered"
    if key + ":telekinetic-armory" in state["ground"]["effects"]:
        ac = max(
            ac,
            15
            + skill(state, key, "telekinesis")
            + mod(state, key, "dex")
            + int(shield),
        )
        if kind != "powered":
            kind = "modern"
    return ac, kind, shield


def injure(state, key, amount, lethal=True):
    integer(amount)
    a = actor(state, key)
    if not amount or a["condition"] == "dead":
        return
    if a["condition"] in ("dying", "stabilized", "fragile"):
        a["condition"] = "dead"
        set_hp(state, key, 0)
        a["down_at"] = a["recover_at"] = None
        a["medical_death_at"] = None
        return
    set_hp(state, key, max(0, hp(state, key) - amount))
    if hp(state, key):
        return
    if focus(state, key, "die-hard") >= 2 and "die-hard" not in a["used_day"]:
        use(state, key, "die-hard", True)
        set_hp(state, key, 1)
        return
    if not lethal:
        a.update(condition="incapacitated", recover_at=state["clock"] + 600)
    elif focus(state, key, "die-hard"):
        a.update(condition="stabilized", recover_at=state["clock"] + 600)
    else:
        a.update(condition="dying", down_at=state["clock"])


def tick(state, seconds):
    integer(seconds)
    if state["schema_version"] in (4, 5):
        from .story import advance_time

        advance_time(state, seconds)
        return
    _tick_ground(state, seconds)


def _tick_ground(state, seconds):
    """Apply existing injury deadlines; schema-4 scheduler calls this in order."""
    state["clock"] += seconds
    for key, a in state["ground"]["actors"].items():
        if (
            a["medical_death_at"] is not None
            and state["clock"] >= a["medical_death_at"]
        ):
            a.update(
                condition="dead",
                medical_death_at=None,
                down_at=None,
                recover_at=None,
            )
            set_hp(state, key, 0)
        if (
            a["condition"] == "dying"
            and state["clock"] - a["down_at"] >= 36
            and key not in state.get("space", {}).get("critical", {})
        ):
            a.update(condition="dead", down_at=None)
        if (
            a["condition"] in ("incapacitated", "stabilized")
            and state["clock"] >= a["recover_at"]
        ):
            a.update(
                condition=(
                    "healthy"
                    if a["condition"] == "incapacitated"
                    else "fragile"
                ),
                recover_at=None,
                down_at=None,
            )
            set_hp(state, key, 1)


def heal(state, key, amount, advanced=False):
    integer(amount)
    a = actor(state, key)
    require(a["condition"] != "dead", "Dead actors cannot be healed")
    if a["condition"] in ("dying", "stabilized", "fragile"):
        require(
            advanced,
            "Fragile/mortal injuries require advanced healing or medical recovery",
        )
    if amount:
        set_hp(state, key, min(maximum(state, key), hp(state, key) + amount))
        a.update(
            condition="healthy",
            down_at=None,
            recover_at=None,
            care_days=0,
            medical_death_at=None,
        )


def validate_request(req):
    fields(req, "expected_revision at actor operation payload")
    integer(req["expected_revision"])
    integer(req["at"])
    string(req["actor"])
    require(req["operation"] == "ground", "Wrong command boundary")
    require(
        type(req["payload"]) is dict
        and type(req["payload"].get("type")) is str,
        "Ground action required",
    )
    # Full contextual validation happens before mutation on a copy.
    require(req["payload"]["type"] in HANDLERS, "Unsupported ground action")
    json_tree(req["payload"])
    payload = req["payload"]
    shapes = {
        "enable": "type",
        "scene": "type npcs distances engaged initiative tie_order surprised",
        "finish": "type",
        "end_turn": "type",
        "reload": "type weapon",
        "defend": "type",
        "withdraw": "type",
        "wield": "type weapon",
        "attack": "type target weapon die damage_dice burst cover prepared luck defender_luck nonlethal miss_die",
        "move": "type meters distances engaged terrain second_move",
        "gear": "type index location bundled",
        "check": "type skill attribute target purpose dice replacements reroll reroll_replacements",
        "stabilize": "type target tools dice reroll replacements reroll_replacements",
        "wait": "type seconds",
        "rest": "type actors days adequate care physical_dice extra_weeks",
        "save": "type category die psychic",
        "power": "type ability target dice options",
        "character": "type action",
        "aid": "type target skill method check",
        "opposed": "type opponent own other tie_winner",
    }
    fields(payload, shapes[payload["type"]])
    for field in (
        "dice",
        "replacements",
        "reroll",
        "reroll_replacements",
        "damage_dice",
    ):
        if field in payload:
            require(
                type(payload[field]) is list, "Explicit dice list required"
            )
            for value in payload[field]:
                integer(value, 1)
                require(
                    value <= (12 if field == "damage_dice" else 6),
                    "Die outside range",
                )
    if "die" in payload:
        ground.dice([payload["die"]], 1, 20)
    for field in (
        "burst",
        "prepared",
        "luck",
        "defender_luck",
        "nonlethal",
        "bundled",
        "adequate",
        "psychic",
        "second_move",
    ):
        if field in payload:
            ground.boolean(payload[field])
    for field in ("meters", "seconds", "index", "days"):
        if field in payload:
            integer(payload[field])


def json_tree(value):
    require(
        type(value) in (dict, list, str, int, bool, type(None)),
        "Noncanonical JSON value",
    )
    if type(value) is dict:
        for key, item in value.items():
            string(key)
            json_tree(item)
    if type(value) is list:
        for item in value:
            json_tree(item)


def validate_play(state):
    from .state import validate

    fields(
        state,
        "schema_version ruleset_id ruleset_version campaign_id revision characters world npcs relationships clock events gm next_decision commands ground",
    )
    base = deepcopy(state)
    g = base.pop("ground")
    base["schema_version"] = 2
    require(type(state["commands"]) is dict, "Command ledger must be indexed")
    for receipt in state["commands"].values():
        fields(receipt, "request result")
        require(type(receipt["request"]) is dict, "Invalid command request")
    base["commands"] = {
        key: receipt
        for key, receipt in state["commands"].items()
        if receipt.get("request", {}).get("operation") != "ground"
    }
    validate(base)
    fields(
        g,
        "actors scene combat order cursor round distances engaged effects oracles",
    )
    for key in ("scene", "cursor", "round"):
        integer(g[key])
    ground.boolean(g["combat"])
    require(type(g["actors"]) is dict, "Actors must be indexed")
    require(
        set(state["characters"]) <= set(g["actors"]),
        "Every character needs runtime state",
    )
    for key, a in g["actors"].items():
        require(
            type(key) is str
            and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", key),
            "Portable actor ID required",
        )
        fields(a, " ".join(meta()))
        if key in state["characters"]:
            require(a["npc"] is None, "Duplicated character HP authority")
        else:
            n = a["npc"]
            fields(
                n,
                "name hp max_hp ac attack skill skills weapon armor shield saves reloads hit_dice constitution",
            )
            string(n["name"])
            for f in ("hp", "max_hp", "ac"):
                integer(n[f])
            integer(n["reloads"])
            integer(n["hit_dice"], 1)
            integer(n["constitution"], 3)
            require(n["constitution"] <= 18, "Unsupported NPC Constitution")
            require(
                type(n["skills"]) is list
                and all(s in SKILLS for s in n["skills"]),
                "NPC role skill list required",
            )
            for f in ("attack", "skill"):
                ground.signed(n[f])
            require(
                n["hp"] <= n["max_hp"] and n["max_hp"] > 0, "Invalid NPC HP"
            )
            require(
                n["weapon"] in WEAPONS
                and n["armor"] in ("primitive", "modern", "powered"),
                "Unsupported NPC equipment",
            )
            ground.boolean(n["shield"])
            fields(n["saves"], "physical evasion mental")
            for value in n["saves"].values():
                integer(value)
        require(a["condition"] in CONDITIONS, "Unknown injury condition")
        for f in ("down_at", "recover_at"):
            if a[f] is not None:
                integer(a[f])
        require(
            (a["down_at"] is not None) == (a["condition"] == "dying"),
            "Invalid injury timer",
        )
        require(
            (a["recover_at"] is not None)
            == (a["condition"] in ("incapacitated", "stabilized")),
            "Invalid recovery timer",
        )
        if a["down_at"] is not None:
            require(
                0 <= state["clock"] - a["down_at"] < 36,
                "Unprocessed mortality deadline",
            )
        if a["recover_at"] is not None:
            require(
                a["recover_at"] > state["clock"],
                "Unprocessed recovery deadline",
            )
        require(
            (hp(state, key) > 0) == (a["condition"] in ("healthy", "fragile")),
            "HP/condition mismatch",
        )
        integer(a["care_days"], -28)
        require(
            type(a["care_tl"]) is int and a["care_tl"] in (0, 2, 3, 4),
            "Invalid care history",
        )
        if a["medical_death_at"] is not None:
            integer(a["medical_death_at"])
            require(
                a["condition"] == "fragile"
                and a["medical_death_at"] > state["clock"],
                "Invalid terminal recovery timer",
            )
        integer(a["loose_rounds"])
        integer(a["strain"])
        con = (
            state["characters"][key]["record"]["attributes"]["con"]
            if key in state["characters"]
            else a["npc"]["constitution"]
        )
        require(a["strain"] <= con, "Excess Strain")
        for f in ("main", "move", "defense", "withdrawn", "surprised"):
            ground.boolean(a[f])
        for f in ("shield_round", "teleport_round"):
            integer(a[f], -1)
        integer(a["melee_hit_round"], -1)
        require(
            a["wielded"] is None
            or a["wielded"] in WEAPONS
            or a["wielded"] == "telekinetic-weapon",
            "Invalid wielded weapon",
        )
        require(
            a["melee_hitter"] is None or a["melee_hitter"] in g["actors"],
            "Unknown melee hitter",
        )
        for f in ("used_scene", "used_day", "attacked"):
            require(
                type(a[f]) is list
                and all(type(v) is str for v in a[f])
                and len(a[f]) == len(set(a[f])),
                "Invalid use history",
            )
        require(
            type(a["ammo"]) is dict and type(a["commitments"]) is dict,
            "Invalid runtime resources",
        )
        for item, value in a["ammo"].items():
            require(item in WEAPONS and WEAPONS[item][6], "Unknown magazine")
            integer(value)
            require(value <= WEAPONS[item][7], "Magazine over capacity")
        maxeff = (
            state["characters"][key]["record"]["derived"]["effort"]
            if key in state["characters"]
            else 0
        )
        require(len(a["commitments"]) <= maxeff, "Overcommitted Effort")
        for entry, duration in a["commitments"].items():
            string(entry)
            require(
                duration in ("ongoing", "scene", "day"),
                "Unknown Effort duration",
            )
    require(
        type(g["order"]) is list
        and len(g["order"]) == len(set(g["order"]))
        and all(key in g["actors"] for key in g["order"]),
        "Invalid initiative",
    )
    require(
        not g["combat"]
        or (g["order"] and g["cursor"] < len(g["order"]) and g["round"] >= 1),
        "Invalid active turn",
    )
    require(
        type(g["distances"]) is dict and type(g["engaged"]) is list,
        "Invalid geometry",
    )
    for key, value in g["distances"].items():
        require(
            type(key) is str
            and len(key.split("|")) == 2
            and all(k in g["actors"] for k in key.split("|"))
            and pair(*key.split("|")) == key
            and len(set(key.split("|"))) == 2,
            "Invalid distance pair",
        )
        integer(value)
    require(
        len(g["engaged"]) == len(set(g["engaged"]))
        and all(p in g["distances"] for p in g["engaged"]),
        "Invalid engagement",
    )
    json_tree(g["effects"])
    json_tree(g["oracles"])
    require(
        type(g["effects"]) is dict and type(g["oracles"]) is dict,
        "Effects and Oracle history must be objects",
    )
    for name, effect in g["effects"].items():
        require(
            type(effect) is dict
            and {"owner", "ability", "duration"} <= set(effect)
            and set(effect)
            <= {
                "owner",
                "ability",
                "duration",
                "weapon",
                "object",
                "target",
                "skill",
            },
            "Invalid effect record",
        )
        require(
            effect["owner"] in g["actors"]
            and effect["duration"] in ("scene", "ongoing", "day"),
            "Invalid effect owner/duration",
        )
        require(
            effect["ability"]
            in (
                "pressure-field",
                "spatial-awareness",
                "kinetic-transversal",
                "telekinetic-armory",
                "telekinetic-manipulation",
                "telepathic-contact",
                "aid",
            ),
            "Unknown runtime effect",
        )
        ability = effect["ability"]
        extra = {
            "telekinetic-armory": " weapon",
            "telekinetic-manipulation": " object",
            "telepathic-contact": " target",
            "aid": " target skill",
        }.get(ability, "")
        fields(effect, "owner ability duration" + extra)
        if ability in (
            "pressure-field",
            "spatial-awareness",
            "kinetic-transversal",
            "telekinetic-armory",
        ):
            require(
                pc(state, effect["owner"])
                and ability
                in pc(state, effect["owner"])["record"]["techniques"]
                and effect["duration"] == "ongoing",
                "Unknown ongoing technique or duration",
            )
        else:
            require(
                effect["duration"] == "scene", "Invalid scene effect duration"
            )
        if ability == "aid":
            require(effect["skill"] in SKILLS, "Unknown aided skill")
        if ability == "telekinetic-manipulation":
            string(effect["object"])
            require(
                skill(state, effect["owner"], "telekinesis") >= 0,
                "Telekinesis effect without discipline",
            )
        if ability == "telepathic-contact":
            require(
                skill(state, effect["owner"], "telepathy") >= 0,
                "Telepathy effect without discipline",
            )
        if (
            effect["duration"] == "ongoing"
            and effect["ability"] != "pressure-field"
        ):
            require(
                g["actors"][effect["owner"]]["commitments"].get(
                    effect["ability"]
                )
                == "ongoing",
                "Active power lacks ongoing commitment",
            )
        if "weapon" in effect:
            require(
                effect["weapon"]
                in ("small-advanced", "medium-advanced", "large-advanced"),
                "Invalid armory form",
            )
        if "target" in effect:
            require(effect["target"] in g["actors"], "Invalid effect target")
    for stamp in g["oracles"].values():
        integer(stamp)
        require(stamp <= state["clock"], "Oracle history in future")
    for key, receipt in state["commands"].items():
        if receipt["request"].get("operation") != "ground":
            continue
        string(key)
        fields(receipt, "request result")
        validate_request(receipt["request"])
        result = receipt["result"]
        fields(
            result, "command_id revision status action result rule_reference"
        )
        require(
            result["command_id"] == key
            and result["status"] == "applied"
            and result["action"] == receipt["request"]["payload"]["type"],
            "Invalid ground receipt",
        )
        integer(result["revision"], 1)
        require(
            result["revision"] == receipt["request"]["expected_revision"] + 1
            and result["revision"] <= state["revision"],
            "Invalid receipt revision",
        )
        json_tree(result["result"])
        require(
            result["rule_reference"]
            == ground.reference(PAGES[result["action"]]),
            "Wrong source reference",
        )


def enable(state, key, p):
    fields(p, "type")
    require(
        state["schema_version"] == 2, "Ground activation requires schema 2"
    )
    require(
        key in state["characters"],
        "Select an existing legal character to enable ground play",
    )
    require(
        all(c["hp"] > 0 for c in state["characters"].values()),
        "Resolve pre-existing zero-HP injuries before activation",
    )
    state["schema_version"] = 3
    state["ground"] = empty()
    for who in state["characters"]:
        state["ground"]["actors"][who] = meta()
    return dict(schema_version=3)


def scene(state, key, p):
    fields(p, "type npcs distances engaged initiative tie_order surprised")
    g = state["ground"]
    require(not g["combat"], "Finish current encounter first")
    # Entering an encounter also ends the preceding exploration scene.
    for a in g["actors"].values():
        a["commitments"] = {
            k: v for k, v in a["commitments"].items() if v != "scene"
        }
        a["used_scene"] = []
    g["effects"] = {
        k: v for k, v in g["effects"].items() if v["duration"] != "scene"
    }
    require(type(p["npcs"]) is dict, "NPC map required")
    for who, n in p["npcs"].items():
        require(
            who not in g["actors"] and who not in state["characters"],
            "Actor already registered",
        )
        g["actors"][who] = dict(meta(), npc=deepcopy(n))
    g["distances"] = deepcopy(p["distances"])
    g["engaged"] = deepcopy(p["engaged"])
    g["scene"] += 1
    g["round"] = 1
    g["cursor"] = 0
    require(
        type(p["initiative"]) is dict
        and set(p["initiative"]) == set(p["tie_order"]),
        "Initiative must enumerate participants",
    )
    if state["schema_version"] in (4, 5):
        for who in p["initiative"]:
            if who in state["story"]["profiles"]:
                require(
                    state["story"]["profiles"][who]["location"]
                    == state["story"]["player"]["location"],
                    "Narrative NPC is at another place",
                )
    require(
        type(p["surprised"]) is list
        and set(p["surprised"]) <= set(p["initiative"]),
        "Invalid surprise adjudication",
    )
    rolls = []
    for who, values in p["initiative"].items():
        a = actor(state, who)
        a.update(
            main=False,
            move=False,
            defense=False,
            withdrawn=False,
            attacked=[],
            used_scene=[],
            shield_round=-1,
            teleport_round=-1,
            melee_hit_round=-1,
            melee_hitter=None,
        )
        a["surprised"] = who in p["surprised"] and not focus(
            state, who, "alert"
        )
        count = 2 if focus(state, who, "alert") == 1 else 1
        ground.dice(values, count, 8)
        rolls.append(
            dict(
                id=who,
                die=max(values),
                dexterity=mod(state, who, "dex"),
                pc=pc(state, who) is not None,
            )
        )
    g["order"] = ground.initiative(
        dict(actors=rolls, tie_order=p["tie_order"])
    )["order"]
    g["order"].sort(key=lambda who: -int(focus(state, who, "alert") >= 2))
    g["combat"] = True
    require(
        all(
            pair(a, b) in g["distances"]
            for a in g["order"]
            for b in g["order"]
            if a != b
        ),
        "Every encounter distance pair must be declared",
    )
    return dict(order=list(g["order"]), scene=g["scene"])


def finish(state, key, p):
    fields(p, "type")
    g = state["ground"]
    # Explicit GM scene boundary, also valid outside combat.
    g["combat"] = False
    g["scene"] += 1
    for who, a in g["actors"].items():
        a["commitments"] = {
            k: v for k, v in a["commitments"].items() if v != "scene"
        }
        a["defense"] = False
        a["used_scene"] = []
    g["effects"] = {
        k: v for k, v in g["effects"].items() if v["duration"] != "scene"
    }
    return dict(ended=True)


def end_turn(state, key, p):
    fields(p, "type")
    g = state["ground"]
    require(g["combat"] and g["order"][g["cursor"]] == key, "Not actor's turn")
    if focus(state, key, "savage-fray") and actor(state, key)["condition"] in (
        "healthy",
        "fragile",
    ):
        item = actor(state, key)["wielded"]
        if item and not weapon(state, key, item)[6]:
            for other in g["order"]:
                if (
                    other != key
                    and other not in actor(state, key)["attacked"]
                    and adjacent(state, key, other)
                    and pc(state, other) is None
                    and actor(state, other)["condition"] != "dead"
                ):
                    # The current encounter's NPC roster is hostile to the party.
                    damage = shock_only(state, key, other, item)
                    injure(state, other, damage)
    g["cursor"] = (g["cursor"] + 1) % len(g["order"])
    if g["cursor"] == 0:
        g["round"] += 1
        tick(state, 6)
    who = g["order"][g["cursor"]]
    a = actor(state, who)
    a.update(
        main=False, move=False, defense=False, withdrawn=False, attacked=[]
    )
    if g["round"] >= 2:
        a["surprised"] = False
    return dict(actor=who, round=g["round"])


def reload_weapon(state, key, p):
    fields(p, "type weapon")
    w = weapon(state, key, p["weapon"])
    require(w[6], "Not a magazine weapon")
    action(
        state,
        key,
        "instant" if focus(state, key, "gunslinger") >= 2 else "main",
    )
    use_name = "reload:" + str(state["ground"]["round"])
    if focus(state, key, "gunslinger") >= 2 and state["ground"]["combat"]:
        use(state, key, use_name)
    if pc(state, key):
        if p["weapon"].startswith("laser"):
            consume(state, key, "cell-a")
        else:
            needed = w[7] - actor(state, key)["ammo"].get(p["weapon"], 0)
            require(needed > 0, "Magazine already full")
            loose = actor(state, key)["loose_rounds"]
            packs = max(0, (needed - loose + 19) // 20)
            if packs:
                consume(state, key, "ammo-20", packs)
            actor(state, key)["loose_rounds"] = loose + packs * 20 - needed
    else:
        require(
            actor(state, key)["npc"]["reloads"] > 0,
            "NPC has no reload supplies",
        )
        actor(state, key)["npc"]["reloads"] -= 1
    actor(state, key)["ammo"][p["weapon"]] = w[7]
    return dict(loaded=w[7])


def strike(state, key, p):
    fields(
        p,
        "type target weapon die damage_dice burst cover prepared luck defender_luck nonlethal miss_die",
    )
    target = p["target"]
    require(target != key, "Cannot attack oneself")
    require_active(state, key)
    actor(state, target)
    require(
        not state["ground"]["combat"] or target in state["ground"]["order"],
        "Target is not in this encounter",
    )
    require(actor(state, target)["condition"] != "dead", "Target already dead")
    w = weapon(state, key, p["weapon"])
    require(
        not (w[8] and armor(state, key)[2]),
        "Stow the shield before using a two-handed weapon",
    )
    actor(state, key)["wielded"] = p["weapon"]
    for flag in ("burst", "prepared", "luck", "defender_luck", "nonlethal"):
        ground.boolean(p[flag])
    require(
        p["cover"] in (0, 2, 4) and type(p["cover"]) is int,
        "Invalid cover adjudication",
    )
    action(state, key)
    melee = not w[6]
    require(
        not p["nonlethal"]
        or p["weapon"]
        in (
            "unarmed",
            "stun-baton",
            "small-primitive",
            "medium-primitive",
            "large-primitive",
        ),
        "This weapon has no supported nonlethal mode",
    )
    d = distance(state, key, target)
    if melee:
        require(adjacent(state, key, target), "Target not in melee reach")
    else:
        require(d <= RANGES[p["weapon"]][1], "Target beyond maximum range")
        tied = any(
            adjacent(state, key, other)
            and other != key
            and (pc(state, key) is None) != (pc(state, other) is None)
            and actor(state, other)["condition"] in ("healthy", "fragile")
            and threatens(state, other)
            for other in state["ground"]["order"]
        )
        require(not (w[8] and tied), "Two-handed ranged weapon bound by melee")
    if pc(state, key):
        r = pc(state, key)["record"]
        if p["weapon"] == "telekinetic-weapon":
            hit = (
                r["derived"]["attack_bonus"]
                + max(
                    skill(state, key, "stab"), skill(state, key, "telekinesis")
                )
                + max(mod(state, key, a) for a in ("dex", "wis", "con"))
            )
            sides = w[1]
            shock_bonus = max(
                mod(state, key, a) for a in ("dex", "wis", "con")
            )
            if focus(state, key, "armsman"):
                shock_bonus += max(0, skill(state, key, "stab"))
            flat = w[2] + shock_bonus
            shock, shock_ac = w[3:5]
        elif p["weapon"] == "unarmed":
            view = r["derived"]["unarmed"]
            match = re.fullmatch(r"1d(\d+)(\+1)?", view["damage_dice"])
            sides = int(match[1])
            flat = int(bool(match[2])) + view["damage_bonus"]
            hit = view["hit"]
            shock = (
                skill(state, key, "punch")
                if focus(state, key, "unarmed-combatant")
                and skill(state, key, "punch") >= 1
                else 0
            )
            shock_ac = 15
            shock_bonus = max(mod(state, key, "str"), mod(state, key, "dex"))
        else:
            view = next(
                row
                for row in r["derived"]["weapons"]
                if row["item"] == p["weapon"]
            )
            hit = view["hit"]
            sides = w[1]
            flat = view["damage_bonus"]
            shock, shock_ac = w[3:5]
            shock_bonus = max(
                mod(state, key, k)
                for k in DATA["equipment"][p["weapon"]]["attributes"]
            )
            if focus(state, key, "armsman") and melee:
                shock_bonus += max(0, skill(state, key, "stab"))
    else:
        hit = actor(state, key)["npc"]["attack"]
        sides = w[1]
        flat = w[2]
        shock, shock_ac = w[3:5]
        shock_bonus = 0
    if not melee:
        require(
            not (WEAPONS[p["weapon"]][8] and armor(state, key)[2]),
            "Stow the shield before using a two-handed ranged weapon",
        )
        if tied and not focus(state, key, "close-combatant"):
            hit -= 4
        hit -= p["cover"]
        hit += 2 * int(p["prepared"])
        hit -= 2 * int(d > RANGES[p["weapon"]][0])
        require(
            not p["burst"] or p["weapon"] in ("combat-rifle", "laser-rifle"),
            "Weapon lacks burst mode",
        )
        rounds = 3 if p["burst"] else 1
        require(
            actor(state, key)["ammo"].get(p["weapon"], 0) >= rounds,
            "Insufficient loaded ammunition",
        )
        actor(state, key)["ammo"][p["weapon"]] -= rounds
        hit += 2 * int(p["burst"])
        flat += 2 * int(p["burst"])
    else:
        require(
            not p["burst"] and not p["prepared"],
            "Invalid melee firing options",
        )
    advanced = (
        w[5] >= 4
        or (
            melee
            and p["weapon"] != "unarmed"
            and focus(state, key, "armsman") >= 2
        )
        or (
            p["weapon"] == "unarmed"
            and focus(state, key, "unarmed-combatant") >= 2
        )
    )
    ac, kind, shield = armor(state, target, ignore_primitive=advanced or w[6])
    ac += 2 * int(actor(state, target)["defense"])
    effective = not (kind == "powered" and w[5] <= 3)
    if (
        melee
        and focus(state, key, "armsman") >= 2
        and p["weapon"] != "unarmed"
    ):
        effective = True
    if (
        p["weapon"] == "unarmed"
        and focus(state, key, "unarmed-combatant") >= 2
    ):
        effective = True
    blocked = bool(
        focus(state, target, "close-combatant")
        or actor(state, target)["defense"]
        or (
            shield
            and actor(state, target)["shield_round"]
            != state["ground"]["round"]
        )
    )
    if (
        focus(state, key, "shocking-assault")
        or focus(state, key, "close-combatant") >= 2
    ):
        shock_ac = 1000000  # these attacks treat targets as AC 10 for Shock
    if focus(state, key, "shocking-assault") >= 2:
        shock += 2
    result = ground.attack(
        dict(
            roll=p["die"],
            hit_bonus=hit,
            ac=ac,
            damage_dice=p["damage_dice"],
            damage_sides=sides,
            damage_bonus=flat,
            melee=melee,
            shock=shock,
            shock_ac=shock_ac,
            shock_bonus=shock_bonus,
            shock_blocked=blocked,
            weapon_effective=effective,
        )
    )
    ground.dice(p["damage_dice"], w[0], sides)
    t = actor(state, target)
    if (
        melee
        and focus(state, target, "savage-fray") >= 2
        and t["melee_hit_round"] == state["ground"]["round"]
        and t["melee_hitter"] != key
    ):
        result.update(
            hit=False, damage=result["shock_floor"] if effective else 0
        )
    if p["luck"]:
        require(
            class_is(state, key, "warrior") and not result["hit"],
            "Warrior intervention requires one's own miss",
        )
        use(state, key, "warrior")
        result["hit"] = True
        result["damage"] = (
            max(0, sum(p["damage_dice"]) + flat, result["shock_floor"])
            if effective
            else 0
        )
    negated = p["defender_luck"]
    if negated:
        require(
            class_is(state, target, "warrior") and result["hit"],
            "Defender intervention requires a successful incoming hit",
        )
        use(state, target, "warrior")
        result.update(hit=False, damage=0)
    extra = 0
    if not result["hit"] and effective and not negated:
        extra_sides = (
            6
            if p["weapon"] == "unarmed"
            and focus(state, key, "unarmed-combatant") >= 2
            else (
                4
                if (
                    melee
                    and p["weapon"] != "unarmed"
                    and focus(state, key, "armsman") >= 2
                )
                or (not melee and focus(state, key, "gunslinger") >= 2)
                else 0
            )
        )
        if extra_sides:
            extra = ground.dice([p["miss_die"]], 1, extra_sides)
        else:
            require(p["miss_die"] is None, "Unused miss die")
    else:
        require(p["miss_die"] is None, "Unused miss die")
    result["damage"] += extra
    if (
        melee
        and result["hit"]
        and result["damage"]
        and t["melee_hit_round"] != state["ground"]["round"]
    ):
        t.update(melee_hit_round=state["ground"]["round"], melee_hitter=key)
    if (
        not result["hit"]
        and melee
        and shock > 0
        and ac <= shock_ac
        and effective
        and shield
        and blocked
        and not focus(state, target, "close-combatant")
        and not actor(state, target)["defense"]
    ):
        actor(state, target)["shield_round"] = state["ground"]["round"]
    injure(
        state,
        target,
        result["damage"],
        not p["nonlethal"] and p["weapon"] != "stun-baton",
    )
    if target not in actor(state, key)["attacked"]:
        actor(state, key)["attacked"].append(target)
    return result


def defend(state, key, p):
    fields(p, "type")
    action(state, key, instant=True)
    actor(state, key)["defense"] = True
    return dict(defense=True)


def move(state, key, p):
    fields(p, "type meters distances engaged terrain second_move")
    integer(p["meters"])
    require(
        p["terrain"]
        in ("normal", "rough", "climb", "swim", "water-surface", "ceiling"),
        "Unsupported movement terrain",
    )
    ground.boolean(p["second_move"])
    action(state, key, "main" if p["second_move"] else "move")
    movement = (
        pc(state, key)["record"]["derived"]["load"]["movement"]
        if pc(state, key)
        else 10
    )
    kinetic = key + ":kinetic-transversal" in state["ground"]["effects"]
    require(
        p["terrain"] not in ("water-surface", "ceiling") or kinetic,
        "Kinetic Transversal required for this traversal",
    )
    slowed = p["terrain"] in ("rough", "climb", "swim") and not (
        kinetic and p["terrain"] == "climb"
    )
    require(
        p["meters"] <= movement // (2 if slowed else 1),
        "Move exceeds encumbered speed",
    )
    g = state["ground"]
    require(
        type(p["distances"]) is dict
        and set(p["distances"]) == set(g["order"]) - {key},
        "Post-move distances required for every participant",
    )
    for other, value in p["distances"].items():
        integer(value)
        require(
            abs(value - distance(state, key, other)) <= p["meters"],
            "Impossible post-move distance change",
        )
        if adjacent(state, key, other) and other not in p["engaged"]:
            require(
                actor(state, key)["withdrawn"]
                or focus(state, key, "close-combatant") >= 2,
                "Use Fighting Withdrawal before leaving melee",
            )
        g["distances"][pair(key, other)] = value
    require(
        type(p["engaged"]) is list
        and set(p["engaged"]) <= set(p["distances"]),
        "Invalid post-move engagement",
    )
    g["engaged"] = [
        entry for entry in g["engaged"] if key not in entry.split("|")
    ] + [pair(key, other) for other in p["engaged"]]
    return dict(meters=p["meters"], movement=movement)


def withdraw(state, key, p):
    fields(p, "type")
    action(
        state,
        key,
        "instant" if focus(state, key, "close-combatant") >= 2 else "main",
    )
    actor(state, key)["withdrawn"] = True
    return dict(withdrawn=True)


def gear(state, key, p):
    fields(p, "type index location bundled")
    require(pc(state, key), "PC inventory required")
    integer(p["index"])
    require(
        p["index"] < len(pc(state, key)["record"]["inventory"]),
        "Unknown inventory index",
    )
    item = pc(state, key)["record"]["inventory"][p["index"]]["item"]
    row = DATA["equipment"][item]
    quick = (row.get("skill") == "stab" and focus(state, key, "armsman")) or (
        row.get("skill") == "shoot" and focus(state, key, "gunslinger")
    )
    action(
        state,
        key,
        "instant" if quick else "main",
        instant=bool(
            row.get("skill") == "stab" and focus(state, key, "armsman")
        ),
    )
    state["characters"][key] = update_character(
        pc(state, key),
        dict(
            type="move",
            index=p["index"],
            location=p["location"],
            bundled=p["bundled"],
        ),
    )
    if p["location"] == "stowed" and actor(state, key)["wielded"] == item:
        actor(state, key)["wielded"] = None
    return dict(load=pc(state, key)["record"]["derived"]["load"])


def skill_check(state, key, p, reaction=False):
    fields(
        p,
        "type skill attribute target purpose dice replacements reroll reroll_replacements",
    )
    require(p["skill"] in SKILLS, "Unsupported mundane check")
    require(
        p["attribute"] in ("str", "dex", "con", "int", "wis", "cha"),
        "Unknown attribute",
    )
    require(
        p["purpose"]
        in ("general", "negotiation", "hacking", "execution", "healing"),
        "Unknown check context",
    )
    if reaction:
        require_active(state, key)
    else:
        action(state, key)
    count = 2
    specialist = focus(state, key, "specialist", p["skill"])
    if specialist:
        count = 2 + specialist
    if (
        (p["skill"] == "heal" and focus(state, key, "healer"))
        or (
            p["skill"] == "program"
            and p["purpose"] == "hacking"
            and focus(state, key, "hacker")
        )
        or (
            p["skill"] == "shoot"
            and p["purpose"] == "execution"
            and focus(state, key, "sniper")
        )
    ):
        count = max(count, 3)
    diplomacy = bool(
        focus(state, key, "diplomat") and p["purpose"] == "negotiation"
    )
    bonus = skill(state, key, p["skill"]) + mod(state, key, p["attribute"])
    aid = state["ground"]["effects"].get("aid:" + key)
    if aid and aid["skill"] == p["skill"]:
        bonus += 1
        del state["ground"]["effects"]["aid:" + key]
    integer(p["target"])

    def roll(values, replacements):
        ground.dice(values, count, 6)
        ground.dice(replacements, values.count(1) if diplomacy else 0, 6)
        rep = iter(replacements)
        actual = [next(rep) if diplomacy and v == 1 else v for v in values]
        return sum(sorted(actual)[-2:]) + bonus

    total = roll(p["dice"], p["replacements"])
    if p["reroll"]:
        require(
            class_is(state, key, "expert") and total < p["target"],
            "Only a full Expert can reroll a failed check",
        )
        use(state, key, "expert")
        total = max(total, roll(p["reroll"], p["reroll_replacements"]))
    else:
        require(
            p["reroll_replacements"] == [], "Unused reroll replacement dice"
        )
    return dict(
        total=total,
        outcome="success" if total >= p["target"] else "failure",
        dice_count=count,
    )


def stabilize(state, key, p):
    fields(p, "type target tools dice reroll replacements reroll_replacements")
    target = p["target"]
    a = actor(state, target)
    require(a["condition"] == "dying", "Target is not mortally wounded")
    require(adjacent(state, key, target), "Stabilization requires contact")
    use(
        state,
        key,
        "stabilize-target:" + target + ":" + str(state["clock"] // 6),
    )
    action(state, key, "instant" if focus(state, key, "healer") else "main")
    if focus(state, key, "healer") and state["ground"]["combat"]:
        use(state, key, "stabilize:" + str(state["ground"]["round"]))
    elapsed = (state["clock"] - a["down_at"]) // 6
    if p["tools"] == "lazarus":
        consume(state, key, "lazarus-patch")
    elif p["tools"] == "medkit":
        require(
            pc(state, key)
            and any(
                e["item"] == "medkit" and e["location"] == "readied"
                for e in pc(state, key)["record"]["inventory"]
            ),
            "Readied medkit required",
        )
    require(
        p["tools"] in ("none", "medkit", "lazarus") and elapsed < 6,
        "Invalid tools or expired injury",
    )
    # Use the same actor-bound exception path without spending a second action.
    used = actor(state, key)["main"]
    actor(state, key)["main"] = False
    result = skill_check(
        state,
        key,
        dict(
            type="check",
            skill="heal",
            attribute=(
                "int"
                if mod(state, key, "int") >= mod(state, key, "dex")
                else "dex"
            ),
            target={"none": 10, "medkit": 8, "lazarus": 6}[p["tools"]]
            + elapsed,
            purpose="healing",
            dice=p["dice"],
            replacements=p["replacements"],
            reroll=p["reroll"],
            reroll_replacements=p["reroll_replacements"],
        ),
    )
    actor(state, key)["main"] = used
    if result["outcome"] == "success":
        a.update(
            condition="stabilized",
            down_at=None,
            recover_at=state["clock"] + 600,
        )
    return dict(result, patches_spent=int(p["tools"] == "lazarus"))


def wait(state, key, p):
    fields(p, "type seconds")
    require(
        not state["ground"]["combat"], "Use turn advancement during combat"
    )
    tick(state, p["seconds"])
    return dict(clock=state["clock"])


def rest(state, key, p):
    fields(p, "type actors days adequate care physical_dice extra_weeks")
    require(not state["ground"]["combat"], "Cannot rest during combat")
    require(
        type(p["actors"]) is list
        and p["actors"]
        and len(p["actors"]) == len(set(p["actors"])),
        "Resting actors required",
    )
    integer(p["days"], 1)
    require(p["days"] <= 365, "Rest in bounded intervals")
    ground.boolean(p["adequate"])
    require(
        type(p["care"]) is int and p["care"] in (0, 2, 3, 4),
        "Care tech level required",
    )
    require(
        type(p["physical_dice"]) is dict and type(p["extra_weeks"]) is dict,
        "Explicit primitive recovery rolls required",
    )
    for who in p["actors"]:
        require(
            actor(state, who)["condition"] != "dead",
            "Cannot rest a dead actor",
        )
    for _ in range(p["days"]):
        finish(state, key, dict(type="finish"))
        tick(state, 86400)
        for who in p["actors"]:
            a = actor(state, who)
            if not p["adequate"] or a["condition"] == "dead":
                continue
            a["commitments"] = {}
            if a["wielded"] == "telekinetic-weapon":
                a["wielded"] = None
            state["ground"]["effects"] = {
                tag: effect
                for tag, effect in state["ground"]["effects"].items()
                if effect["owner"] != who
            }
            a["used_day"] = []
            a["used_scene"] = []
            a["strain"] = max(0, a["strain"] - 1)
            if a["condition"] == "fragile":
                if p["care"]:
                    if a["care_tl"] != p["care"] and a["care_days"] >= 0:
                        a["care_days"] = 0
                    a["care_tl"] = p["care"]
                    a["care_days"] += 1
                    threshold = 7 if p["care"] == 4 else 30
                    if a["care_days"] == threshold:
                        if p["care"] == 2:
                            require(
                                who in p["physical_dice"]
                                and who in p["extra_weeks"],
                                "Primitive recovery requires save and d4 weeks",
                            )
                            target = (
                                pc(state, who)["record"]["derived"]["saves"][
                                    "physical"
                                ]
                                if pc(state, who)
                                else a["npc"]["saves"]["physical"]
                            )
                            weeks = ground.dice([p["extra_weeks"][who]], 1, 4)
                            if (
                                ground.dice([p["physical_dice"][who]], 1, 20)
                                + skill(state, key, "heal")
                                < target
                            ):
                                a["medical_death_at"] = (
                                    state["clock"] + weeks * 7 * 86400
                                )
                                a["care_days"] = -weeks * 7
                            else:
                                a["care_days"] = (
                                    -weeks * 7
                                )  # count up to zero after successful primitive treatment
                        else:
                            a["condition"] = "healthy"
                    elif a["care_days"] == 0:
                        a["condition"] = "healthy"
            elif a["condition"] == "healthy":
                level = (
                    pc(state, who)["record"]["level"]
                    if pc(state, who)
                    else a["npc"]["hit_dice"]
                )
                heal(state, who, level)
    return dict(
        clock=state["clock"],
        actors={
            who: dict(
                hp=hp(state, who), condition=actor(state, who)["condition"]
            )
            for who in p["actors"]
        },
    )


def save_roll(state, key, p):
    fields(p, "type category die psychic")
    require(p["category"] in ("physical", "evasion", "mental"), "Unknown save")
    ground.boolean(p["psychic"])
    require_active(state, key)
    target = (
        pc(state, key)["record"]["derived"]["saves"][p["category"]]
        if pc(state, key)
        else actor(state, key)["npc"]["saves"][p["category"]]
    )
    bonus = 0
    if p["psychic"] and skill(state, key, "metapsionics") >= 0:
        bonus = 3 if skill(state, key, "metapsionics") >= 2 else 2
    return ground.saving_throw(dict(die=p["die"], target=target, bonus=bonus))


def power(state, key, p):
    from .powers import activate

    return activate(state, key, p)


def threatens(state, key):
    if not pc(state, key):
        return not WEAPONS[actor(state, key)["npc"]["weapon"]][6]
    return bool(
        focus(state, key, "unarmed-combatant")
        or key + ":telekinetic-armory" in state["ground"]["effects"]
        or any(
            e["location"] == "readied"
            and DATA["equipment"][e["item"]].get("skill") == "stab"
            for e in pc(state, key)["record"]["inventory"]
        )
    )


def shock_only(state, key, target, item):
    w = weapon(state, key, item)
    amount, limit = w[3:5]
    advanced = (
        w[5] >= 4
        or (item != "unarmed" and focus(state, key, "armsman") >= 2)
        or (item == "unarmed" and focus(state, key, "unarmed-combatant") >= 2)
    )
    ac, kind, shield = armor(state, target, ignore_primitive=advanced)
    bonus = max(mod(state, key, "str"), mod(state, key, "dex"))
    if item == "telekinetic-weapon":
        bonus = max(mod(state, key, a) for a in ("dex", "wis", "con"))
    if item == "unarmed":
        amount = (
            max(0, skill(state, key, "punch"))
            if focus(state, key, "unarmed-combatant")
            else 0
        )
        limit = 15
    elif focus(state, key, "armsman"):
        bonus += max(0, skill(state, key, "stab"))
    if kind == "powered" and w[5] <= 3 and not advanced:
        return 0
    if (
        focus(state, key, "shocking-assault")
        or focus(state, key, "close-combatant") >= 2
    ):
        limit = 1000000
    amount += 2 * int(focus(state, key, "shocking-assault") >= 2)
    if (
        not amount
        or ac > limit
        or focus(state, target, "close-combatant")
        or actor(state, target)["defense"]
    ):
        return 0
    if (
        shield
        and actor(state, target)["shield_round"] != state["ground"]["round"]
    ):
        actor(state, target)["shield_round"] = state["ground"]["round"]
        return 0
    return max(0, amount + bonus)


def wield(state, key, p):
    fields(p, "type weapon")
    action(state, key, "instant")
    weapon(state, key, p["weapon"])
    actor(state, key)["wielded"] = p["weapon"]
    return dict(weapon=p["weapon"])


def character_edit(state, key, p):
    fields(p, "type action")
    require(
        not state["ground"]["combat"]
        and actor(state, key)["condition"] == "healthy"
        and pc(state, key),
        "Edit characters outside combat after resolving serious injuries",
    )
    state["characters"][key] = update_character(pc(state, key), p["action"])
    return dict(character=key, level=pc(state, key)["record"]["level"])


def aid(state, key, p):
    fields(p, "type target skill method check")
    require(p["target"] != key, "Cannot aid oneself")
    require_active(state, p["target"])
    require(p["skill"] in SKILLS, "Unknown helped skill")
    string(p["method"])
    require(
        p["check"]["type"] == "check", "Helper must roll a bound skill check"
    )
    result = skill_check(state, key, p["check"])
    if result["outcome"] == "success":
        state["ground"]["effects"]["aid:" + p["target"]] = dict(
            owner=key,
            ability="aid",
            duration="scene",
            target=p["target"],
            skill=p["skill"],
        )
    return dict(result, aid_bonus=1 if result["outcome"] == "success" else 0)


def opposed(state, key, p):
    fields(p, "type opponent own other tie_winner")
    other = p["opponent"]
    require(other != key, "Opposed checks need two actors")
    require_active(state, other)
    require(p["tie_winner"] in (key, other), "Explicit tie winner required")
    if (pc(state, key) is None) != (pc(state, other) is None):
        require(
            p["tie_winner"] == (key if pc(state, key) else other),
            "PC wins an opposed tie against an NPC",
        )
    own = deepcopy(p["own"])
    enemy = deepcopy(p["other"])
    require(
        own["type"] == enemy["type"] == "check",
        "Bound check requests required",
    )
    # Preview the opponent's original total on a copy; aid/action/use changes
    # are applied exactly once by the two actual bound checks below.
    probe = deepcopy(state)
    second = skill_check(
        probe,
        other,
        dict(enemy, reroll=[], reroll_replacements=[], target=0),
        reaction=True,
    )
    own["target"] = second["total"] + int(p["tie_winner"] != key)
    first = skill_check(state, key, own)
    enemy["target"] = first["total"] + int(p["tie_winner"] != other)
    second = skill_check(state, other, enemy, reaction=True)
    winner = (
        key
        if first["total"] > second["total"]
        else other if second["total"] > first["total"] else p["tie_winner"]
    )
    return dict(winner=winner, own=first["total"], other=second["total"])


HANDLERS = dict(
    enable=enable,
    scene=scene,
    finish=finish,
    end_turn=end_turn,
    attack=strike,
    reload=reload_weapon,
    defend=defend,
    move=move,
    withdraw=withdraw,
    gear=gear,
    check=skill_check,
    stabilize=stabilize,
    wait=wait,
    rest=rest,
    save=save_roll,
    power=power,
    wield=wield,
    character=character_edit,
    aid=aid,
    opposed=opposed,
)
PAGES = dict(
    enable=48,
    scene=48,
    finish=31,
    end_turn=48,
    attack=49,
    reload=50,
    defend=50,
    move=61,
    withdraw=50,
    gear=50,
    check=47,
    stabilize=53,
    wait=53,
    rest=53,
    save=5,
    power=31,
    wield=48,
    character=57,
    aid=47,
    opposed=47,
)


def transition(state, command_id, req):
    from .state import validate

    validate(state)
    string(command_id)
    validate_request(req)
    old = state["commands"].get(command_id)
    if old:
        require(
            exact_equal(old["request"], req),
            "Command ID reused with different inputs",
        )
        return deepcopy(state), deepcopy(old["result"])
    require(req["expected_revision"] == state["revision"], "Stale revision")
    require(
        req["at"] == state["clock"],
        "Use explicit wait/turn/rest actions to advance ground time",
    )
    require(
        state["schema_version"] in (3, 4, 5)
        or req["payload"]["type"] == "enable",
        "Explicit ground activation required",
    )
    updated = deepcopy(state)
    kind = req["payload"]["type"]
    require(
        not state.get("space", {}).get("combat", {}).get("active"),
        "Resolve ship turns before ground mutations",
    )
    if kind != "enable":
        actor(updated, req["actor"])
    result = HANDLERS[kind](updated, req["actor"], req["payload"])
    updated["revision"] += 1
    receipt = dict(
        command_id=command_id,
        revision=updated["revision"],
        status="applied",
        action=kind,
        result=result,
        rule_reference=ground.reference(PAGES[kind]),
    )
    updated["commands"][command_id] = dict(
        request=deepcopy(req), result=deepcopy(receipt)
    )
    validate(updated)
    return updated, receipt


def execute(root, command_id, req, fault=lambda point: None):
    from .character_commands import sheet

    root = Path(root)
    state = storage.load(root)
    updated, result = transition(state, command_id, req)
    if updated != state:
        target = storage.inventory(root)
        target["game-state.json"] = storage.encode(updated)
        for who, character in updated["characters"].items():
            require(
                re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", who),
                "Portable sheet ID required",
            )
            target[f"characters/{who}.md"] = sheet(character).encode("utf-8")
        if updated["schema_version"] in (4, 5):
            from .views import derived_files

            target.update(derived_files(updated))
        storage.commit(root, target, state["revision"], fault)
    return result
