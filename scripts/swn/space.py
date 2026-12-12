"""Schema-5 space command boundary; all mutations commit with the campaign."""

from copy import deepcopy
from pathlib import Path

from . import factions, play, sectors, ships, storage, story
from .characters import exact_equal, require, update_character
from .state import fields, integer, records, string, validate as validate_state

SHAPES = {
    "enable": "type seed count",
    "chart": "type world fields",
    "world": "type id record reason",
    "treasury": "type amount reason",
    "transfer": "type character amount direction",
    "ship": "type id name blueprint owner world pcs npcs skill attack cp purchase",
    "crew": "type ship pcs npcs skill attack cp",
    "board": "type ship available",
    "disembark": "type ship place available",
    "place-system": "type place world reason",
    "stock": "type ship days loads ammunition",
    "service": "type ship",
    "breakdown-check": "type checks",
    "repair-hull": "type ship engineer hp",
    "cargo": "type ship id name kg quote direction reason",
    "rutter": "type origin destination charted_at known",
    "travel": "type ship pilot region point trim dice reroll",
    "drill": "type ship pilot destination rutter trim rush dice reroll mishap",
    "drill-recheck": "type ship dice reroll mishap",
    "scoop": "type ship",
    "advance": "type seconds reason",
    "dampers": "type ship enabled",
    "captain-crisis": "type ship crisis reason",
    "scan": "type observer target operator defender passive hiding avoid_centers dice defense reroll defense_reroll mode",
    "pursuit": "type pursuer target pilot defender dice defense reroll defense_reroll",
    "faction": "type id name ratings homeworld tags governments faccreds",
    "asset": "type owner id asset_type world permission reason",
    "faction-turn": "type roster die_sides initiative plans",
    "faction-adventure": "type reason changes",
    "engage": "type ships pilots initiative heads",
    "ship-action": "type department action inputs",
    "ship-turn": "type heads",
    "disengage": "type reason",
}


def empty(seed, count):
    sector = sectors.generate(seed, count)
    worlds = sector.pop("worlds")
    return dict(
        version=1,
        treasury=0,
        sector=sector,
        worlds=worlds,
        ships={},
        rutters={},
        combat=empty_combat(),
        factions=factions.empty(),
        ledger=[],
        critical={},
        sensors=dict(locks={}, cooldowns={}),
        locations={},
        aboard=None,
    )


def empty_combat():
    return dict(
        active=False,
        round=0,
        order=[],
        index=0,
        heads={},
        turns={},
        expert_used=[],
        warrior_used=[],
        previous_duties={},
        captain_used=[],
    )


def money(state, amount, reason):
    integer(amount, -(10**18))
    string(reason)
    require(
        state["space"]["treasury"] + amount >= 0,
        "Insufficient company credits",
    )
    state["space"]["treasury"] += amount
    state["space"]["ledger"].append(
        dict(at=state["clock"], credits=amount, reason=reason)
    )


def ship_at(state, key, idle=True):
    require(key in state["space"]["ships"], "Unknown ship")
    s = state["space"]["ships"][key]
    ships.active(s)
    if idle:
        require(s["voyage"] is None, "Finish pending drill first")
    return s


def owned(state, key):
    s = ship_at(state, key)
    require(s["owner"] == "player", "Operation requires a player-owned ship")
    return s


def deadlines(state, start, end):
    times = set()
    for s in state["space"]["ships"].values():
        for due in [
            s["mortal_at"],
            *(c["returns_at"] for c in s["casualties"]),
        ]:
            if due is not None and start < due <= end:
                times.add(due)
    return times


def elapse(state, seconds):
    """Called by the story scheduler before advancing the shared clock."""
    end = state["clock"] + seconds
    for key, s in state["space"]["ships"].items():
        if s["status"] in ("destroyed", "hulk"):
            continue
        count = ships.crew_size(state, s)
        hydro = ships.fitted(s, "hydroponic-production")
        if not hydro:
            need = count * seconds
            require(
                s["stores"] >= need,
                "Insufficient prepaid ship stores; stock before advancing time",
            )
            s["stores"] -= need
        if s["owner"] == "player":
            numerator = (
                s["wage_remainder"]
                + (
                    s["crew"]["npcs"]
                    + sum(c["count"] for c in s["casualties"])
                )
                * 100
                * seconds
            )
            charge, s["wage_remainder"] = divmod(numerator, ships.DAY)
            if charge:
                money(state, -charge, "Crew wages: " + key)
        while end >= s["maintenance_due"]:
            s["maintenance_due"] += 6 * ships.MONTH
            s["maintenance_missed"] += 1
            if s["maintenance_missed"] == 4 and not s["broken"]:
                s["breakdown_due"] = s["maintenance_due"] - 5 * ships.MONTH
        require(
            s["breakdown_due"] is None or end < s["breakdown_due"],
            "Monthly maintenance breakdown check is due; use breakdown-check with explicit d10s",
        )
        for c in list(s["casualties"]):
            if c["returns_at"] <= end:
                s["crew"]["npcs"] += c["count"]
                s["casualties"].remove(c)
        if s["mortal_at"] is not None and s["mortal_at"] <= end:
            s["status"] = "destroyed"
            s["mortal_at"] = None
            for who in s["crew"]["pcs"]:
                a = play.actor(state, who)
                a.update(
                    condition="dead",
                    down_at=None,
                    recover_at=None,
                    medical_death_at=None,
                )
                play.set_hp(state, who, 0)
                state["space"]["critical"].pop(who, None)
            s["crew"]["npcs"] = 0
            s["casualties"] = []


