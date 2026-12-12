"""Actor-bound fifteen-minute ship turns and explicit crisis outcomes."""

from copy import deepcopy
import re

from . import play, ships, story
from .characters import require
from .characters import SKILLS
from .state import fields, integer, string

GENERAL = ("duty", "above", "crisis")
COSTS = {
    "escape": 4,
    "evasive": 2,
    "pursue": 3,
    "into-fire": 0,
    "support": 0,
    "crash": 2,
    "defeat-ecm": 2,
    "ghost": 2,
    "boost": 2,
    "damage-control": 3,
    "emergency": 3,
    "fire-one": 2,
    "fire-all": 3,
    "target-system": 1,
    "duty": 0,
    "above": 0,
    "crisis": 0,
}
DEPT = {
    "escape": "bridge",
    "evasive": "bridge",
    "pursue": "bridge",
    "into-fire": "captain",
    "support": "captain",
    "crash": "comms",
    "defeat-ecm": "comms",
    "ghost": "comms",
    "boost": "engineering",
    "damage-control": "engineering",
    "emergency": "engineering",
    "fire-one": "gunnery",
    "fire-all": "gunnery",
    "target-system": "gunnery",
}
TURN_FIELDS = "cp closed category actors guns damage_controls evasive ghost speed hit_bonuses escape crises foxer burst_used crisis_round npc_crisis support used target_tokens cp_penalty attacked_by current keep_round crisis_serial"


def battle(state):
    b = state["space"]["combat"]
    require(b["active"], "No active ship engagement")
    return b


def vessel(state, key):
    require(key in state["space"]["ships"], "Unknown ship")
    return state["space"]["ships"][key]


def turn_record():
    return dict(
        cp=0,
        closed=[],
        category={},
        actors={},
        guns={},
        damage_controls=0,
        evasive=0,
        ghost=0,
        speed=0,
        hit_bonuses={},
        escape={},
        crises=[],
        foxer=False,
        burst_used=False,
        crisis_round=0,
        npc_crisis=False,
        support=None,
        used=[],
        target_tokens=0,
        cp_penalty=0,
        attacked_by={},
        current=None,
        keep_round=0,
        crisis_serial=0,
    )


def heads(state, key, values):
    fields(values, "bridge gunnery engineering comms captain")
    for who in values.values():
        ships.officer(state, vessel(state, key), who)
    return deepcopy(values)


def start_turn(state, key, assignments):
    b = battle(state)
    s = vessel(state, key)
    t = b["turns"][key]
    b["heads"][key] = heads(state, key, assignments)
    t.update(
        current=None,
        closed=[],
        category={},
        actors={},
        guns={},
        evasive=0,
        ghost=0,
        speed=0,
        hit_bonuses={},
        foxer=False,
        support=None,
        used=[],
        target_tokens=0,
    )
    t["cp"] = (
        (s["crew"]["cp"] if s["owner"] == "gm" else 0)
        - t["cp_penalty"]
        - 2 * sum(c["kind"] == 6 for c in t["crises"])
    )
    t["cp_penalty"] = 0
    if ships.focus(state, s, b["heads"][key]["captain"], "star-captain"):
        t["cp"] += 2


def begin(state, p):
    from .space import empty_combat

    b = state["space"]["combat"]
    require(not b["active"], "Engagement already active")
    story.unique(p["ships"])
    require(len(p["ships"]) >= 2, "Two ships required")
    require(
        type(p["pilots"]) is dict
        and type(p["initiative"]) is dict
        and type(p["heads"]) is dict
        and set(p["ships"])
        == set(p["pilots"])
        == set(p["initiative"])
        == set(p["heads"]),
        "Each ship needs pilot, initiative and heads",
    )
    positions = []
    scores = {}
    for key in p["ships"]:
        s = vessel(state, key)
        ships.active(s)
        require(
            s["voyage"] is None
            and ships.operating_crew(state, s) >= s["derived"]["min_crew"],
            "Operational, crewed ships required",
        )
        positions.append(s["position"])
        score = ships.ground.dice(
            [p["initiative"][key]], 1, 8
        ) + ships.modifier(state, s, p["pilots"][key], ["int", "dex"])
        scores[key] = score
    require(
        all(v == positions[0] for v in positions),
        "Ships must be in the same system location",
    )
    b = empty_combat()
    state["space"]["combat"] = b
    b["active"] = True
    b["round"] = 1
    b["order"] = sorted(
        p["ships"],
        key=lambda k: (
            -scores[k],
            vessel(state, k)["owner"] != "player",
            p["ships"].index(k),
        ),
    )
    for key in p["ships"]:
        b["heads"][key] = heads(state, key, p["heads"][key])
        b["turns"][key] = turn_record()
        captain = b["heads"][key]["captain"]
        if (
            ships.focus(state, vessel(state, key), captain, "star-captain")
            >= 2
        ):
            # Temporary hull points are tracked separately in the encounter.
            b["turns"][key]["temporary_hp"] = ships.rounded_up(
                vessel(state, key)["derived"]["max_hp"], 5
            )
        else:
            b["turns"][key]["temporary_hp"] = 0
    start_turn(state, b["order"][0], p["heads"][b["order"][0]])
    return dict(
        order=list(b["order"]), initiative=scores, source=ships.reference(114)
    )


