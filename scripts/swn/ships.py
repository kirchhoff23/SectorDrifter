"""Sourced ship design, crew-bound rolls and integer resource ledgers."""

import json
import re
from copy import deepcopy
from pathlib import Path

from . import ground, play
from .characters import exact_equal, require
from .state import fields, integer, string

DATA = json.loads(
    Path(__file__).with_name("space-data.json").read_text(encoding="utf-8")
)
DAY = 86400
MONTH = 30 * DAY
DEPARTMENTS = ("bridge", "gunnery", "engineering", "comms", "captain")


def reference(page):
    return ground.reference(page)


def dice(values, expression):
    match = re.fullmatch(r"(\d+)d(\d+)([+-]\d+)?", expression)
    require(match is not None, "Unsupported dice expression")
    count, sides, bonus = match.groups()
    return max(
        0, ground.dice(values, int(count), int(sides)) + int(bonus or 0)
    )


def rounded_up(n, d):
    return (n + d - 1) // d


def design(spec):
    fields(spec, "hull fittings weapons defenses magazines ammo tech_access")
    require(spec["hull"] in DATA["hulls"], "Unknown hull")
    h = DATA["hulls"][spec["hull"]]
    cls = h["class"]
    integer(spec["tech_access"], 4)
    require(spec["tech_access"] <= 5, "Unsupported technology")
    require(
        type(spec["fittings"]) is dict
        and type(spec["weapons"]) is list
        and type(spec["defenses"]) is list,
        "Component collections required",
    )
    require(
        len(spec["defenses"]) == len(set(spec["defenses"])),
        "Defense systems do not stack",
    )
    components = {}
    cost, power, mass, hard = h["price"], 0, 0, 0
    price_scale = (1, 10, 25, 100)[cls]
    size_scale = cls + 1
    for kind, collection in (
        ("f", spec["fittings"]),
        ("d", dict.fromkeys(spec["defenses"], 1)),
    ):
        table = DATA["fittings" if kind == "f" else "defenses"]
        for key, count in sorted(collection.items()):
            require(key in table, "Unsupported or unpriced fitting/defense")
            integer(count, 1)
            require(
                count <= 1000 and (count == 1 or table[key]["repeat"]),
                "Nonrepeatable/excessive component",
            )
            row = table[key]
            require(
                row["class_min"] <= cls <= row["class_max"]
                and row["tl"] <= spec["tech_access"],
                "Hull class/technology cannot support component",
            )
            cost += (
                count
                * row["price"]
                * (price_scale if row["price_scale"] else 1)
            )
            power += (
                count
                * row["power"]
                * (size_scale if row["power_scale"] else 1)
            )
            mass += count * rounded_up(
                row["mass_half"] * (size_scale if row["mass_scale"] else 1), 2
            )
            for _ in range(count):
                components[
                    f"{kind}:{sum(n.startswith(kind+':') for n in components)}"
                ] = key
    for index, key in enumerate(spec["weapons"]):
        require(key in DATA["weapons"], "Unsupported ship weapon")
        row = DATA["weapons"][key]
        require(
            cls >= row["class_min"] and spec["tech_access"] >= row["tl"],
            "Hull class/technology cannot support weapon",
        )
        cost += row["price"]
        power += row["power"]
        mass += row["mass"]
        hard += row["hardpoints"]
        components[f"w:{index}"] = key
    fittings = spec["fittings"]
    upgrades = [key for key in fittings if key.startswith("drive-")]
    require(
        len(upgrades) <= 1 and not (upgrades and "system-drive" in fittings),
        "Choose exactly one installed drive grade",
    )
    require(
        not h["station"] or not upgrades and "system-drive" not in fittings,
        "Stations cannot install drives",
    )
    drive = 0 if h["station"] else int(upgrades[0][-1]) if upgrades else 1
    if "system-drive" in fittings:
        cost -= h["price"] // 10
        power -= size_scale
        mass -= 2 * size_scale
    require(
        type(spec["magazines"]) is dict and type(spec["ammo"]) is dict,
        "Magazine/ammunition objects required",
    )
    ammo_capacity = {}
    for slot, key in components.items():
        row = DATA["weapons"].get(key, {})
        ammo = row.get("ammo", 5 if key == "foxer-drones" else 0)
        if ammo:
            minimum = row.get("class_min", 2)
            extra = spec["magazines"].get(slot, 0)
            integer(extra)
            require(extra <= 1000, "Magazine capacity bound exceeded")
            mass += extra
            ammo_capacity[slot] = ammo * (2 ** (cls - minimum)) * (1 + extra)
    require(
        set(spec["magazines"]) <= set(ammo_capacity)
        and set(spec["ammo"]) <= set(ammo_capacity),
        "Magazine/ammo has no compatible system",
    )
    for slot, count in spec["ammo"].items():
        integer(count)
        require(
            count <= ammo_capacity[slot], "Initial ammunition exceeds capacity"
        )
        cost += count * DATA["weapons"].get(components[slot], {}).get(
            "ammo_cost", 0
        )
    require(
        power <= h["power"] and mass <= h["mass"] and hard <= h["hardpoints"],
        "Ship power/mass/hardpoint budget exceeded",
    )
    maxcrew = h["crew_max"] * (1 + fittings.get("extended-life-support", 0))
    result = dict(
        price=cost,
        power_left=h["power"] - power,
        mass_left=h["mass"] - mass,
        hardpoints_left=h["hardpoints"] - hard,
        class_id=cls,
        armor=h["armor"],
        ac=h["ac"]
        + 2 * int("augmented-plating" in spec["defenses"])
        + int("ablative-hull-compartments" in spec["defenses"]),
        speed=h["speed"] - int("augmented-plating" in spec["defenses"]),
        max_hp=h["hp"]
        + 20 * int("ablative-hull-compartments" in spec["defenses"]),
        min_crew=h["crew_min"],
        max_crew=maxcrew,
        drive=drive,
        interstellar=not h["station"] and "system-drive" not in fittings,
        fuel_capacity=1 + fittings.get("fuel-bunkers", 0),
        stores_capacity=maxcrew
        * 60
        * DAY
        * (2 ** fittings.get("extended-stores", 0)),
        cargo_kg=fittings.get("cargo-space", 0)
        * (2000, 20000, 200000, 2000000)[cls],
        smuggler_kg=fittings.get("smugglers-hold", 0)
        * (200, 2000, 20000, 200000)[cls],
        ammo_capacity=ammo_capacity,
        components=components,
        build_seconds=rounded_up(cost, 25000) * DAY,
        maintenance_cost=rounded_up(cost, 20),
        source=reference(94),
    )
    return result