def travel(state, p):
    s = ship_at(state, p["ship"])
    ships.officer(state, s, p["pilot"])
    require(
        ships.drive(s) > 0
        and ships.operating_crew(state, s) >= s["derived"]["min_crew"],
        "Drive and minimum crew required",
    )
    require(
        p["region"] in ("world", "rim", "site")
        and (p["region"], p["point"])
        != (s["position"]["region"], s["position"]["point"]),
        "Choose another system location",
    )
    string(p["point"])
    story.boolean(p["trim"])
    base = 6 * 3600 if p["region"] == s["position"]["region"] else 48 * 3600
    drive = ships.drive(s)
    total = None
    if p["trim"]:
        total = ships.skill_roll(
            state,
            s,
            p["pilot"],
            "pilot",
            ["dex", "int"],
            p["dice"],
            p["reroll"],
            9,
        )
        seconds = (
            ships.rounded_up(base, drive + 1)
            if total >= 9
            else 2 * ships.rounded_up(base, drive)
        )
    else:
        require(not p["dice"] and not p["reroll"], "Unused travel dice")
        seconds = ships.rounded_up(base, drive)
    if s["dampers"]:
        seconds *= 2
    play.tick(state, seconds)
    s["position"].update(region=p["region"], point=p["point"])
    for lock in state["space"]["sensors"]["locks"].values():
        if lock["target"] == p["ship"] and lock["region"] != p["region"]:
            lock["pending"] = True
    return dict(seconds=seconds, total=total, source=ships.reference(110))


def resolve_drill(state, s, dice, reroll, mishap):
    v = s["voyage"]
    who = v["pilot"]
    difficulty = v["difficulty"]
    auto = (
        difficulty <= 6
        or ships.focus(state, s, who, "starfarer") >= 1
        and difficulty <= 10
    )
    auto = (
        auto
        or ships.fitted(s, "drill-course-regulator")
        and v["attempts"] == 0
        and v["regulated"]
    )
    if auto:
        require(not dice and not reroll, "Automatic drill takes no check dice")
        total = None
        success = True
    else:
        bonus = (
            ships.skill(state, s, who, "pilot")
            if ships.focus(state, s, who, "starfarer") >= 2
            else 0
        )
        total = ships.skill_roll(
            state, s, who, "pilot", ["int"], dice, reroll, difficulty, bonus
        )
        success = total >= difficulty
    v["attempts"] += 1
    seconds = v["base_seconds"] if success else 0
    outcome = "success" if success else "pending"
    if success:
        require(mishap is None, "Successful drill takes no mishap")
    else:
        require(type(mishap) is dict, "Explicit failed-drill mishap required")
        fields(mishap, "dice choice systems scatter emergence")
        score = ships.ground.dice(mishap["dice"], 3, 6) + ships.skill(
            state, s, who, "pilot"
        )
        if score >= 18:
            success = True
            seconds = v["base_seconds"]
            outcome = "safe-emergence"
        elif score >= 16 and not (
            score == 16 and mishap["choice"] == "recheck"
        ):
            require(
                score != 16 or mishap["choice"] == "double-time",
                "Printed p111 overlaps at16; explicitly select recheck or double-time",
            )
            success = True
            seconds = 2 * v["base_seconds"]
            outcome = "double-time"
        elif score >= 13:
            require(
                score != 16 or mishap["choice"] == "recheck",
                "Ambiguous16 requires explicit choice",
            )
        elif score >= 9:
            seconds = v["base_seconds"]
        elif score >= 6:
            require(len(mishap["systems"]) == 1, "Select one damaged system")
            ships.damage_system(s, mishap["systems"][0])
            seconds = v["base_seconds"]
            if mishap["systems"][0] == "drive":
                score = 3
        elif score >= 4:
            require(
                type(mishap["systems"]) is dict
                and set(mishap["systems"]) == set(s["systems"]),
                "Supply a50-percent d6 for every installed system;1–3 disables it",
            )
            failed = []
            for slot, die in mishap["systems"].items():
                if ships.ground.dice([die], 1, 6) <= 3:
                    failed.append(slot)
                    ships.damage_system(s, slot)
            if "drive" in failed:
                score = 3
            else:
                success = True
                v["destination"] = v["origin"]
                seconds = v["base_seconds"]
                outcome = "origin-emergence"
        if score <= 3:
            radius = ships.ground.dice(mishap["scatter"], 1, 6)
            require(
                mishap["emergence"] in state["space"]["worlds"]
                and sectors.distance(
                    state["space"]["worlds"][mishap["emergence"]],
                    state["space"]["worlds"][v["destination"]],
                )
                <= radius,
                "Explicit emergence must lie within rolled scatter radius",
            )
            for slot in s["systems"]:
                s["systems"][slot] = "destroyed"
            s["dampers"] = False
            success = True
            v["destination"] = mishap["emergence"]
            seconds = v["base_seconds"]
            outcome = "catastrophic-emergence"
    play.tick(state, seconds)
    if success:
        s["position"].update(
            world=v["destination"], region="rim", point="transition-zone"
        )
        s["voyage"] = None
        sensors = state["space"]["sensors"]
        for key, lock in list(sensors["locks"].items()):
            if vessel_world(state, lock["observer"]) != vessel_world(
                state, lock["target"]
            ):
                del sensors["locks"][key]
    return dict(
        total=total,
        difficulty=difficulty,
        outcome=outcome,
        seconds=seconds,
        source=ships.reference(111),
    )