def remove_crisis(state, key, c):
    t = battle(state)["turns"][key]
    s = vessel(state, key)
    if c["kind"] == 8:
        slot = c["data"]["system"]
        if s["systems"][slot] == "disabled":
            s["systems"][slot] = "working"
        elif (
            slot == "drive"
            and s["systems"][slot] == "working"
            and s["drive_damage"]
        ):
            s["drive_damage"] -= 1
    for who, protected in list(state["space"]["critical"].items()):
        if protected == dict(ship=key, crisis=c["id"]):
            a = play.actor(state, who)
            a.update(
                condition="stabilized",
                down_at=None,
                recover_at=state["clock"] + 600,
            )
            state["space"]["critical"].pop(who)
    if c in t["crises"]:
        t["crises"].remove(c)


def casualty(state, key, data, crisis):
    s = vessel(state, key)
    fields(data, "victim save npc_heal")
    require(
        data["victim"] in s["crew"]["pcs"],
        "Explicit randomly selected PC victim required",
    )
    who = data["victim"]
    play.require_active(state, who)
    ships.ground.dice([data["save"]], 1, 20)
    passed = (
        data["save"]
        >= state["characters"][who]["record"]["derived"]["saves"]["physical"]
    )
    if passed:
        play.set_hp(state, who, ships.rounded_up(play.hp(state, who), 2))
    else:
        play.set_hp(state, who, 0)
        play.actor(state, who).update(
            condition="dying", down_at=state["clock"], recover_at=None
        )
        state["space"]["critical"][who] = dict(ship=key, crisis=crisis["id"])
        if data["npc_heal"]:
            require(s["crew"]["npcs"] > 0, "No NPC crew to stabilize VIP")
            total = ships.skill_roll(
                state, s, "npc-1", "heal", ["int"], data["npc_heal"], [], 8
            )
            if total >= 8:
                remove_crisis(state, key, crisis)
    return passed


def crisis(state, key, data, extra=False):
    b = battle(state)
    s = vessel(state, key)
    t = b["turns"][key]
    fields(data, "die system cargo_die breach victim mortal")
    kind = ships.ground.dice([data["die"]], 1, 10)
    if not extra:
        require(
            t["crisis_round"] != b["round"],
            "Only one voluntary crisis per round",
        )
        require(
            s["owner"] == "player" or not t["npc_crisis"],
            "NPC ship already accepted its crisis",
        )
        t["crisis_round"] = b["round"]
        t["npc_crisis"] = True
    t["crisis_serial"] += 1
    c = dict(
        id=f"c-{b['round']}-{t['crisis_serial']}-{len(state['commands'])}",
        kind=kind,
        expires=b["round"] + 1,
        data=deepcopy(data),
    )
    t["crises"].append(c)
    if kind == 8:
        ships.damage_system(s, data["system"])
    elif kind == 10:
        if casualty(state, key, data["victim"], c):
            remove_crisis(state, key, c)
    if kind == 2:
        ships.ground.dice([data["cargo_die"]], 1, 10)
    if kind == 7:
        ships.ground.dice(data["breach"], s["derived"]["class_id"] + 1, 10)
    return c["id"]


def hull_damage(state, key, amount, mortal):
    s = vessel(state, key)
    t = battle(state)["turns"][key]
    temporary = min(t["temporary_hp"], amount)
    t["temporary_hp"] -= temporary
    amount -= temporary
    s["hp"] = max(0, s["hp"] - amount)
    if s["hp"]:
        require(mortal is None, "Unused mortal-ship inputs")
        return
    if s["derived"]["class_id"] == 0:
        s["status"] = "destroyed"
        for who in s["crew"]["pcs"]:
            play.set_hp(state, who, 0)
            play.actor(state, who).update(
                condition="dead",
                down_at=None,
                recover_at=None,
                medical_death_at=None,
            )
            state["space"]["critical"].pop(who, None)
        s["crew"]["npcs"] = 0
        s["casualties"] = []
    else:
        fields(mortal, "minutes engineer dice reroll")
        delay = ships.ground.dice(mortal["minutes"], 2, 6) * 60
        total = ships.skill_roll(
            state,
            s,
            mortal["engineer"],
            "fix",
            ["int"],
            mortal["dice"],
            mortal["reroll"],
            10,
        )
        if total >= 10:
            s["status"] = "hulk"
            for slot in s["systems"]:
                s["systems"][slot] = "destroyed"
            s["dampers"] = False
        else:
            s["status"] = "mortal"
            s["mortal_at"] = state["clock"] + delay


