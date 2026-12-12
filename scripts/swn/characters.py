"""Deterministic human character construction; Revised Free Edition."""

import json
from copy import deepcopy
from math import ceil
from pathlib import Path

from .state import fields, integer, string

DATA = json.loads(
    Path(__file__).with_name("character-data.json").read_text(encoding="utf-8")
)
ATTRS = DATA["attributes"]
SKILLS = DATA["skills"]
PSYCHIC = DATA["psychic_skills"]
COMBAT = ["punch", "shoot", "stab"]
NONCOMBAT = [s for s in SKILLS if s not in COMBAT]
CLASSES = ["expert", "psychic", "warrior", "adventurer"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact_equal(left, right):
    """Python numeric equality must not accept bool/float in integer fields."""
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return left.keys() == right.keys() and all(
            exact_equal(left[k], right[k]) for k in left
        )
    if type(left) is list:
        return len(left) == len(right) and all(
            exact_equal(a, b) for a, b in zip(left, right)
        )
    return left == right


def sequence(value):
    require(type(value) is list, "Expected list")
    return value


def die(value, sides=6):
    integer(value, 1)
    require(value <= sides, "Die outside range")
    return value


def modifier(score):
    integer(score, 3)
    require(score <= 18, "Attribute above human maximum")
    return (
        -2
        if score == 3
        else (
            -1 if score <= 7 else 0 if score <= 13 else 1 if score <= 17 else 2
        )
    )


def parts(spec):
    require(spec["class"] in CLASSES, "Unsupported class")
    partials = sequence(spec["partials"])
    require(
        all(type(p) is str for p in partials), "Partial class strings required"
    )
    if spec["class"] == "adventurer":
        require(
            len(partials) == 2
            and len(set(partials)) == 2
            and set(partials) <= {"expert", "psychic", "warrior"},
            "Choose two different partial classes",
        )
        return list(partials)
    require(not partials, "Only Adventurers choose partials")
    return [spec["class"]]


def matches(token, chosen):
    if type(chosen) is not str:
        return False
    if token == "any":
        return chosen in SKILLS
    if token == "combat":
        return chosen in COMBAT
    if token == "noncombat":
        return chosen in NONCOMBAT
    if token == "psychic":
        return chosen in PSYCHIC
    return chosen in token.split("|")


def attributes(spec):
    method = spec.get("method") if type(spec) is dict else None
    if method == "array":
        fields(spec, "method values")
        fields(spec["values"], " ".join(ATTRS))
        require(
            all(type(v) is int for v in spec["values"].values()),
            "Integer attributes required",
        )
        require(
            sorted(spec["values"].values()) == [7, 9, 10, 11, 12, 14],
            "Invalid standard array",
        )
        return deepcopy(spec["values"])
    fields(spec, "method dice replace")
    require(method == "rolled", "Unknown attribute generation method")
    rolls = sequence(spec["dice"])
    require(len(rolls) == 6, "Six ordered 3d6 rolls required")
    result = {}
    for key, roll in zip(ATTRS, rolls):
        require(len(sequence(roll)) == 3, "Three dice per attribute")
        result[key] = sum(die(v) for v in roll)
    if spec["replace"] is not None:
        require(spec["replace"] in ATTRS, "Unknown replacement attribute")
        result[spec["replace"]] = 14
    return result


def skill_pick(skills, chosen, replacements):
    require(chosen in SKILLS + PSYCHIC, "Unknown skill")
    if skills.get(chosen, -1) == 1:
        require(
            chosen not in PSYCHIC and replacements,
            "Overflow needs explicit mundane replacement",
        )
        chosen = replacements.pop(0)
        require(
            chosen in SKILLS and skills.get(chosen, -1) < 1,
            "Invalid replacement",
        )
    require(skills.get(chosen, -1) < 1, "Creation skill exceeds level 1")
    skills[chosen] = skills.get(chosen, -1) + 1


def background(spec, scores, skills, replacements):
    fields(spec, "id method free choices rolls")
    require(spec["id"] in DATA["backgrounds"], "Unsupported background")
    row = DATA["backgrounds"][spec["id"]]
    require(matches(row["free"], spec["free"]), "Wrong background free skill")
    skill_pick(skills, spec["free"], replacements)
    choices, rolls = sequence(spec["choices"]), sequence(spec["rolls"])
    if spec["method"] in ("quick", "choose"):
        require(
            len(choices) == 2 and not rolls, "Two explicit choices required"
        )
        for index, chosen in enumerate(choices):
            allowed = (
                [row["quick"][index]]
                if spec["method"] == "quick"
                else [t for t in row["learning"] if t != "any"]
            )
            require(
                any(matches(token, chosen) for token in allowed),
                "Skill not on permitted Learning/Quick list",
            )
            skill_pick(skills, chosen, replacements)
        return
    require(
        spec["method"] == "roll" and not choices and 1 <= len(rolls) <= 3,
        "One to three explicit background rolls required",
    )
    for roll in rolls:
        fields(roll, "table die choice")
        require(
            roll["table"] in ("growth", "learning"), "Unknown background table"
        )
        token = row[roll["table"]][
            die(roll["die"], 6 if roll["table"] == "growth" else 8) - 1
        ]
        if token in ("stat", "physical", "mental"):
            allocation = roll["choice"]
            require(
                type(allocation) is dict and allocation,
                "Attribute allocation required",
            )
            allowed = (
                ATTRS
                if token == "stat"
                else ATTRS[:3] if token == "physical" else ATTRS[3:]
            )
            require(
                set(allocation) <= set(allowed), "Wrong growth attribute group"
            )
            for key, value in allocation.items():
                integer(value, 1)
                scores[key] += value
                require(scores[key] <= 18, "Growth exceeds 18")
            require(
                sum(allocation.values()) == (1 if token == "stat" else 2),
                "Wrong growth amount",
            )
        else:
            require(
                matches(token, roll["choice"]), "Wrong rolled skill choice"
            )
            skill_pick(skills, roll["choice"], replacements)


def focus_key(pick):
    return pick["id"] + (
        ":" + pick["skill"] if pick["id"] == "specialist" else ""
    )


def gain_focus(record, pick, creation=False, replacements=None):
    require(type(pick) is dict, "Focus grant object required")
    fields(
        {k: v for k, v in pick.items() if k != "redirect"},
        "id skill background_approved",
    )
    redirect = pick.get("redirect")
    require(
        not creation or redirect is None,
        "No advancement redirect during creation",
    )
    require(
        type(pick["background_approved"]) is bool,
        "Explicit background fit decision required",
    )
    require(pick["id"] in DATA["foci"], "Unsupported focus")
    row = DATA["foci"][pick["id"]]
    if pick["id"] == "psychic-training":
        require(
            "psychic" in record["parts"],
            "Psychic Training needs psychic class",
        )
        require(
            record["class"] == "psychic"
            or pick["skill"] == record["restricted_discipline"],
            "Partial Psychic discipline restriction",
        )
    if row["bonus"] is None:
        require(pick["skill"] is None, "Focus grants no skill")
    else:
        require(matches(row["bonus"], pick["skill"]), "Wrong focus skill")
    key = focus_key(pick)
    current = record["foci"].get(
        key, {"id": pick["id"], "skill": pick["skill"], "level": 0}
    )
    require(
        current["skill"] == pick["skill"] and current["level"] < 2,
        "Duplicate, changed or maxed focus",
    )
    current = deepcopy(current)
    current["level"] += 1
    record["foci"][key] = current
    if current["level"] == 1 and row["bonus"]:
        if creation:
            skill_pick(record["skills"], pick["skill"], replacements)
        else:
            target = pick["skill"]
            if record["skills"].get(target, -1) == 4:
                require(
                    redirect in SKILLS + PSYCHIC and redirect != target,
                    "Maxed focus skill needs an alternate",
                )
                target = redirect
                if target in PSYCHIC:
                    require(
                        "psychic" in record["parts"]
                        and (
                            record["restricted_discipline"] is None
                            or target == record["restricted_discipline"]
                        ),
                        "Psychic redirect restriction",
                    )
            else:
                require(redirect is None, "Unused skill redirect")
            skill_credit(record, target, 3, bypass=True)
    else:
        require(redirect is None, "No skill grant to redirect")
    if (
        pick["id"] == "psychic-training"
        and current["level"] == 2
        and not creation
    ):
        record["skill_credit"][pick["skill"]] = (
            record["skill_credit"].get(pick["skill"], 0) + record["level"] - 1
        )


def technique(record, chosen, discipline, max_level):
    require(
        type(chosen) is str
        and chosen in DATA["techniques"]
        and chosen not in record["techniques"],
        "Unknown or duplicate technique",
    )
    row = DATA["techniques"][chosen]
    require(
        row["discipline"] == discipline and row["level"] <= max_level,
        "Technique prerequisites not met",
    )
    if chosen == "synthetic-adaptation":
        require(
            any(s in record["skills"] for s in ("fix", "program")),
            "Synthetic Adaptation needs Fix-0 or Program-0",
        )
    record["techniques"].append(chosen)


def inventory_entry(entry):
    fields(entry, "item quantity location bundled")
    require(entry["item"] in DATA["equipment"], "Unsupported item")
    integer(entry["quantity"], 1)
    require(
        entry["location"] in ("readied", "stowed"),
        "Unknown inventory location",
    )
    require(type(entry["bundled"]) is bool, "Bundled must be boolean")
    require(
        not entry["bundled"]
        or (
            entry["location"] == "stowed"
            and DATA["equipment"][entry["item"]].get("bundle", 1) > 1
        ),
        "Invalid bundle",
    )


def equipment(record, spec):
    fields(spec, "package credit_dice purchases")
    purchases = sequence(spec["purchases"])
    if spec["package"] is not None:
        require(
            spec["package"] in DATA["packages"]
            and not spec["credit_dice"]
            and not purchases,
            "Choose package OR credit roll",
        )
        row = DATA["packages"][spec["package"]]
        record["credits"] = row["credits"]
        record["inventory"] = deepcopy(row["items"])
    else:
        rolls = sequence(spec["credit_dice"])
        require(len(rolls) == 2, "Two starting-credit d6 required")
        record["credits"] = sum(die(v) for v in rolls) * 100
        for entry in purchases:
            purchase(record, entry)


def purchase(record, entry):
    inventory_entry(entry)
    cost = DATA["equipment"][entry["item"]]["price"] * entry["quantity"]
    require(record["credits"] >= cost, "Insufficient credits")
    record["credits"] -= cost
    record["inventory"].append(deepcopy(entry))


def derive(record):
    mods = {
        key: modifier(value) for key, value in record["attributes"].items()
    }
    level = record["level"]
    attack = (
        level
        if record["class"] == "warrior"
        else level // 2
        + (
            int(level >= 1) + int(level >= 5)
            if "warrior" in record["parts"]
            else 0
        )
    )
    armor, shield = [], []
    loads = {"readied": 0, "stowed": 0}
    weapons = []
    for entry in record["inventory"]:
        inventory_entry(entry)
        row = DATA["equipment"][entry["item"]]
        bundle = row.get("bundle", 1)
        count = (
            (entry["quantity"] + bundle - 1) // bundle
            if entry["bundled"]
            else entry["quantity"]
        )
        loads[entry["location"]] += count * row["enc"]
        if entry["location"] == "readied" and row["kind"] in (
            "armor",
            "shield",
        ):
            require(
                entry["quantity"] == 1, "Only one worn armor/shield per entry"
            )
            (armor if row["kind"] == "armor" else shield).append(row["ac"])
        if row["kind"] == "weapon":
            skill = record["skills"].get(row["skill"], -1)
            attr = max(mods[k] for k in row["attributes"])
            damage = row["damage_bonus"] + attr
            if (row["skill"] == "stab" and "armsman" in record["foci"]) or (
                row["skill"] == "shoot" and "gunslinger" in record["foci"]
            ):
                damage += max(0, skill)
            weapons.append(
                dict(
                    item=entry["item"],
                    hit=attack
                    + (skill if skill >= 0 else -2)
                    + attr
                    + row["accuracy"],
                    damage_dice=row["damage"],
                    damage_bonus=damage,
                )
            )
    require(len(armor) <= 1 and len(shield) <= 1, "Armor/shields do not stack")
    base_ac = armor[0] if armor else 10
    if "ironhide" in record["foci"]:
        base_ac = max(base_ac, 15 + ceil(level / 2))
    if shield:
        base_ac = base_ac + 1 if base_ac >= shield[0] else shield[0]
    strength = record["attributes"]["str"]
    burden = 2 * max(0, loads["readied"] - strength // 2) + max(
        0, loads["stowed"] - strength
    )
    require(burden <= 8, "Load exceeds heavy encumbrance capacity")
    psychic = [v for k, v in record["skills"].items() if k in PSYCHIC]
    effort = (
        max(1, 1 + max(psychic) + max(mods["wis"], mods["con"]))
        if psychic
        else 0
    )
    effort += int("psychic-training" in record["foci"])
    meta = record["skills"].get("metapsionics", -1)
    effort += int(meta >= 1) + int(meta >= 3)
    punch = record["skills"].get("punch", -1)
    unarmed_dice = "1d2"
    if "unarmed-combatant" in record["foci"]:
        unarmed_dice = ["1d6", "1d8", "1d10", "1d12", "1d12+1"][max(0, punch)]
    core_ids = dict(
        zip(
            PSYCHIC,
            [
                "psychic-succor",
                "psychic-refinement",
                "oracle",
                "telekinetic-manipulation",
                "telepathic-contact",
                "personal-apportation",
            ],
        )
    )
    features = (
        ["expert-scene-reroll"] if record["class"] == "expert" else []
    ) + (
        ["warrior-scene-intervention"] if record["class"] == "warrior" else []
    )
    return dict(
        modifiers=mods,
        attack_bonus=attack,
        armor_class=base_ac + mods["dex"],
        saves=dict(
            physical=16 - level - max(mods["str"], mods["con"]),
            evasion=16 - level - max(mods["dex"], mods["int"]),
            mental=16 - level - max(mods["wis"], mods["cha"]),
        ),
        effort=effort,
        system_strain_max=record["attributes"]["con"],
        load=dict(
            **loads,
            readied_limit=strength // 2,
            stowed_limit=strength,
            category=(
                "heavy" if burden > 4 else "light" if burden else "normal"
            ),
            movement=5 if burden > 4 else 7 if burden else 10
        ),
        weapons=weapons,
        core_powers={
            skill: dict(id=core_ids[skill], level=rank)
            for skill, rank in record["skills"].items()
            if skill in PSYCHIC
        },
        class_features=features,
        unarmed=dict(
            hit=attack
            + (punch if punch >= 0 else -2)
            + max(mods["str"], mods["dex"]),
            damage_dice=unarmed_dice,
            damage_bonus=max(mods["str"], mods["dex"]) + punch,
        ),
    )


def construct(spec):
    fields(
        spec,
        "name goal homeworld class partials attributes background foci psychic_skills techniques hobby replacements hp_die equipment",
    )
    for key in ("name", "goal", "homeworld"):
        string(spec[key])
    class_parts = parts(spec)
    scores = attributes(spec["attributes"])
    replacements = deepcopy(sequence(spec["replacements"]))
    record = {
        "name": spec["name"],
        "goal": spec["goal"],
        "homeworld": spec["homeworld"],
        "class": spec["class"],
        "parts": class_parts,
        "attributes": scores,
        "skills": {},
        "foci": {},
        "techniques": [],
        "restricted_discipline": None,
        "level": 1,
        "xp": 0,
        "points": {"general": 0, "expert": 0, "psychic": 0},
        "skill_credit": {},
        "attribute_boosts": 0,
        "credits": 0,
        "inventory": [],
    }
    background(spec["background"], scores, record["skills"], replacements)
    psychic = sequence(spec["psychic_skills"])
    require(
        len(psychic)
        == (
            2
            if spec["class"] == "psychic"
            else 1 if "psychic" in class_parts else 0
        ),
        "Wrong number of psychic picks",
    )
    if spec["class"] == "adventurer" and "psychic" in class_parts:
        record["restricted_discipline"] = psychic[0]
    for skill in psychic:
        require(skill in PSYCHIC, "Invalid psychic discipline")
        skill_pick(record["skills"], skill, replacements)
    picks = sequence(spec["foci"])
    slots = (
        ["any"]
        + (["noncombat"] if "expert" in class_parts else [])
        + (["combat"] if "warrior" in class_parts else [])
    )
    require(len(picks) == len(slots), "Wrong number of focus levels")
    for slot, pick in zip(slots, picks):
        fields(pick, "id skill background_approved")
        require(pick["id"] in DATA["foci"], "Unsupported focus")
        if slot != "any":
            require(
                DATA["foci"][pick["id"]]["kind"] == slot
                and pick["background_approved"] is True,
                "Bonus focus type/background mismatch",
            )
        gain_focus(record, pick, creation=True, replacements=replacements)
    require(
        spec["hobby"] in SKILLS
        and record["skills"].get(spec["hobby"], -1) < 1,
        "Hobby must be mundane and below level 1",
    )
    skill_pick(record["skills"], spec["hobby"], replacements)
    require(not replacements, "Unused skill replacements")
    expected = [skill for skill in PSYCHIC if record["skills"].get(skill) == 1]
    choices = sequence(spec["techniques"])
    require(
        len(choices) == len(expected),
        "One free technique per psychic skill at level 1",
    )
    for skill, chosen in zip(expected, choices):
        technique(record, chosen, skill, 1)
    hp_bonus = 2 * int("warrior" in class_parts) + 2 * int(
        "die-hard" in record["foci"]
    )
    record["max_hp"] = max(
        1, die(spec["hp_die"]) + modifier(scores["con"]) + hp_bonus
    )
    equipment(record, spec["equipment"])
    record["derived"] = derive(record)
    return record


def skill_credit(record, skill, amount, bypass=False):
    record["skill_credit"][skill] = (
        record["skill_credit"].get(skill, 0) + amount
    )
    while record["skills"].get(skill, -1) < 4:
        next_level = record["skills"].get(skill, -1) + 1
        if not bypass and record["level"] < [1, 1, 3, 6, 9][next_level]:
            break
        cost = next_level + 1
        if record["skill_credit"][skill] < cost:
            break
        record["skill_credit"][skill] -= cost
        record["skills"][skill] = next_level


def pay(record, cost, skill=None):
    require(cost >= 0, "Negative point cost")
    pools = (
        ["psychic", "general"]
        if skill in PSYCHIC
        else ["expert", "general"] if skill in NONCOMBAT else ["general"]
    )
    require(
        sum(record["points"][p] for p in pools) >= cost,
        "Insufficient eligible skill points",
    )
    for pool in pools:
        used = min(cost, record["points"][pool])
        record["points"][pool] -= used
        cost -= used


def apply_action(record, action):
    require(
        type(action) is dict and "type" in action, "Character action required"
    )
    kind = action["type"]
    if kind == "xp":
        fields(action, "type amount")
        integer(action["amount"])
        record["xp"] += action["amount"]
    elif kind == "credits":
        fields(action, "type amount reason")
        integer(action["amount"], -(10**18))
        string(action["reason"])
        require(
            record["credits"] + action["amount"] >= 0,
            "Insufficient character credits",
        )
        record["credits"] += action["amount"]
    elif kind == "buy":
        fields(action, "type entry")
        purchase(record, action["entry"])
    elif kind == "consume":
        fields(action, "type item quantity")
        integer(action["quantity"], 1)
        require(type(action["item"]) is str, "Item ID required")
        remaining = action["quantity"]
        require(
            sum(
                e["quantity"]
                for e in record["inventory"]
                if e["item"] == action["item"]
                and e["location"] == "readied"
                and not e["bundled"]
            )
            >= remaining,
            "Insufficient readied supplies",
        )
        for entry in record["inventory"]:
            if (
                entry["item"] == action["item"]
                and entry["location"] == "readied"
                and not entry["bundled"]
            ):
                used = min(remaining, entry["quantity"])
                entry["quantity"] -= used
                remaining -= used
        record["inventory"] = [e for e in record["inventory"] if e["quantity"]]
    elif kind == "move":
        fields(action, "type index location bundled")
        integer(action["index"])
        require(
            action["index"] < len(record["inventory"]),
            "Unknown inventory slot",
        )
        record["inventory"][action["index"]].update(
            location=action["location"], bundled=action["bundled"]
        )
    elif kind == "advance":
        advance(record, action)
    elif kind == "skill":
        fields(action, "type skill technique training")
        skill = action["skill"]
        require(skill in SKILLS + PSYCHIC, "Unknown skill")
        string(action["training"])
        if skill in PSYCHIC:
            require(
                "psychic" in record["parts"]
                and (
                    record["restricted_discipline"] is None
                    or skill == record["restricted_discipline"]
                ),
                "Psychic skill restriction",
            )
        rank = record["skills"].get(skill, -1) + 1
        require(
            rank <= 4 and record["level"] >= [1, 1, 3, 6, 9][rank],
            "Skill rank/level restriction",
        )
        cost = max(0, rank + 1 - record["skill_credit"].get(skill, 0))
        pay(record, cost, skill)
        record["skill_credit"][skill] = max(
            0, record["skill_credit"].get(skill, 0) - (rank + 1)
        )
        record["skills"][skill] = rank
        if skill in PSYCHIC and rank > 0:
            technique(record, action["technique"], skill, rank)
        else:
            require(
                action["technique"] is None,
                "No technique grant for this skill rank",
            )
    elif kind == "attribute":
        fields(action, "type attribute training")
        string(action["training"])
        key = action["attribute"]
        require(
            key in ATTRS and record["attribute_boosts"] < 5,
            "Invalid attribute boost",
        )
        boost = record["attribute_boosts"]
        require(
            record["level"] >= [1, 1, 3, 6, 9][boost]
            and record["attributes"][key] < 18,
            "Attribute boost prerequisite",
        )
        pay(record, boost + 1)
        before = modifier(record["attributes"]["con"])
        record["attributes"][key] += 1
        record["attribute_boosts"] += 1
        record["max_hp"] += (
            modifier(record["attributes"]["con"]) - before
        ) * record["level"]
    elif kind == "technique":
        fields(action, "type technique training")
        string(action["training"])
        require(
            action["technique"] in DATA["techniques"], "Unsupported technique"
        )
        row = DATA["techniques"][action["technique"]]
        rank = record["skills"].get(row["discipline"], -1)
        require(rank >= row["level"], "Technique skill prerequisite")
        credit = min(
            row["level"], record["skill_credit"].get(row["discipline"], 0)
        )
        pay(record, row["level"] - credit, row["discipline"])
        record["skill_credit"][row["discipline"]] = (
            record["skill_credit"].get(row["discipline"], 0) - credit
        )
        technique(record, action["technique"], row["discipline"], rank)
    else:
        raise ValueError("Unsupported character action")
    record["derived"] = derive(record)


def advance(record, action):
    fields(action, "type hp_dice focus techniques")
    require(record["level"] < 10, "Level 11+ is outside this phase")
    level = record["level"] + 1
    require(record["xp"] >= DATA["xp"][level - 1], "Insufficient XP")
    rolls = sequence(action["hp_dice"])
    require(len(rolls) == level, "One HP die per new level")
    before_skills = dict(record["skills"])
    record["level"] = level
    record["points"]["general"] += 2 if "psychic" in record["parts"] else 3
    record["points"]["psychic"] += int("psychic" in record["parts"])
    record["points"]["expert"] += int("expert" in record["parts"])
    pt = record["foci"].get("psychic-training")
    if pt and pt["level"] == 2:
        record["skill_credit"][pt["skill"]] = (
            record["skill_credit"].get(pt["skill"], 0) + 1
        )
    if level in (2, 5, 7, 10):
        require(
            action["focus"] is not None, "Focus choice required at this level"
        )
        gain_focus(record, action["focus"])
    else:
        require(action["focus"] is None, "No focus awarded at this level")
    choices = sequence(action["techniques"])
    improved = [
        s
        for s in PSYCHIC
        if record["skills"].get(s, -1) > before_skills.get(s, -1)
    ]
    require(
        len(choices) == len(improved), "New psychic rank needs a technique"
    )
    for s, chosen in zip(improved, choices):
        technique(record, chosen, s, record["skills"][s])
    hp_bonus = 2 * int("warrior" in record["parts"]) + 2 * int(
        "die-hard" in record["foci"]
    )
    old_bonus = (
        2 * (level - 1)
        if action["focus"]
        and action["focus"]["id"] == "die-hard"
        and record["foci"]["die-hard"]["level"] == 1
        else 0
    )
    rolled = (
        sum(
            max(1, die(v) + modifier(record["attributes"]["con"]))
            for v in rolls
        )
        + hp_bonus * level
    )
    record["max_hp"] = max(record["max_hp"] + old_bonus + 1, rolled)


def create_character(spec):
    record = construct(spec)
    return dict(
        name=record["name"],
        hp=record["max_hp"],
        credits=record["credits"],
        creation=deepcopy(spec),
        actions=[],
        record=record,
    )


def update_character(character, action):
    validate_character(character)
    result = deepcopy(character)
    old_max = result["record"]["max_hp"]
    apply_action(result["record"], action)
    result["actions"].append(deepcopy(action))
    result["credits"] = result["record"]["credits"]
    result["hp"] = min(
        result["record"]["max_hp"],
        result["hp"] + max(0, result["record"]["max_hp"] - old_max),
    )
    return result


def validate_character(character):
    fields(character, "name hp credits creation actions record")
    rebuilt = construct(character["creation"])
    for action in sequence(character["actions"]):
        apply_action(rebuilt, action)
    require(
        exact_equal(rebuilt, character["record"])
        and character["name"] == rebuilt["name"]
        and type(character["credits"]) is int
        and character["credits"] == rebuilt["credits"],
        "Character replay mismatch",
    )
    integer(character["hp"])
    require(character["hp"] <= rebuilt["max_hp"], "HP above maximum")


def quick_spec(
    name="Synthetic Explorer",
    class_id="expert",
    background_id="scholar",
    partials=None,
):
    """Editable deterministic proposal; assisted/explicit paths share validation."""
    require(
        class_id in CLASSES and background_id in DATA["backgrounds"],
        "Unknown quick choice",
    )
    partials = partials or []
    class_parts = parts({"class": class_id, "partials": partials})
    row = DATA["backgrounds"][background_id]
    choose = lambda t: next(s for s in SKILLS if matches(t, s))
    free = choose(row["free"])
    spec = {
        "name": name,
        "goal": "Explore a new frontier",
        "homeworld": "Synthetic Haven",
        "class": class_id,
    }
    spec.update(
        partials=partials,
        attributes={
            "method": "array",
            "values": dict(zip(ATTRS, [12, 11, 14, 10, 9, 7])),
        },
        background=dict(
            id=background_id,
            method="quick",
            free=free,
            choices=[choose(t) for t in row["quick"]],
            rolls=[],
        ),
        foci=[dict(id="alert", skill="notice", background_approved=True)],
        psychic_skills=(
            ["biopsionics", "teleportation"]
            if class_id == "psychic"
            else ["biopsionics"] if "psychic" in class_parts else []
        ),
        techniques=[],
        hobby="trade" if background_id == "worker" else "work",
        replacements=[],
        hp_die=4,
        equipment=dict(package="civilian", credit_dice=[], purchases=[]),
    )
    if "expert" in class_parts:
        spec["foci"].append(
            dict(
                id="specialist",
                skill=free if free in NONCOMBAT else "exert",
                background_approved=True,
            )
        )
    if "warrior" in class_parts:
        spec["foci"].append(
            dict(id="die-hard", skill=None, background_approved=True)
        )
    for _ in range(10):
        try:
            construct(spec)
            return spec
        except ValueError as error:
            if "Overflow needs" not in str(error):
                raise
            spec["replacements"].append("trade")
    raise ValueError("Quick proposal needs manual skill choices")


def options():
    return deepcopy(
        dict(
            classes=CLASSES,
            partial_pairs=[
                ["expert", "warrior"],
                ["expert", "psychic"],
                ["warrior", "psychic"],
            ],
            attributes=ATTRS,
            skills=SKILLS,
            psychic_skills=PSYCHIC,
            backgrounds=DATA["backgrounds"],
            foci=DATA["foci"],
            equipment=DATA["equipment"],
            packages=DATA["packages"],
            techniques=DATA["techniques"],
            xp=DATA["xp"],
            unsupported=[
                "alien/VI origins",
                "unique-gift",
                "wild-psychic-talent",
                "flawless-mastery",
                "impervious-pavis-of-will",
                "level-11+",
                "combat/power execution",
            ],
        )
    )