def spec(hull="free-merchant"):
    return dict(
        hull=hull,
        fittings={},
        weapons=[],
        defenses=[],
        magazines={},
        ammo={},
        tech_access=4,
    )


def new_ship(
    name, blueprint, owner, world, pcs, npcs, skill, attack, cp, clock
):
    string(name)
    require(owner in ("player", "gm"), "Unknown ship owner")
    d = design(blueprint)
    result = dict(
        name=name,
        owner=owner,
        blueprint=deepcopy(blueprint),
        derived=d,
        hp=d["max_hp"],
        status="active",
        crew=dict(pcs=list(pcs), npcs=npcs, skill=skill, attack=attack, cp=cp),
        position=dict(world=world, region="world", point="orbit"),
        fuel=d["fuel_capacity"] if owner == "gm" else 0,
        stores=d["stores_capacity"] if owner == "gm" else 0,
        ammo={
            slot: blueprint["ammo"].get(slot, 0) for slot in d["ammo_capacity"]
        },
        systems={key: "working" for key in system_slots(d)},
        drive_damage=0,
        maintenance_due=clock + 6 * MONTH,
        maintenance_missed=0,
        breakdown_due=None,
        broken=False,
        wage_remainder=0,
        cargo={},
        voyage=None,
        casualties=[],
        mortal_at=None,
        dampers=False,
    )
    return result


def system_slots(derived):
    # Drive grades are one engine system, not a second damage authority for
    # their construction fitting entry.
    return [
        "drive",
        *(
            slot
            for slot, key in derived["components"].items()
            if not key.startswith("drive-")
        ),
    ]


def options():
    result = deepcopy(DATA)
    automatic = set(
        "advanced-nav-computer cargo-space drill-course-regulator drive-2 drive-3 drive-4 drive-5 drive-6 emissions-dampers extended-life-support extended-medbay extended-stores fuel-bunkers fuel-scoops hydroponic-production smugglers-hold survey-sensor-array system-drive auto-targeting-system".split()
    )
    result["coverage"] = dict(
        construction="All priced hull/fitting/defense/combat-weapon rows; source-gated class/TL/budgets",
        automated_fitting_effects=sorted(automatic),
        gm_context_fittings=sorted(set(DATA["fittings"]) - automatic),
        exclusions=[
            "Unpriced psionic anchorpoints/teleportation pads",
            "Nuclear bombardment",
            "Automation robot crew",
            "Precognitive navigation assistance",
            "Ship modifications and field/out-of-combat system repair",
            "Concurrent boarding/ground scenes inside a ship round",
        ],
    )
    return result


def active(ship):
    require(
        ship["status"] == "active" and ship["hp"] > 0 and not ship["broken"],
        "Ship is not operational",
    )


def available(ship, slot):
    return ship["systems"].get(slot) == "working"


def fitted(ship, key):
    return sum(
        value == key and available(ship, slot)
        for slot, value in ship["derived"]["components"].items()
    )