def drill(state, p):
    s = ship_at(state, p["ship"])
    who = p["pilot"]
    ships.officer(state, s, who)
    destination = p["destination"]
    require(
        destination in state["space"]["worlds"]
        and destination != s["position"]["world"],
        "Unknown/identical destination",
    )
    require(
        s["position"]["region"] == "rim"
        and s["derived"]["interstellar"]
        and ships.drive(s) > 0,
        "Drill requires interstellar drive at the system rim",
    )
    require(
        ships.operating_crew(state, s) >= max(3, s["derived"]["min_crew"]),
        "Drill requires minimum crew and three shift crew",
    )
    distance = sectors.distance(
        state["space"]["worlds"][s["position"]["world"]],
        state["space"]["worlds"][destination],
    )
    rated = min(
        7, ships.drive(s) + int(ships.focus(state, s, who, "starfarer") >= 2)
    )
    require(distance <= rated, "Destination outside effective drive range")
    require(s["fuel"] >= 1, "No spike fuel load")
    story.boolean(p["trim"])
    story.boolean(p["rush"])
    difficulty = 7 + distance // 2 + 2 * int(p["trim"]) + 2 * int(p["rush"])
    r = state["space"]["rutters"].get(p["rutter"])
    if r:
        require(
            r["origin"] == s["position"]["world"]
            and r["destination"] == destination
            and r["known"],
            "Rutter does not cover this route",
        )
        age = state["clock"] - r["charted_at"]
        difficulty += (
            -2
            if age < ships.MONTH
            else (
                0
                if age < 12 * ships.MONTH
                else 1 if age <= 60 * ships.MONTH else 2
            )
        )
        if age < 12 * ships.MONTH and ships.fitted(s, "advanced-nav-computer"):
            difficulty -= 2
    else:
        require(p["rutter"] is None, "Unknown rutter")
        difficulty += 6
    effective = rated + int(p["trim"])
    seconds = ships.rounded_up(6 * ships.DAY * distance, effective)
    if ships.focus(state, s, who, "starfarer") >= 2:
        seconds = ships.rounded_up(seconds, 2)
    s["fuel"] -= 1
    s["voyage"] = dict(
        origin=s["position"]["world"],
        destination=destination,
        difficulty=difficulty,
        base_seconds=seconds,
        pilot=who,
        attempts=0,
        regulated=bool(
            r
            and not p["trim"]
            and distance <= 2 * max(0, ships.skill(state, s, who, "pilot"))
        ),
    )
    s["position"].update(region="transit", point="metaspace")
    play.tick(state, 900 if p["rush"] else 1800)
    return resolve_drill(state, s, p["dice"], p["reroll"], p["mishap"])