def shot(state, key, p, targeted=False, allow_overkill=False):
    fields(
        p,
        "weapon gunner target skill hit damage flak_hit flak_damage warrior system response",
    )
    b = battle(state)
    s = vessel(state, key)
    t = b["turns"][key]
    target = p["target"]
    require(target in b["order"] and target != key, "Invalid ship target")
    require(
        t["escape"].get(target, 0) < 3
        and b["turns"][target]["escape"].get(key, 0) < 3,
        "Ships have escaped each other",
    )
    d = vessel(state, target)
    already_down = d["status"] != "active"
    require(
        not already_down or allow_overkill, "Target is not an operating ship"
    )
    if not already_down:
        ships.active(d)
    dt = b["turns"][target]
    require(
        p["weapon"] in s["derived"]["components"]
        and p["weapon"].startswith("w:")
        and ships.available(s, p["weapon"]),
        "Weapon is unavailable",
    )
    require(
        not any(c["kind"] == 9 for c in t["crises"]),
        "Target Decalibration prevents firing",
    )
    who = p["gunner"]
    auto = re.fullmatch(r"auto-([1-9][0-9]*)", str(who))
    if auto:
        require(
            int(auto.group(1)) <= ships.fitted(s, "auto-targeting-system")
            and p["skill"] == "shoot",
            "Working bound auto-targeting system required",
        )
        record = None
    else:
        record = ships.officer(state, s, who)
    require(
        s["owner"] == "gm"
        or who not in t["actors"]
        or t["actors"][who] == "gunnery",
        "Gunner already acted in another department",
    )
    require(
        who not in t["guns"] or t["guns"][who] == p["weapon"],
        "Gunner can man only one weapon per round",
    )
    t["guns"][who] = p["weapon"]
    t["actors"][who] = "gunnery"
    r = ships.DATA["weapons"][s["derived"]["components"][p["weapon"]]]
    require(
        p["skill"] == "shoot"
        or p["skill"] == "pilot"
        and s["derived"]["class_id"] == 0,
        "Invalid ship gunnery skill",
    )
    if r["ammo"]:
        require(s["ammo"][p["weapon"]] > 0, "No ammunition")
        s["ammo"][p["weapon"]] -= 1
    attr = 0 if auto else ships.modifier(state, s, who, ["int", "dex"])
    rank = 0 if auto else ships.skill(state, s, who, p["skill"])
    weapon_skill = -2 if record and rank < 0 else rank
    bonus = (
        (
            record["derived"]["attack_bonus"]
            if record
            else 2 if auto else s["crew"]["attack"]
        )
        + attr
        + weapon_skill
        - s["maintenance_missed"]
        + t["hit_bonuses"].get(target, 0)
    )
    qualities = r["qualities"]
    cls = d["derived"]["class_id"]
    hit = ships.ground.dice([p["hit"]], 1, 20)
    raw = ships.dice(p["damage"], r["damage"]) + attr
    if "flak" in qualities and cls == 0:
        hit = max(hit, ships.ground.dice([p["flak_hit"]], 1, 20))
        raw = max(raw, ships.dice(p["flak_damage"], r["damage"]) + attr)
    else:
        require(
            p["flak_hit"] is None and not p["flak_damage"], "Unused Flak dice"
        )
    if already_down:
        require(
            not p["warrior"]
            and p["response"]
            == dict(burst=False, gravity=None, crisis=None, mortal=None),
            "Unused defenses/luck after a prior shot disabled this volley target",
        )
        return dict(
            hit=False,
            damage=0,
            overkill=True,
            raw=max(0, raw),
            source=ships.reference(115),
        )
    if "clumsy" in qualities and cls == 0:
        bonus -= 4
    if "cloud" in qualities:
        require(
            cls == 0 and t["attacked_by"].get(target, -1) >= b["round"] - 1,
            "Cloud weapons affect fighters that attacked this ship in the last round",
        )
    dt["attacked_by"][key] = b["round"]
    if targeted:
        require(p["system"] in d["systems"], "Select a vulnerable system")
        bonus -= 4
        raw = ships.rounded_up(max(0, raw), 2)
    else:
        require(p["system"] is None, "Target Systems token required")
    story.boolean(p["warrior"])
    if p["warrior"]:
        require(
            record
            and record["class"] == "warrior"
            and who not in b["warrior_used"],
            "Warrior ability unavailable",
        )
        b["warrior_used"].append(who)
    ac = (
        d["derived"]["ac"] + dt["evasive"] + dt["ghost"] + 2 * int(dt["foxer"])
    )
    if r["ammo"] and ships.fitted(d, "point-defense-lasers"):
        ac += 2
    hit_ok = p["warrior"] or hit + bonus >= ac
    armor = d["derived"]["armor"] // (
        2 ** sum(c["kind"] == 1 for c in dt["crises"])
    )
    ap = max(
        0,
        r["ap"] - 5 * int(ships.fitted(d, "hardened-polyceramic-overlay") > 0),
    )
    damage = max(0, raw - max(0, armor - ap)) if hit_ok else 0
    response = p["response"]
    fields(
        response,
        "burst gravity crisis mortal"
        + (" captain" if "captain" in response else "")
        + (" foxer" if "foxer" in response else ""),
    )
    if response.get("foxer", False):
        slot = next(
            (
                slot
                for slot, k in d["derived"]["components"].items()
                if k == "foxer-drones" and ships.available(d, slot)
            ),
            None,
        )
        require(
            slot is not None and d["ammo"][slot] > 0 and not dt["foxer"],
            "Foxer defense unavailable/already active",
        )
        d["ammo"][slot] -= 1
        dt["foxer"] = True
        ac += 2
        hit_ok = p["warrior"] or hit + bonus >= ac
        damage = max(0, raw - max(0, armor - ap)) if hit_ok else 0
    if p["warrior"]:
        require(
            hit + bonus < ac,
            "Warrior luck must turn a missed attack into a hit",
        )
    story.boolean(response["burst"])
    if response["burst"]:
        require(
            hit_ok
            and ships.fitted(d, "burst-ecm-generator")
            and not dt["burst_used"],
            "Burst ECM unavailable",
        )
        dt["burst_used"] = True
        hit_ok = False
        damage = 0
    if ships.fitted(d, "grav-eddy-displacer") and hit_ok:
        if ships.ground.dice([response["gravity"]], 1, 6) == 1:
            hit_ok = False
            damage = 0
    else:
        require(response["gravity"] is None, "Unused gravity defense die")
    crisis_id = None
    if response["crisis"] is not None:
        require(hit_ok, "Crisis requires an incoming hit")
        captain = response.get("captain", False)
        story.boolean(captain)
        if captain:
            chief = b["heads"][target]["captain"]
            ships.officer(state, d, chief)
            require(
                d["owner"] == "player"
                and dt["keep_round"] != b["round"]
                and dt["category"].get("captain") != "general"
                and (
                    chief not in dt["actors"]
                    or dt["actors"][chief] == "captain"
                ),
                "Captain Instant action unavailable",
            )
            dt["used"].append("keep-together")
            dt["keep_round"] = b["round"]
            dt["category"]["captain"] = "department"
            dt["actors"][chief] = "captain"
        crisis_id = crisis(state, target, response["crisis"], captain)
        damage = 0
        hit_ok = False
    if damage:
        if targeted:
            ships.damage_system(d, p["system"])
        hull_damage(state, target, damage, response["mortal"])
    else:
        require(response["mortal"] is None, "Unused mortal inputs")
    return dict(
        hit_roll=hit,
        bonus=bonus,
        ac=ac,
        hit=bool(hit_ok),
        raw=max(0, raw),
        armor=armor,
        ap=ap,
        damage=damage,
        crisis=crisis_id,
        source=ships.reference(115),
    )