def drive(ship):
    if not available(ship, "drive"):
        return 0
    return max(0, ship["derived"]["drive"] - ship["drive_damage"])


def crew_size(state, ship):
    return (
        ship["crew"]["npcs"]
        + sum(c["count"] for c in ship["casualties"])
        + sum(
            play.actor(state, key)["condition"] != "dead"
            for key in ship["crew"]["pcs"]
        )
    )


def operating_crew(state, ship):
    return ship["crew"]["npcs"] + sum(
        play.actor(state, k)["condition"] in ("healthy", "fragile")
        for k in ship["crew"]["pcs"]
    )


def officer(state, ship, who):
    if who in ship["crew"]["pcs"]:
        play.require_active(state, who)
        return state["characters"][who]["record"]
    match = re.fullmatch(r"npc-(\d+)", str(who))
    require(
        match is not None and 1 <= int(match[1]) <= ship["crew"]["npcs"],
        "Officer is not aboard this ship",
    )
    return None


def skill(state, ship, who, name):
    record = officer(state, ship, who)
    return record["skills"].get(name, -1) if record else ship["crew"]["skill"]


def modifier(state, ship, who, attributes):
    record = officer(state, ship, who)
    return (
        max(record["derived"]["modifiers"][a] for a in attributes)
        if record
        else 0
    )


def focus(state, ship, who, name):
    return play.focus(state, who, name) if who in ship["crew"]["pcs"] else 0


def skill_roll(
    state, ship, who, name, attributes, rolls, reroll, target=None, bonus=0
):
    record = officer(state, ship, who)
    count = 2 + play.focus(state, who, "specialist", name) if record else 2

    def total(values):
        ground.dice(values, count, 6)
        return (
            sum(sorted(values)[-2:])
            + skill(state, ship, who, name)
            + modifier(state, ship, who, attributes)
            - ship["maintenance_missed"]
            + bonus
            + (min(0, current_speed(state, ship)) if name == "pilot" else 0)
        )

    first = total(rolls)
    if reroll:
        require(
            record
            and record["class"] == "expert"
            and target is not None
            and first < target,
            "Expert reroll requires a failed bound check",
        )
        battle = state["space"]["combat"]
        if battle["active"]:
            require(
                who not in battle["expert_used"],
                "Expert ability already used this engagement",
            )
            battle["expert_used"].append(who)
        else:
            play.use(state, who, "expert")
        first = max(first, total(reroll))
    return first


def current_speed(state, ship):
    speed = ship["derived"]["speed"]
    b = state["space"]["combat"]
    if b["active"]:
        for key, value in state["space"]["ships"].items():
            if value is ship:
                speed += b["turns"].get(key, {}).get("speed", 0)
    return speed


def opposed(
    state,
    own,
    who,
    other,
    defender,
    name,
    attributes,
    dice,
    defense,
    reroll,
    defense_reroll,
    own_bonus=0,
    other_bonus=0,
    tie_own=False,
):
    """Bind Expert failures to actual opponent totals; actor rerolls first."""
    at = skill_roll(
        state, own, who, name, attributes, dice, [], bonus=own_bonus
    )
    de = skill_roll(
        state,
        other,
        defender,
        name,
        attributes,
        defense,
        [],
        bonus=other_bonus,
    )
    if reroll:
        at = skill_roll(
            state,
            own,
            who,
            name,
            attributes,
            dice,
            reroll,
            de + int(not tie_own),
            own_bonus,
        )
    if defense_reroll:
        de = skill_roll(
            state,
            other,
            defender,
            name,
            attributes,
            defense,
            defense_reroll,
            at + int(tie_own),
            other_bonus,
        )
    return at, de


def damage_system(ship, slot):
    require(slot in ship["systems"], "Unknown ship system")
    if slot == "drive" and ship["systems"][slot] != "destroyed":
        ship["drive_damage"] += 1
        if ship["drive_damage"] > ship["derived"]["drive"]:
            ship["systems"][slot] = "destroyed"
    else:
        ship["systems"][slot] = (
            "disabled" if available(ship, slot) else "destroyed"
        )
    if ship["derived"]["components"].get(slot) == "emissions-dampers":
        ship["dampers"] = False