def apply(state, p):
    kind = p["type"]
    if kind == "enable":
        require(
            state["schema_version"] == 4,
            "Explicit space enable requires schema4",
        )
        state["space"] = empty(p["seed"], p["count"])
        state["schema_version"] = 5
        origin = next(iter(state["space"]["worlds"]))
        state["space"]["locations"] = {
            key: origin for key in state["story"]["places"]
        }
        return dict(
            schema_version=5,
            worlds=len(state["space"]["worlds"]),
            origin_world=origin,
        )
    s = state["space"]
    if kind == "chart":
        require(p["world"] in s["worlds"], "Unknown charted world")
        story.unique(p["fields"])
        s["worlds"][p["world"]]["known_fields"] = list(p["fields"])
    elif kind == "world":
        story.identifier(p["id"])
        sectors.validate_world(p["record"])
        string(p["reason"])
        s["worlds"][p["id"]] = deepcopy(p["record"])
    elif kind == "treasury":
        money(state, p["amount"], "GM award/adjustment: " + p["reason"])
    elif kind == "transfer":
        require(
            p["character"] in state["characters"]
            and p["direction"] in ("deposit", "withdraw"),
            "Unknown wallet transfer",
        )
        integer(p["amount"], 1)
        delta = p["amount"] * (1 if p["direction"] == "deposit" else -1)
        # Replay the existing character wallet action; one canonical owner.
        c = state["characters"][p["character"]]
        state["characters"][p["character"]] = update_character(
            c,
            dict(
                type="credits",
                amount=-delta,
                reason="Company treasury transfer",
            ),
        )
        money(state, delta, "Character transfer: " + p["character"])
    elif kind == "ship":
        story.identifier(p["id"])
        require(
            p["id"] not in s["ships"] and p["world"] in s["worlds"],
            "Duplicate ship/unknown world",
        )
        story.boolean(p["purchase"])
        ship = ships.new_ship(
            p["name"],
            p["blueprint"],
            p["owner"],
            p["world"],
            p["pcs"],
            p["npcs"],
            p["skill"],
            p["attack"],
            p["cp"],
            state["clock"],
        )
        require(
            p["purchase"] == (p["owner"] == "player"),
            "Player ships require paid acquisition; NPC ships are GM rosters",
        )
        if p["purchase"]:
            if p.get("construction", False):
                require(
                    s["worlds"][p["world"]]["shipyard"],
                    "New ship construction requires an available shipyard",
                )
            money(
                state, -ship["derived"]["price"], "Ship purchase: " + p["id"]
            )
            if p.get("construction", False):
                play.tick(state, ship["derived"]["build_seconds"])
        s["ships"][p["id"]] = ship
        ship["maintenance_due"] = state["clock"] + 6 * ships.MONTH
        if ship["crew"]["pcs"]:
            board_party(state, p["id"])
    elif kind == "crew":
        ship = ship_at(state, p["ship"])
        ship["crew"] = {
            key: deepcopy(p[key])
            for key in ("pcs", "npcs", "skill", "attack", "cp")
        }
        if ship["crew"]["pcs"]:
            board_party(state, p["ship"])
    elif kind == "board":
        story.boolean(p["available"])
        require(
            p["available"], "An actual available boarding transfer is required"
        )
        ship = ship_at(state, p["ship"])
        require(
            ship["position"]["region"] == "world",
            "Boarding adapter requires a world port",
        )
        ship["crew"]["pcs"] = list(state["characters"])
        board_party(state, p["ship"])
    elif kind == "disembark":
        story.boolean(p["available"])
        require(
            p["available"], "An actual available landing transfer is required"
        )
        ship = ship_at(state, p["ship"])
        require(
            s["aboard"] == p["ship"]
            and ship["position"]["region"] == "world"
            and p["place"] in s["locations"]
            and s["locations"][p["place"]] == ship["position"]["world"]
            and p["place"] != ship_place(state, p["ship"]),
            "Disembark requires a place in this ship's actual system",
        )
        state["story"]["player"]["location"] = p["place"]
        s["aboard"] = None
        ship["crew"]["pcs"] = []
        if p["place"] not in state["story"]["player"]["visited"]:
            state["story"]["player"]["visited"].append(p["place"])
    elif kind == "place-system":
        string(p["reason"])
        require(
            p["place"] in state["story"]["places"]
            and p["world"] in s["worlds"]
            and all(
                p["place"] != ship_place(state, key) for key in s["ships"]
            ),
            "Place-system association requires an ordinary story place and known system",
        )
        s["locations"][p["place"]] = p["world"]
    elif kind == "stock":
        ship = ship_at(state, p["ship"])
        integer(p["days"])
        integer(p["loads"])
        require(
            ship["position"]["region"] == "world",
            "Purchased stores/fuel require a world port",
        )
        require(type(p["ammunition"]) is dict, "Ammo object required")
        people = ships.crew_size(state, ship)
        cost = 20 * people * p["days"] + 500 * p["loads"]
        ship["stores"] += people * p["days"] * ships.DAY
        ship["fuel"] += p["loads"]
        for slot, count in p["ammunition"].items():
            integer(count)
            require(slot in ship["ammo"], "No ammunition system")
            ship["ammo"][slot] += count
            cost += count * ships.DATA["weapons"].get(
                ship["derived"]["components"][slot], {}
            ).get("ammo_cost", 0)
        if ship["owner"] == "player":
            money(state, -cost, "Consumables: " + p["ship"])
    elif kind == "service":
        require(p["ship"] in s["ships"], "Unknown ship")
        ship = s["ships"][p["ship"]]
        require(
            ship["owner"] == "player" and ship["status"] == "active",
            "Service requires a player-owned surviving hull",
        )
        require(
            s["worlds"][ship["position"]["world"]]["shipyard"]
            and ship["position"]["region"] == "world",
            "Shipyard servicing required",
        )
        money(
            state,
            -ship["derived"]["maintenance_cost"]
            * max(1, ship["maintenance_missed"]),
            "Six-month maintenance: " + p["ship"],
        )
        periods = max(1, ship["maintenance_missed"])
        ship["maintenance_missed"] = 0
        ship["broken"] = False
        ship["breakdown_due"] = None
        duration = (
            (1, 7, 7, 30)[ship["derived"]["class_id"]] * ships.DAY * periods
        )
        ship["maintenance_due"] = state["clock"] + duration + 6 * ships.MONTH
        play.tick(state, duration)
    elif kind == "breakdown-check":
        pending = {
            key: v["breakdown_due"]
            for key, v in s["ships"].items()
            if v["breakdown_due"] is not None and v["status"] == "active"
        }
        require(pending, "No overdue maintenance risk is pending")
        due = min(pending.values())
        expected = {key for key, stamp in pending.items() if stamp == due}
        require(
            type(p["checks"]) is dict and set(p["checks"]) == expected,
            "Supply one d10 for every ship at the earliest monthly risk deadline",
        )
        outcomes = {}
        for key, die in p["checks"].items():
            ships.ground.dice([die], 1, 10)
            ship = s["ships"][key]
            ship["broken"] = die == 1
            ship["breakdown_due"] = (
                None if ship["broken"] else due + ships.MONTH
            )
            outcomes[key] = dict(die=die, broken=ship["broken"])
        play.tick(state, due - state["clock"])
        return dict(checks=outcomes, source=ships.reference(113))
    elif kind == "repair-hull":
        ship = owned(state, p["ship"])
        integer(p["hp"], 1)
        require(
            s["worlds"][ship["position"]["world"]]["shipyard"]
            and ship["position"]["region"] == "world",
            "Hull repair adapter currently requires a shipyard",
        )
        skill = ships.skill(state, ship, p["engineer"], "fix")
        require(
            skill >= 1 and p["hp"] <= ship["derived"]["max_hp"] - ship["hp"],
            "Trained engineer and actual missing hull points required",
        )
        money(state, -1000 * p["hp"], "Hull repair: " + p["ship"])
        duration = ships.rounded_up(p["hp"], skill) * ships.DAY
        play.tick(state, duration)
        ship["hp"] += p["hp"]
        return dict(hp=p["hp"], seconds=duration, source=ships.reference(113))
    elif kind == "cargo":
        ship = owned(state, p["ship"])
        string(p["reason"])
        string(p["name"])
        story.identifier(p["id"])
        integer(p["kg"], 1)
        integer(p["quote"])
        require(
            ship["position"]["region"] == "world",
            "Cargo settlement requires a world port",
        )
        if p["direction"] == "buy":
            require(p["id"] not in ship["cargo"], "Cargo lot already exists")
            money(state, -p["quote"], "GM cargo quote: " + p["reason"])
            ship["cargo"][p["id"]] = dict(
                name=p["name"], kg=p["kg"], basis=p["quote"]
            )
        else:
            require(
                p["direction"] == "sell" and p["id"] in ship["cargo"],
                "Unknown cargo sale",
            )
            lot = ship["cargo"][p["id"]]
            require(
                lot["kg"] == p["kg"] and lot["name"] == p["name"],
                "Sell a complete recorded lot",
            )
            del ship["cargo"][p["id"]]
            money(state, p["quote"], "GM cargo quote: " + p["reason"])
    elif kind == "rutter":
        require(
            p["origin"] in s["worlds"]
            and p["destination"] in s["worlds"]
            and p["origin"] != p["destination"],
            "Invalid rutter endpoints",
        )
        integer(p["charted_at"])
        require(p["charted_at"] <= state["clock"], "Future rutter")
        story.boolean(p["known"])
        key = p["origin"] + ":" + p["destination"]
        s["rutters"][key] = {
            k: deepcopy(p[k])
            for k in ("origin", "destination", "charted_at", "known")
        }
    elif kind == "travel":
        return travel(state, p)
    elif kind == "drill":
        return drill(state, p)
    elif kind == "drill-recheck":
        ship = ship_at(state, p["ship"], False)
        require(ship["voyage"] is not None, "No pending drill")
        return resolve_drill(state, ship, p["dice"], p["reroll"], p["mishap"])
    elif kind == "scoop":
        ship = ship_at(state, p["ship"])
        require(
            ships.fitted(ship, "fuel-scoops")
            and ship["position"]["region"] != "transit",
            "Working fuel scoops/system star required",
        )
        play.tick(state, 4 * ships.DAY)
        ship["fuel"] = ship["derived"]["fuel_capacity"]
    elif kind == "advance":
        integer(p["seconds"])
        string(p["reason"])
        play.tick(state, p["seconds"])
    elif kind == "dampers":
        ship = ship_at(state, p["ship"])
        story.boolean(p["enabled"])
        require(
            ships.fitted(ship, "emissions-dampers"), "Working dampers required"
        )
        ship["dampers"] = p["enabled"]
    elif kind == "scan":
        return scan(state, p)
    elif kind == "pursuit":
        return pursuit(state, p)
    elif kind == "faction":
        return factions.create(
            state,
            *(
                p[k]
                for k in (
                    "id",
                    "name",
                    "ratings",
                    "homeworld",
                    "tags",
                    "governments",
                    "faccreds",
                )
            ),
        )
    elif kind == "asset":
        string(p["reason"])
        return dict(
            cost=factions.add_asset(
                state,
                p["owner"],
                p["id"],
                p["asset_type"],
                p["world"],
                p["permission"],
                False,
            ),
            gm_roster=True,
        )
    elif kind == "faction-turn":
        return factions.turn(state, p)
    elif kind == "faction-adventure":
        string(p["reason"])
        # Explicit GM outcomes of actual adventures, not disguised automatic rules.
        require(
            type(p["changes"]) is list and p["changes"],
            "Adventure outcomes required",
        )
        for c in p["changes"]:
            fields(c, "asset destroyed")
            story.boolean(c["destroyed"])
            require(
                c["destroyed"] and c["asset"] in factions.units(state),
                "Only explicit destruction is supported",
            )
            factions.erase(state, c["asset"])
        story.event(
            state,
            "space-adventure-" + str(state["revision"]),
            "faction-adventure",
            p["reason"],
        )
    else:
        from . import ship_combat

        return ship_combat.apply(state, p)
    return dict(action=kind)