def act(state, p):
    b = battle(state)
    key = b["order"][b["index"]]
    s = vessel(state, key)
    ships.active(s)
    t = b["turns"][key]
    dept = p["department"]
    kind = p["action"]
    o = p["inputs"]
    require(
        dept in ships.DEPARTMENTS and dept not in t["closed"],
        "Department already closed/unknown",
    )
    if (
        s["owner"] == "player"
        and t["current"] is not None
        and t["current"] != dept
        and t["current"] not in t["closed"]
    ):
        t["closed"].append(t["current"])
    t["current"] = dept
    who = b["heads"][key][dept]
    if kind == "close":
        fields(o, "")
        t["closed"].append(dept)
        return dict(closed=dept)
    if kind == "neglect":
        fields(o, "acting_department")
        other = o["acting_department"]
        require(
            s["owner"] == "player"
            and other in ships.DEPARTMENTS
            and other != dept
            and b["heads"][key][other] == who,
            "Neglected departments must share a head",
        )
        require(
            who not in t["actors"] or t["actors"][who] == other,
            "Head already chose another active department",
        )
        t["actors"][who] = other
        t["cp"] += 1
        t["closed"].append(dept)
        return dict(cp=t["cp"])
    require(
        kind in COSTS and (kind in GENERAL or DEPT[kind] == dept),
        "Action belongs to another department",
    )
    ships.officer(state, s, who)
    require(
        s["owner"] == "gm"
        or who not in t["actors"]
        or t["actors"][who] == dept,
        "Head cannot act in multiple departments",
    )
    category = "general" if kind in GENERAL else "department"
    require(
        dept not in t["category"]
        or t["category"][dept] == category == "department",
        "General actions are exclusive",
    )
    t["category"][dept] = category
    t["actors"][who] = dept
    if s["owner"] == "gm":
        require(
            kind not in ("duty", "above")
            and (kind in GENERAL or dept != "captain"),
            "Simplified NPC ships cannot generate CP or take Captain actions",
        )
    if dept == "bridge" and kind not in GENERAL:
        require(
            ships.available(s, "drive")
            and not any(c["kind"] == 4 for c in t["crises"]),
            "Bridge actions disabled",
        )
    cost = COSTS[kind]
    if t["support"] == dept:
        cost = max(0, cost - 2)
        t["support"] = None
    require(t["cp"] >= cost or cost == 0, "Insufficient command points")
    t["cp"] -= cost
    result = {}
    if kind == "duty":
        fields(o, "reason")
        string(o["reason"])
        require(
            b["previous_duties"].get(who)
            != dict(round=b["round"] - 1, text=o["reason"]),
            "Do Your Duty must differ from the last round",
        )
        b["previous_duties"][who] = dict(round=b["round"], text=o["reason"])
        t["cp"] += 1
    elif kind in ("above", "crisis"):
        fields(
            o,
            "skill attribute dice reroll reason difficulty crisis"
            + (" aids" if "aids" in o else ""),
        )
        string(o["reason"])
        require(
            o["attribute"] in ("str", "dex", "con", "int", "wis", "cha"),
            "Unknown attribute",
        )
        require(o["skill"] in SKILLS, "Unknown skill")
        difficulty = 9 if kind == "above" else o["difficulty"]
        integer(difficulty, 8)
        require(difficulty <= 12, "Crisis difficulty must be8–12")
        aid_bonus = 0
        require(type(o.get("aids", [])) is list, "Aid attempts must be a list")
        for aid in o.get("aids", []):
            require(
                kind == "crisis",
                "This adapter binds helpers to crisis response",
            )
            fields(aid, "department skill attribute dice reroll reason")
            ad = aid["department"]
            require(
                ad in ships.DEPARTMENTS
                and ad != dept
                and ad not in t["closed"]
                and ad not in t["category"],
                "Aid requires an unused department",
            )
            aw = b["heads"][key][ad]
            require(
                aw != who and aw not in t["actors"],
                "A helper must spend their own general action",
            )
            require(
                aid["skill"] in SKILLS
                and aid["attribute"]
                in ("str", "dex", "con", "int", "wis", "cha"),
                "Unknown aid skill/attribute",
            )
            string(aid["reason"])
            check = ships.skill_roll(
                state,
                s,
                aw,
                aid["skill"],
                [aid["attribute"]],
                aid["dice"],
                aid["reroll"],
                difficulty,
            )
            aid_bonus = max(aid_bonus, int(check >= difficulty))
            t["closed"].append(ad)
            t["category"][ad] = "general"
            t["actors"][aw] = ad
        total = ships.skill_roll(
            state,
            s,
            who,
            o["skill"],
            [o["attribute"]],
            o["dice"],
            o["reroll"],
            difficulty,
            aid_bonus,
        )
        if kind == "above":
            require(
                o["difficulty"] == 9 and o["crisis"] is None,
                "Above and Beyond uses DC9",
            )
            t["cp"] += (
                ships.skill(state, s, who, o["skill"]) + 1
                if total >= 9
                else -1
            )
        elif total >= difficulty:
            found = next(
                (c for c in t["crises"] if c["id"] == o["crisis"]), None
            )
            require(found is not None or o["crisis"] is None, "Unknown crisis")
            if found is not None:
                remove_crisis(state, key, found)
        result = dict(
            total=total, difficulty=difficulty, success=total >= difficulty
        )
    elif kind == "target-system":
        fields(o, "")
        t["target_tokens"] += 1
    elif kind in ("fire-one", "fire-all"):
        fields(o, "shots targeted")
        story.boolean(o["targeted"])
        require(type(o["shots"]) is list and o["shots"], "Shots required")
        if kind == "fire-one":
            require(
                len({v["weapon"] for v in o["shots"]}) == 1,
                "Fire One Weapon fires one weapon",
            )
        else:
            require(
                not o["targeted"]
                and {v["weapon"] for v in o["shots"]}
                == {
                    slot
                    for slot in s["systems"]
                    if slot.startswith("w:") and ships.available(s, slot)
                },
                "Fire All Guns fires every working weapon once",
            )
        for slot in {v["weapon"] for v in o["shots"]}:
            require(
                slot in s["derived"]["components"] and slot.startswith("w:"),
                "Unknown fired weapon",
            )
            r = ships.DATA["weapons"][s["derived"]["components"][slot]]
            shots = [v for v in o["shots"] if v["weapon"] == slot]
            if "cloud" in r["qualities"]:
                eligible = {
                    enemy
                    for enemy, stamp in t["attacked_by"].items()
                    if stamp >= b["round"] - 1
                    and vessel(state, enemy)["status"] == "active"
                    and vessel(state, enemy)["derived"]["class_id"] == 0
                }
                require(
                    len(shots) == len(eligible)
                    and {v["target"] for v in shots} == eligible,
                    "Cloud attack must cover every eligible fighter once",
                )
            else:
                require(len(shots) == 1, "Weapon fires once per fire action")
        if o["targeted"]:
            require(t["target_tokens"] > 0, "No Target Systems token")
            t["target_tokens"] -= 1
        for q in o["shots"]:
            require(q["target"] in b["order"], "Unknown volley target")
            ships.active(vessel(state, q["target"]))
        result = dict(
            shots=[
                shot(state, key, q, o["targeted"], True) for q in o["shots"]
            ]
        )
    elif kind in ("evasive", "ghost", "boost", "damage-control", "emergency"):
        fields(o, "dice reroll system")
        name = (
            "pilot"
            if kind == "evasive"
            else "program" if kind == "ghost" else "fix"
        )
        difficulty = (
            9
            if kind in ("evasive", "ghost")
            else 7 + t["damage_controls"] if kind == "damage-control" else 8
        )
        if kind == "damage-control":
            t["damage_controls"] += 1
        if kind in ("evasive", "ghost"):
            require(kind not in t["used"], "Maneuver once per round")
            t["used"].append(kind)
        total = ships.skill_roll(
            state,
            s,
            who,
            name,
            ["int", "dex"] if kind == "evasive" else ["int"],
            o["dice"],
            o["reroll"],
            difficulty,
        )
        if total >= difficulty:
            if kind in ("evasive", "ghost"):
                t[kind] = ships.skill(state, s, who, name)
            elif kind == "boost":
                t["speed"] += 2
            elif kind == "damage-control":
                s["hp"] = min(
                    s["derived"]["max_hp"],
                    s["hp"]
                    + max(0, ships.skill(state, s, who, "fix"))
                    * (2, 3, 4, 6)[s["derived"]["class_id"]],
                )
            else:
                require(
                    o["system"] in s["systems"]
                    and s["systems"][o["system"]] != "destroyed",
                    "Destroyed/unknown system cannot be repaired",
                )
                if o["system"] == "drive" and s["drive_damage"]:
                    s["drive_damage"] -= 1
                else:
                    require(
                        s["systems"][o["system"]] == "disabled",
                        "System does not need emergency repair",
                    )
                    s["systems"][o["system"]] = "working"
        result = dict(
            total=total, difficulty=difficulty, success=total >= difficulty
        )
    elif kind in ("crash", "defeat-ecm", "escape", "pursue"):
        fields(o, "target defender dice defense reroll defense_reroll")
        target = o["target"]
        require(
            target in b["order"] and target != key, "Invalid opposed target"
        )
        ds = vessel(state, target)
        ships.active(ds)
        dt = b["turns"][target]
        name = "program" if kind in ("crash", "defeat-ecm") else "pilot"
        attrs = ["int"] if name == "program" else ["int", "dex"]
        tie_own = (
            who in state["characters"]
            and o["defender"] not in state["characters"]
        )
        own_bonus = other_bonus = 0
        if name == "pilot":
            if kind == "escape":
                speeds = {
                    k: vessel(state, k)["derived"]["speed"]
                    + b["turns"][k]["speed"]
                    for k in b["order"]
                    if k != key
                    and vessel(state, k)["status"] == "active"
                    and t["escape"].get(k, 0) < 3
                }
                require(
                    speeds and speeds[target] == max(speeds.values()),
                    "Escape must oppose fastest remaining enemy",
                )
            # skill_roll already applies negative Speed on every Pilot test.
            own_bonus = max(0, ships.current_speed(state, s))
            other_bonus = max(0, ships.current_speed(state, ds))
        total, defense = ships.opposed(
            state,
            s,
            who,
            ds,
            o["defender"],
            name,
            attrs,
            o["dice"],
            o["defense"],
            o["reroll"],
            o["defense_reroll"],
            own_bonus,
            other_bonus,
            tie_own,
        )
        won = (
            total > defense
            or total == defense
            and who in state["characters"]
            and o["defender"] not in state["characters"]
        )
        if won:
            if kind == "crash":
                dt["cp_penalty"] = max(
                    dt["cp_penalty"], max(0, ships.skill(state, s, who, name))
                )
            elif kind == "defeat-ecm":
                t["hit_bonuses"][target] = 2 * ships.skill(state, s, who, name)
            elif kind == "escape":
                for other in b["order"]:
                    if other != key:
                        t["escape"][other] = t["escape"].get(other, 0) + 1
            else:
                dt["escape"][key] = max(0, dt["escape"].get(key, 0) - 1)
        result = dict(total=total, opposed=defense, success=won)
    elif kind == "support":
        fields(o, "department")
        require(
            "support" not in t["used"]
            and o["department"] in ships.DEPARTMENTS,
            "Support once per round",
        )
        t["used"].append("support")
        t["support"] = o["department"]
    elif kind == "into-fire":
        fields(o, "crisis")
        require(
            kind not in t["used"] and o["crisis"]["die"] == 3,
            "Into the Fire requires Crew Lost, once per round",
        )
        t["used"].append(kind)
        crisis(state, key, o["crisis"], True)
        t["cp"] += ships.skill(state, s, who, "lead") + 1
    if category == "general":
        t["closed"].append(dept)
    return dict(
        ship=key,
        action=kind,
        cp=t["cp"],
        result=result,
        source=ships.reference(117),
    )