def validate_ship(state, ship):
    fields(
        ship,
        "name owner blueprint derived hp status crew position fuel stores ammo systems drive_damage maintenance_due maintenance_missed wage_remainder cargo voyage casualties mortal_at dampers breakdown_due broken",
    )
    string(ship["name"])
    require(ship["owner"] in ("player", "gm"), "Unknown owner")
    require(
        exact_equal(ship["derived"], design(ship["blueprint"])),
        "Ship derived/design mismatch",
    )
    d = ship["derived"]
    require(type(ship["broken"]) is bool, "Broken-ship flag must be boolean")
    if ship["breakdown_due"] is not None:
        integer(ship["breakdown_due"])
        require(
            ship["maintenance_missed"] >= 4
            and not ship["broken"]
            and (
                ship["status"] != "active"
                or ship["breakdown_due"] > state["clock"]
            ),
            "Invalid monthly breakdown deadline",
        )
    require(
        ship["status"] != "active"
        or ship["maintenance_missed"] < 4
        or ship["broken"]
        or ship["breakdown_due"] is not None,
        "Missing overdue maintenance risk schedule",
    )
    require(
        type(ship["dampers"]) is bool
        and (not ship["dampers"] or fitted(ship, "emissions-dampers")),
        "Active dampers require a working fitting",
    )
    integer(ship["hp"])
    require(
        ship["hp"] <= d["max_hp"]
        and ship["status"] in ("active", "mortal", "hulk", "destroyed"),
        "Invalid ship condition",
    )
    require(
        (ship["hp"] > 0) == (ship["status"] == "active"),
        "HP/ship condition mismatch",
    )
    fields(ship["crew"], "pcs npcs skill attack cp")
    require(
        type(ship["crew"]["pcs"]) is list
        and len(ship["crew"]["pcs"]) == len(set(ship["crew"]["pcs"]))
        and set(ship["crew"]["pcs"]) <= set(state["characters"]),
        "Invalid PC crew",
    )
    integer(ship["crew"]["npcs"])
    integer(ship["crew"]["skill"])
    integer(ship["crew"]["attack"], -20)
    require(
        type(ship["crew"]["cp"]) is int and 4 <= ship["crew"]["cp"] <= 7,
        "NPC command points must be4–7",
    )
    require(
        len(ship["crew"]["pcs"])
        + ship["crew"]["npcs"]
        + sum(c["count"] for c in ship["casualties"])
        <= d["max_crew"],
        "Crew exceeds life support",
    )
    fields(ship["position"], "world region point")
    require(
        ship["position"]["world"] in state["space"]["worlds"]
        and ship["position"]["region"] in ("world", "rim", "site", "transit"),
        "Unknown ship location",
    )
    string(ship["position"]["point"])
    for key in (
        "fuel",
        "stores",
        "drive_damage",
        "maintenance_due",
        "maintenance_missed",
        "wage_remainder",
    ):
        integer(ship[key])
    require(
        ship["fuel"] <= d["fuel_capacity"]
        and ship["stores"] <= d["stores_capacity"]
        and ship["wage_remainder"] < DAY,
        "Ship consumable capacity exceeded",
    )
    require(
        type(ship["ammo"]) is dict
        and set(ship["ammo"]) == set(d["ammo_capacity"]),
        "Invalid magazines",
    )
    for key, value in ship["ammo"].items():
        integer(value)
        require(value <= d["ammo_capacity"][key], "Ammo exceeds capacity")
    require(
        type(ship["systems"]) is dict
        and set(ship["systems"]) == set(system_slots(d))
        and all(
            v in ("working", "disabled", "destroyed")
            for v in ship["systems"].values()
        ),
        "Invalid ship systems",
    )
    require(ship["drive_damage"] <= d["drive"] + 1, "Invalid drive damage")
    totalcargo = 0
    require(type(ship["cargo"]) is dict, "Cargo object required")
    for key, lot in ship["cargo"].items():
        string(key)
        fields(lot, "name kg basis")
        string(lot["name"])
        integer(lot["kg"], 1)
        integer(lot["basis"])
        totalcargo += lot["kg"]
    require(
        totalcargo <= d["cargo_kg"] + d["smuggler_kg"],
        "Cargo capacity exceeded",
    )
    require(type(ship["casualties"]) is list, "Crew casualty list required")
    for row in ship["casualties"]:
        fields(row, "count returns_at")
        integer(row["count"], 1)
        integer(row["returns_at"])
        require(
            row["returns_at"] > state["clock"], "Unprocessed crew recovery"
        )
    if ship["mortal_at"] is not None:
        integer(ship["mortal_at"])
        require(
            ship["status"] == "mortal" and ship["mortal_at"] > state["clock"],
            "Unprocessed ship destruction",
        )
    if ship["voyage"] is not None:
        fields(
            ship["voyage"],
            "origin destination difficulty base_seconds pilot attempts regulated",
        )
        require(
            type(ship["voyage"]["regulated"]) is bool,
            "Regulated drill flag required",
        )
        require(
            ship["voyage"]["origin"] in state["space"]["worlds"]
            and ship["voyage"]["destination"] in state["space"]["worlds"]
            and ship["position"]["region"] == "transit",
            "Invalid pending drill",
        )
        for key in ("difficulty", "base_seconds", "attempts"):
            integer(ship["voyage"][key])
        officer(state, ship, ship["voyage"]["pilot"])