def validate_request(req):
    fields(req, "operation expected_revision at actor payload")
    require(
        req["operation"] == "space" and req["actor"] == "gm",
        "GM space command required",
    )
    integer(req["expected_revision"])
    integer(req["at"])
    require(
        type(req["payload"]) is dict and req["payload"].get("type") in SHAPES,
        "Unknown space action",
    )
    kind = req["payload"]["type"]
    extra = (
        " reactions"
        if kind == "faction-turn" and "reactions" in req["payload"]
        else (
            " construction"
            if kind == "ship" and "construction" in req["payload"]
            else ""
        )
    )
    fields(req["payload"], SHAPES[kind] + extra)
    if extra == " construction":
        story.boolean(req["payload"]["construction"])
    play.json_tree(req["payload"])


def validate(state):
    fields(state, story.ROOT_FIELDS + " space")
    base = deepcopy(state)
    s = base.pop("space")
    base["schema_version"] = 4
    base["commands"] = {
        k: v
        for k, v in base["commands"].items()
        if v["request"].get("operation") != "space"
    }
    for key in s["critical"]:
        require(
            key in base["ground"]["actors"], "Unknown protected crew member"
        )
        # Ship crises have their own deadline, not the personal six-round timer.
        base["ground"]["actors"][key]["down_at"] = state["clock"]
    story.validate_story(base)
    fields(
        s,
        "version treasury sector worlds ships rutters combat factions ledger critical sensors locations aboard",
    )
    require(
        type(s["version"]) is int and s["version"] == 1,
        "Unsupported space version",
    )
    integer(s["treasury"])
    fields(s["sector"], "seed algorithm links")
    string(s["sector"]["seed"])
    string(s["sector"]["algorithm"])
    coords = set()
    for key, w in records(s["worlds"]):
        story.identifier(key)
        sectors.validate_world(w)
        require((w["q"], w["r"]) not in coords, "Overlapping sector worlds")
        coords.add((w["q"], w["r"]))
    require(type(s["sector"]["links"]) is list, "Sector links required")
    links = set()
    for pair in s["sector"]["links"]:
        require(
            type(pair) is list
            and len(pair) == 2
            and pair[0] < pair[1]
            and set(pair) <= set(s["worlds"])
            and tuple(pair) not in links,
            "Invalid/duplicate sector link",
        )
        require(
            sectors.distance(*(s["worlds"][k] for k in pair)) <= 3,
            "Link exceeds core TL4 drive range",
        )
        links.add(tuple(pair))
    aboard = set()
    for key, ship in records(s["ships"]):
        story.identifier(key)
        ships.validate_ship(state, ship)
        require(
            not aboard.intersection(ship["crew"]["pcs"]),
            "PC assigned to multiple ships",
        )
        aboard.update(ship["crew"]["pcs"])
    require(
        type(s["locations"]) is dict
        and set(s["locations"]) == set(state["story"]["places"])
        and set(s["locations"].values()) <= set(s["worlds"]),
        "Every story place requires a canonical sector system",
    )
    if s["aboard"] is None:
        require(
            not aboard,
            "PC crew must share their actual boarded story location",
        )
    else:
        require(
            type(s["aboard"]) is str and s["aboard"] in s["ships"],
            "Unknown party ship",
        )
        ship = s["ships"][s["aboard"]]
        place = ship_place(state, s["aboard"])
        require(
            ship["owner"] == "player"
            and set(ship["crew"]["pcs"]) == set(state["characters"])
            and state["story"]["player"]["location"] == place
            and s["locations"].get(place) == ship["position"]["world"],
            "Shared party location/crew/system mismatch; split parties are unsupported",
        )
    for key, r in records(s["rutters"]):
        fields(r, "origin destination charted_at known")
        require(
            r["origin"] in s["worlds"]
            and r["destination"] in s["worlds"]
            and key == r["origin"] + ":" + r["destination"],
            "Invalid rutter",
        )
        integer(r["charted_at"])
        require(r["charted_at"] <= state["clock"], "Future chart")
        story.boolean(r["known"])
    require(type(s["ledger"]) is list, "Credit ledger required")
    total = 0
    for r in s["ledger"]:
        fields(r, "at credits reason")
        integer(r["at"])
        integer(r["credits"], -(10**18))
        string(r["reason"])
        require(r["at"] <= state["clock"], "Future credit entry")
        total += r["credits"]
    require(total == s["treasury"], "Treasury/ledger mismatch")
    factions.validate(state)
    validate_sensors(state)
    from . import ship_combat

    ship_combat.validate(state)
    for command_id, r in state["commands"].items():
        if r["request"].get("operation") != "space":
            continue
        validate_request(r["request"])
        fields(r["result"], "command_id revision status action result")
        out = r["result"]
        require(
            out["command_id"] == command_id
            and out["status"] == "applied"
            and out["action"] == r["request"]["payload"]["type"],
            "Malformed space receipt",
        )
        integer(out["revision"], 1)
        require(
            out["revision"] == r["request"]["expected_revision"] + 1
            and out["revision"] <= state["revision"],
            "Invalid space receipt revision",
        )
        play.json_tree(out["result"])