def expire(state):
    b = battle(state)
    for key, t in b["turns"].items():
        s = vessel(state, key)
        if s["status"] != "active":
            continue
        for c in list(t["crises"]):
            if c["expires"] > b["round"] or c["kind"] not in (2, 3, 5, 7):
                continue
            data = c["data"]
            if c["kind"] == 2:
                pct = data["cargo_die"]
                for lot in list(s["cargo"]):
                    item = s["cargo"][lot]
                    item["kg"] -= ships.rounded_up(item["kg"] * pct, 10)
                    if not item["kg"]:
                        del s["cargo"][lot]
            elif c["kind"] == 5:
                s["fuel"] = 0
            elif c["kind"] == 7:
                hull_damage(state, key, sum(data["breach"]), data["mortal"])
            elif s["crew"]["npcs"]:
                loss = min(
                    s["crew"]["npcs"],
                    ships.rounded_up(
                        ships.DATA["hulls"][s["blueprint"]["hull"]][
                            "crew_max"
                        ],
                        10,
                    ),
                )
                s["crew"]["npcs"] -= loss
                dead = ships.rounded_up(loss, 2)
                if ships.fitted(s, "extended-medbay"):
                    dead = ships.rounded_up(dead, 2)
                if loss - dead:
                    s["casualties"].append(
                        dict(
                            count=loss - dead,
                            returns_at=state["clock"] + 7 * ships.DAY,
                        )
                    )
            else:
                casualty(state, key, data["victim"], c)
                # The crew casualty now has the explicit ship-turn deadline.
                continue
            remove_crisis(state, key, c)