def transition(state, command_id, req):
    validate_state(state)
    string(command_id)
    validate_request(req)
    old = state["commands"].get(command_id)
    if old:
        require(
            exact_equal(old["request"], req),
            "Command ID reused with different inputs",
        )
        return deepcopy(state), deepcopy(old["result"])
    require(
        req["expected_revision"] == state["revision"]
        and req["at"] == state["clock"],
        "Stale revision/clock",
    )
    kind = req["payload"]["type"]
    require(
        state["schema_version"] == 5
        or state["schema_version"] == 4
        and kind == "enable",
        "Explicit space activation required",
    )
    require(
        not state["ground"]["combat"],
        "Resolve ground combat before space mutation",
    )
    if state["schema_version"] == 5 and state["space"]["combat"]["active"]:
        require(
            kind
            in ("ship-action", "ship-turn", "disengage", "captain-crisis"),
            "Resolve space turns before other mutations",
        )
    if state["schema_version"] == 5 and any(
        v["pending"] for v in state["space"]["sensors"]["locks"].values()
    ):
        require(
            kind == "scan" and req["payload"]["mode"] == "break",
            "Resolve detection-lock checks after changing region",
        )
    updated = deepcopy(state)
    result = apply(updated, req["payload"])
    for key, ship in updated["space"]["ships"].items():
        place = ship_place(updated, key)
        if place in updated["story"]["places"]:
            updated["space"]["locations"][place] = ship["position"]["world"]
    result["delta"] = dict(
        clock=updated["clock"] - state["clock"],
        treasury=updated["space"]["treasury"]
        - state.get("space", {}).get("treasury", 0),
    )
    updated["revision"] += 1
    receipt = dict(
        command_id=command_id,
        revision=updated["revision"],
        status="applied",
        action=kind,
        result=result,
    )
    updated["commands"][command_id] = dict(
        request=deepcopy(req), result=deepcopy(receipt)
    )
    validate_state(updated)
    return updated, receipt


def execute(root, command_id, req, fault=lambda point: None):
    from .character_commands import sheet
    from .views import derived_files

    root = Path(root)
    state = storage.load(root)
    updated, result = transition(state, command_id, req)
    if updated != state:
        target = storage.inventory(root)
        target["game-state.json"] = storage.encode(updated)
        for who, c in updated["characters"].items():
            target[f"characters/{who}.md"] = sheet(c).encode("utf-8")
        target.update(derived_files(updated))
        storage.commit(root, target, state["revision"], fault)
    return result


def public(state):
    """Fresh allowlist: faction strategy and undisclosed worlds stay private."""
    return dict(
        treasury=state["space"]["treasury"],
        worlds=sectors.public(state["space"]["worlds"]),
        ships={
            key: dict(
                name=s["name"],
                hp=s["hp"],
                max_hp=s["derived"]["max_hp"],
                status=s["status"],
                fuel=s["fuel"],
                stores=s["stores"],
                ammo=deepcopy(s["ammo"]),
                cargo=deepcopy(s["cargo"]),
                systems=deepcopy(s["systems"]),
                broken=s["broken"],
                maintenance_missed=s["maintenance_missed"],
                maintenance_due=s["maintenance_due"],
            )
            for key, s in state["space"]["ships"].items()
            if s["owner"] == "player"
        },
    )


def validate_public(value):
    fields(value, "treasury worlds ships")
    integer(value["treasury"])
    for key, w in records(value["worlds"]):
        story.identifier(key)
        require(
            type(w) is dict
            and set(w)
            <= {
                "name",
                "coordinates",
                "atmosphere",
                "temperature",
                "biosphere",
                "population",
                "tech_level",
                "tags",
            },
            "Unknown public world field",
        )
        for field, v in w.items():
            if field in ("population", "tech_level"):
                integer(v)
            elif field == "coordinates":
                require(
                    type(v) is list and len(v) == 2,
                    "Two public coordinates required",
                )
                for n in v:
                    integer(n)
            elif field == "tags":
                story.unique(v)
                require(
                    set(v) <= {r["name"] for r in ships.DATA["world_tags"]},
                    "Unknown public tag",
                )
            else:
                string(v)
    for key, s in records(value["ships"]):
        story.identifier(key)
        fields(
            s,
            "name hp max_hp status fuel stores ammo cargo systems broken maintenance_missed maintenance_due",
        )
        story.boolean(s["broken"])
        integer(s["maintenance_missed"])
        integer(s["maintenance_due"])
        string(s["name"])
        for field in ("hp", "max_hp", "fuel", "stores"):
            integer(s[field])
        require(
            s["hp"] <= s["max_hp"]
            and s["status"] in ("active", "mortal", "hulk", "destroyed"),
            "Invalid public ship",
        )
        for slot, n in records(s["ammo"]):
            integer(n)
        for slot, v in records(s["systems"]):
            require(
                v in ("working", "disabled", "destroyed"),
                "Invalid public ship system",
            )
        for lot, r in records(s["cargo"]):
            fields(r, "name kg basis")
            string(r["name"])
            integer(r["kg"], 1)
            integer(r["basis"])


def vessel_world(state, key):
    return state["space"]["ships"][key]["position"]["world"]


def ship_place(state, key):
    return "swn-ship-" + story.ref(state, "ship-place", key)


def board_party(state, key):
    s = state["space"]
    ship = s["ships"][key]
    require(
        ship["owner"] == "player"
        and set(ship["crew"]["pcs"]) == set(state["characters"]),
        "The shared party must board one player ship together; split parties are unsupported",
    )
    if s["aboard"] == key:
        return
    require(
        s["aboard"] is None
        and s["locations"].get(state["story"]["player"]["location"])
        == ship["position"]["world"],
        "Boarding cannot move a party from another ship or system",
    )
    place = ship_place(state, key)
    require(
        place not in state["story"]["places"]
        or s["locations"].get(place) == ship["position"]["world"],
        "Conflicting ship story place",
    )
    state["story"]["places"].setdefault(
        place,
        dict(
            name=ship["name"],
            description="The party's shipboard location.",
            visible=True,
        ),
    )
    state["story"]["player"]["location"] = place
    if place not in state["story"]["player"]["visited"]:
        state["story"]["player"]["visited"].append(place)
    s["locations"][place] = ship["position"]["world"]
    s["aboard"] = key
    eid = "space-board-" + str(state["revision"])
    story.event(state, eid, "boarding", "The party boards " + ship["name"])
    story.journal(state, eid, "The party boards " + ship["name"])