def end_turn(state, p):
    b = battle(state)
    key = b["order"][b["index"]]
    for who, protection in list(state["space"]["critical"].items()):
        if protection["ship"] == key:
            play.actor(state, who).update(
                condition="dead", down_at=None, recover_at=None
            )
            state["space"]["critical"].pop(who)
            t = b["turns"][key]
            t["crises"] = [
                c for c in t["crises"] if c["id"] != protection["crisis"]
            ]
    # Unused departments pass; their unused CP is discarded.
    b["turns"][key]["cp"] = 0
    for _ in range(len(b["order"])):
        b["index"] += 1
        if b["index"] >= len(b["order"]):
            b["index"] = 0
            play.tick(state, 900)
            expire(state)
            b["round"] += 1
        nxt = b["order"][b["index"]]
        if vessel(state, nxt)["status"] == "active":
            start_turn(state, nxt, p["heads"])
            return dict(ship=nxt, round=b["round"], clock=state["clock"])
    return finish(state, "No operational ships remain")


def finish(state, reason):
    from .space import empty_combat

    b = battle(state)
    string(reason)
    for key, t in b["turns"].items():
        for c in list(t["crises"]):
            remove_crisis(state, key, c)
    state["space"]["combat"] = empty_combat()
    return dict(ended=True, reason=reason, source=ships.reference(118))


def apply(state, p):
    if p["type"] == "captain-crisis":
        b = battle(state)
        key = p["ship"]
        require(key in b["heads"], "Unknown ship in engagement")
        s = vessel(state, key)
        who = b["heads"][key]["captain"]
        ships.officer(state, s, who)
        string(p["reason"])
        require(
            ships.focus(state, s, who, "star-captain") >= 2
            and who not in b["captain_used"],
            "Star Captain2 Instant resolve unavailable",
        )
        found = next(
            (c for c in b["turns"][key]["crises"] if c["id"] == p["crisis"]),
            None,
        )
        require(found is not None, "Unknown crisis")
        b["captain_used"].append(who)
        remove_crisis(state, key, found)
        return dict(resolved=p["crisis"], source=ships.reference(22))
    if p["type"] == "engage":
        return begin(state, p)
    if p["type"] == "ship-action":
        return act(state, p)
    if p["type"] == "ship-turn":
        return end_turn(state, p)
    return finish(state, p["reason"])


def validate(state):
    from .space import empty_combat

    b = state["space"]["combat"]
    fields(
        b,
        "active round order index heads turns expert_used warrior_used previous_duties captain_used",
    )
    story.boolean(b["active"])
    if not b["active"]:
        require(
            b == empty_combat() and not state["space"]["critical"],
            "Inactive ship combat must be empty",
        )
        return
    integer(b["round"], 1)
    integer(b["index"])
    story.unique(b["order"])
    require(
        len(b["order"]) >= 2
        and b["index"] < len(b["order"])
        and set(b["order"]) <= set(state["space"]["ships"])
        and set(b["heads"]) == set(b["turns"]) == set(b["order"]),
        "Malformed ship turn order",
    )
    for name in ("expert_used", "warrior_used", "captain_used"):
        story.unique(b[name])
        require(
            set(b[name]) <= set(state["characters"]),
            "Unknown class ability user",
        )
    require(type(b["previous_duties"]) is dict, "Duty history required")
    for who, reason in b["previous_duties"].items():
        string(who)
        fields(reason, "round text")
        integer(reason["round"], 1)
        string(reason["text"])
    for key, t in b["turns"].items():
        fields(b["heads"][key], "bridge gunnery engineering comms captain")
        s = vessel(state, key)
        for who in b["heads"][key].values():
            require(
                who in s["crew"]["pcs"]
                or type(who) is str
                and who.startswith("npc-")
                and who[4:].isdigit(),
                "Unknown department head",
            )
        fields(t, TURN_FIELDS + " temporary_hp")
        require(
            t["current"] is None or t["current"] in ships.DEPARTMENTS,
            "Invalid active department",
        )
        integer(t["cp"], -1000)
        for field in (
            "damage_controls",
            "crisis_round",
            "target_tokens",
            "cp_penalty",
            "temporary_hp",
            "keep_round",
            "crisis_serial",
        ):
            integer(t[field])
        for field in ("evasive", "ghost", "speed"):
            integer(t[field], -1)
        for field in ("foxer", "burst_used", "npc_crisis"):
            story.boolean(t[field])
        story.unique(t["closed"])
        story.unique(t["used"])
        require(
            set(t["closed"]) <= set(ships.DEPARTMENTS)
            and type(t["category"]) is dict
            and set(t["category"]) <= set(ships.DEPARTMENTS)
            and set(t["category"].values()) <= {"general", "department"},
            "Invalid department action category",
        )
        for field in (
            "actors",
            "guns",
            "hit_bonuses",
            "escape",
            "attacked_by",
        ):
            require(type(t[field]) is dict, "Turn mapping required")
        require(
            set(t["actors"].values()) <= set(ships.DEPARTMENTS),
            "Invalid actor department",
        )
        for who, slot in t["guns"].items():
            require(
                slot in s["systems"] and slot.startswith("w:"),
                "Invalid assigned gun",
            )
        for field in ("hit_bonuses", "escape", "attacked_by"):
            require(set(t[field]) <= set(b["order"]), "Unknown opposed ship")
            for val in t[field].values():
                integer(val, -10 if field == "hit_bonuses" else 0)
        require(
            t["support"] is None or t["support"] in ships.DEPARTMENTS,
            "Invalid supported department",
        )
        require(type(t["crises"]) is list, "Crisis list required")
        ids = set()
        for c in t["crises"]:
            fields(c, "id kind expires data")
            string(c["id"])
            require(c["id"] not in ids, "Duplicate crisis")
            ids.add(c["id"])
            integer(c["kind"], 1)
            require(c["kind"] <= 10, "Invalid crisis")
            integer(c["expires"], 1)
            play.json_tree(c["data"])
    require(
        type(state["space"]["critical"]) is dict, "Critical crew map required"
    )
    for who, p in state["space"]["critical"].items():
        fields(p, "ship crisis")
        require(
            p["ship"] in b["order"]
            and who in vessel(state, p["ship"])["crew"]["pcs"]
            and play.actor(state, who)["condition"] == "dying"
            and any(
                c["id"] == p["crisis"] and c["kind"] in (3, 10)
                for c in b["turns"][p["ship"]]["crises"]
            ),
            "Invalid ship-crisis casualty",
        )