def scan(state, p):
    observer = ship_at(state, p["observer"])
    target = ship_at(state, p["target"])
    require(
        p["observer"] != p["target"]
        and vessel_world(state, p["observer"])
        == vessel_world(state, p["target"]),
        "Sensor observer and target must share a system",
    )
    sensors = state["space"]["sensors"]
    key = p["observer"] + ":" + p["target"]
    for field in ("passive", "hiding", "avoid_centers"):
        story.boolean(p[field])
    require(p["mode"] in ("acquire", "break"), "Unknown sensor mode")
    if p["mode"] == "acquire":
        require(
            observer["position"]["region"] == target["position"]["region"]
            and key not in sensors["locks"],
            "New lock requires same region and no existing lock",
        )
        require(
            sensors["cooldowns"].get(key, 0) <= state["clock"],
            "Sensor retry requires24 hours",
        )
    else:
        require(
            key in sensors["locks"] and sensors["locks"][key]["pending"],
            "Break check requires leaving the tracked region",
        )
    # p112 target-size entries modify the target's concealment roll.
    observer_size = (
        4
        if observer["blueprint"]["hull"] == "large-station"
        else observer["derived"]["class_id"]
    )
    at_bonus = (
        observer_size
        - 2 * int(p["passive"])
        + 2 * int(ships.fitted(observer, "survey-sensor-array") > 0)
    )
    de_bonus = (
        -2
        if ships.DATA["hulls"][target["blueprint"]["hull"]]["station"]
        else 3 - target["derived"]["class_id"]
    )
    require(
        p["hiding"] == target["dampers"],
        "Sensor input must match actual active dampers",
    )
    de_bonus += 2 * int(p["avoid_centers"]) + 2 * int(target["dampers"])
    at, de = ships.opposed(
        state,
        observer,
        p["operator"],
        target,
        p["defender"],
        "program",
        ["int"],
        p["dice"],
        p["defense"],
        p["reroll"],
        p["defense_reroll"],
        at_bonus,
        de_bonus,
        False,
    )
    won = at > de
    if won:
        sensors["locks"][key] = dict(
            observer=p["observer"],
            target=p["target"],
            region=target["position"]["region"],
            passive=p["passive"],
            pending=False,
        )
    else:
        sensors["locks"].pop(key, None)
        sensors["cooldowns"][key] = state["clock"] + ships.DAY
    return dict(
        observer_total=at,
        target_total=de,
        locked=won,
        target_knows=won and not p["passive"],
        source=ships.reference(112),
    )


def pursuit(state, p):
    pursuer = ship_at(state, p["pursuer"])
    target = ship_at(state, p["target"])
    key = p["pursuer"] + ":" + p["target"]
    require(
        key in state["space"]["sensors"]["locks"]
        and pursuer["position"]["region"] == target["position"]["region"]
        and vessel_world(state, p["pursuer"])
        == vessel_world(state, p["target"]),
        "Pursuit requires a detection lock and the same region",
    )
    require(
        ships.drive(pursuer) > 0 and ships.drive(target) > 0,
        "Working drives required for pursuit",
    )
    at, de = ships.opposed(
        state,
        pursuer,
        p["pilot"],
        target,
        p["defender"],
        "pilot",
        ["int"],
        p["dice"],
        p["defense"],
        p["reroll"],
        p["defense_reroll"],
        ships.drive(pursuer),
        ships.drive(target),
        True,
    )
    if at >= de:
        pursuer["position"] = deepcopy(target["position"])
    # The source provides a head start, not an automatic new destination.
    head_start = (
        ships.rounded_up(6 * 3600 * ships.drive(target), ships.drive(pursuer))
        if de > at
        else 0
    )
    return dict(
        pursuer_total=at,
        target_total=de,
        engagement=at >= de,
        head_start_seconds=head_start,
        head_start_policy="drive-ratio-v1; GM timing policy beyond the printed drive1-vs2 example",
        source=ships.reference(112),
    )


def validate_sensors(state):
    s = state["space"]["sensors"]
    fields(s, "locks cooldowns")
    for key, r in records(s["locks"]):
        fields(r, "observer target region passive pending")
        require(
            r["observer"] in state["space"]["ships"]
            and r["target"] in state["space"]["ships"]
            and r["observer"] != r["target"]
            and key == r["observer"] + ":" + r["target"]
            and r["region"] in ("world", "site", "rim"),
            "Invalid detection lock",
        )
        story.boolean(r["passive"])
        story.boolean(r["pending"])
    for key, due in records(s["cooldowns"]):
        require(
            key.count(":") == 1
            and all(k in state["space"]["ships"] for k in key.split(":")),
            "Invalid sensor retry pair",
        )
        integer(due)
