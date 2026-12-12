"""Actor-bound core psionics and selected techniques; RFE pp.31–43."""

from copy import deepcopy

from . import ground
from .characters import require
from .state import fields, integer, string


def activate(state, key, p):
    from . import play as r

    fields(p, "type ability target dice options")
    ability = p["ability"]
    target = p["target"]
    require(
        r.pc(state, key),
        "Only validated psychic characters can activate powers",
    )
    record = r.pc(state, key)["record"]
    a = r.actor(state, key)
    r.require_active(state, key)
    require(
        type(p["dice"]) is list and type(p["options"]) is dict,
        "Explicit power input required",
    )
    options = p["options"]

    def known(name):
        require(name in record["techniques"], "Technique not known")

    def effort(duration, tag):
        require(tag not in a["commitments"], "Effect already committed")
        require(
            len(a["commitments"]) < record["derived"]["effort"],
            "Insufficient available Effort",
        )
        a["commitments"][tag] = duration

    if ability == "release":
        fields(options, "effect")
        require(target == key and not p["dice"], "Unused release inputs")
        tag = options["effect"]
        require(
            type(tag) is str and a["commitments"].get(tag) == "ongoing",
            "Only ongoing commitments can be voluntarily released",
        )
        del a["commitments"][tag]
        state["ground"]["effects"].pop(key + ":" + tag, None)
        if tag == "telekinetic-armory":
            a["wielded"] = None
        return dict(released=tag, rule_reference=ground.reference(31))
    if ability == "end-effect":
        fields(options, "effect")
        require(target == key and not p["dice"], "Unused effect-ending inputs")
        effect = key + ":" + options["effect"]
        require(effect in state["ground"]["effects"], "No such active effect")
        del state["ground"]["effects"][effect]
        if options["effect"] == "telekinetic-armory":
            a["wielded"] = None
        return dict(
            ended=effect,
            effort_recovered=False,
            rule_reference=ground.reference(31),
        )
    if ability == "psychic-succor":
        fields(options, "remote")
        ground.boolean(options["remote"])
        rank = r.skill(state, key, "biopsionics")
        require(rank >= 0, "Biopsionics required")
        t = r.actor(state, target)
        require(t["condition"] != "dead", "Cannot heal a dead target")
        if options["remote"]:
            known("remote-repair")
            require(
                r.distance(state, key, target) <= 100,
                "Remote Repair range exceeded",
            )
        else:
            require(
                key == target or r.adjacent(state, key, target),
                "Psychic Succor requires touch",
            )
        require(
            rank > 0 or t["condition"] == "dying",
            "Rank-0 Succor only stabilizes",
        )
        mortal = t["condition"] == "dying"
        if mortal:
            require(
                state["clock"] - t["down_at"] < 36, "Mortality deadline passed"
            )
        strain = 2 if mortal else 1
        con = (
            r.pc(state, target)["record"]["attributes"]["con"]
            if r.pc(state, target)
            else t["npc"]["constitution"]
        )
        require(
            t["strain"] + strain <= con,
            "System Strain ceiling prevents healing",
        )
        counts = [0, 1, 2, 2, 3]
        rolled = (
            ground.dice(p["dice"], counts[rank], 6) + [0, 1, 2, 6, 8][rank]
        )
        r.action(state, key)
        if (
            "mastered-succor" not in record["techniques"]
            and "succor" not in a["used_scene"]
        ):
            effort("day", "succor:" + str(state["ground"]["scene"]))
            a["used_scene"].append("succor")
        if options["remote"]:
            effort("scene", "remote:" + str(state["revision"] + 1))
        t["strain"] += strain
        if rank == 0:
            t.update(
                condition="stabilized",
                down_at=None,
                recover_at=state["clock"] + 600,
            )
        else:
            r.heal(state, target, rolled, advanced=True)
        return dict(
            healed=rolled,
            strain_added=strain,
            rule_reference=ground.reference(32),
        )
    if ability == "personal-apportation":
        fields(
            options, "meters visible visited safe planetary distances engaged"
        )
        require(
            target == key and not p["dice"],
            "Core teleportation moves only its owner",
        )
        rank = r.skill(state, key, "teleportation")
        require(rank >= 0, "Teleportation required")
        integer(options["meters"])
        for flag in ("visible", "visited", "safe", "planetary"):
            ground.boolean(options[flag])
        require(
            options["visible"] or options["visited"], "Unknown destination"
        )
        require(
            (
                options["planetary"]
                if rank == 4
                else options["meters"] <= [10, 100, 10000, 1000000][rank]
            ),
            "Teleportation range exceeded",
        )
        proficient = "proficient-apportation" in record["techniques"]
        r.action(state, key, "move" if proficient else "main")
        if state["ground"]["combat"]:
            require(
                a["teleport_round"] != state["ground"]["round"],
                "Personal Apportation used this round",
            )
            a["teleport_round"] = state["ground"]["round"]
        free = "effortless-apportation" in record["techniques"] or (
            proficient and options["meters"] <= 10
        )
        if not free:
            effort("scene", "apportation:" + str(state["revision"] + 1))
        if not options["safe"]:
            return dict(aborted=True, rule_reference=ground.reference(42))
        require(
            type(options["distances"]) is dict
            and type(options["engaged"]) is list,
            "Destination geometry required",
        )
        require(
            set(options["distances"]) == set(state["ground"]["order"]) - {key},
            "Destination distances must enumerate participants",
        )
        for who, value in options["distances"].items():
            integer(value)
            require(
                abs(value - r.distance(state, key, who)) <= options["meters"],
                "Impossible destination distance",
            )
            state["ground"]["distances"][r.pair(key, who)] = value
        require(
            set(options["engaged"]) <= set(options["distances"]),
            "Invalid destination engagement",
        )
        state["ground"]["engaged"] = [
            entry
            for entry in state["ground"]["engaged"]
            if key not in entry.split("|")
        ] + [r.pair(key, who) for who in options["engaged"]]
        return dict(
            aborted=False,
            meters=options["meters"],
            rule_reference=ground.reference(42),
        )
    if ability in (
        "pressure-field",
        "spatial-awareness",
        "kinetic-transversal",
        "telekinetic-armory",
    ):
        fields(options, "weapon" if ability == "telekinetic-armory" else "")
        known(ability)
        require(
            target == key and not p["dice"],
            "Only self-targeted ongoing technique supported",
        )
        r.action(state, key, "instant", instant=ability == "pressure-field")
        # RFE p.38 specifies a commitment for shielding comrades, not for
        # the user's own skin. This adapter currently supports self only.
        if ability != "pressure-field":
            effort("ongoing", ability)
        effect = dict(owner=key, ability=ability, duration="ongoing")
        if ability == "telekinetic-armory":
            require(
                options["weapon"]
                in ("small-advanced", "medium-advanced", "large-advanced"),
                "Only fully specified melee armory forms are supported",
            )
            effect["weapon"] = options["weapon"]
        state["ground"]["effects"][key + ":" + ability] = effect
        return dict(
            active=True,
            rule_reference=ground.reference(
                42 if ability == "spatial-awareness" else 38
            ),
        )
    if ability == "telekinetic-manipulation":
        fields(
            options,
            "object visible touched mobile_living held strength_sufficient kilograms",
        )
        rank = r.skill(state, key, "telekinesis")
        require(rank >= 0, "Telekinesis required")
        require(
            target == key and not p["dice"],
            "Object manipulation has no direct character target/damage",
        )
        for flag in (
            "visible",
            "touched",
            "mobile_living",
            "held",
            "strength_sufficient",
        ):
            ground.boolean(options[flag])
        string(options["object"])
        integer(options["kilograms"])
        require(
            (options["visible"] or options["touched"])
            and not options["mobile_living"]
            and not options["held"],
            "Object not eligible for core Telekinesis",
        )
        require(
            (
                options["strength_sufficient"]
                if rank == 0
                else options["kilograms"] <= [0, 200, 400, 800, 1000][rank]
            ),
            "Object exceeds telekinetic lifting capacity",
        )
        tag = "telekinetic-manipulation"
        require(
            key + ":" + tag not in state["ground"]["effects"],
            "Release first object before manipulating another",
        )
        r.action(state, key)
        if "telekinetic-expertise" not in record["techniques"]:
            effort("scene", tag + ":" + str(state["revision"] + 1))
        state["ground"]["effects"][key + ":" + tag] = dict(
            owner=key, ability=tag, duration="scene", object=options["object"]
        )
        return dict(
            object=options["object"],
            movement_per_round=20,
            rule_reference=ground.reference(38),
        )
    if ability == "psychic-refinement":
        fields(options, "visible_actors")
        require(
            r.skill(state, key, "metapsionics") >= 0
            and target == key
            and not p["dice"],
            "Metapsionics required",
        )
        require(
            type(options["visible_actors"]) is list
            and set(options["visible_actors"])
            <= set(state["ground"]["actors"]),
            "Explicit visible-actor adjudication required",
        )
        visible = [
            deepcopy(effect)
            for effect in state["ground"]["effects"].values()
            if effect["owner"] in options["visible_actors"]
            and effect.get("target", effect["owner"])
            in options["visible_actors"]
            and effect["ability"] != "aid"
        ]
        return dict(detected=visible, rule_reference=ground.reference(34))
    if ability == "oracle":
        fields(options, "topic changed horizon_seconds vision")
        rank = r.skill(state, key, "precognition")
        require(
            rank >= 0 and target == key and not p["dice"],
            "Precognition required",
        )
        string(options["topic"])
        string(options["vision"])
        ground.boolean(options["changed"])
        integer(options["horizon_seconds"], 1)
        require(
            options["horizon_seconds"]
            <= [60, 86400, 604800, 7776000, 31536000][rank],
            "Oracle time horizon exceeded",
        )
        cache = key + ":" + options["topic"]
        previous = state["ground"]["oracles"].get(cache)
        require(
            previous is None
            or state["clock"] - previous >= 604800
            or options["changed"],
            "Oracle topic unchanged within a week",
        )
        r.action(state, key)
        effort("day", "oracle:" + str(state["revision"] + 1))
        state["ground"]["oracles"][cache] = state["clock"]
        return dict(
            vision=options["vision"],
            adjudicated_by="GM",
            rule_reference=ground.reference(36),
        )
    if ability == "telepathic-contact":
        fields(options, "visible biological depth information save_die")
        rank = r.skill(state, key, "telepathy")
        require(rank >= 0 and not p["dice"], "Telepathy required")
        require(
            r.actor(state, target)["condition"] != "dead",
            "Contact needs a living mind",
        )
        ground.boolean(options["visible"])
        ground.boolean(options["biological"])
        require(
            options["visible"] and options["biological"],
            "Core contact needs a perceptible biological mind",
        )
        integer(options["depth"])
        require(
            options["depth"] <= rank, "Contact depth exceeds discipline rank"
        )
        string(options["information"])
        tag = "contact:" + target
        r.action(state, key)
        effort(
            "scene" if "facile-mind" in record["techniques"] else "day",
            tag + ":" + str(state["revision"] + 1),
        )
        if options["depth"] >= 2:
            denial = "telepathy-resist:" + key
            require(
                denial not in r.actor(state, target)["used_scene"],
                "Target immune to saving-throw probes for scene",
            )
            threshold = (
                r.pc(state, target)["record"]["derived"]["saves"]["mental"]
                if r.pc(state, target)
                else r.actor(state, target)["npc"]["saves"]["mental"]
            )
            meta = r.skill(state, target, "metapsionics")
            bonus = (3 if meta >= 2 else 2) if meta >= 0 else 0
            if ground.dice([options["save_die"]], 1, 20) + bonus >= threshold:
                r.actor(state, target)["used_scene"].append(denial)
                return dict(resisted=True, rule_reference=ground.reference(40))
        else:
            require(options["save_die"] is None, "No save for shallow contact")
        if options["depth"] <= 2:
            state["ground"]["effects"][key + ":" + tag] = dict(
                owner=key,
                ability="telepathic-contact",
                duration="scene",
                target=target,
            )
        return dict(
            resisted=False,
            information=options["information"],
            depth=options["depth"],
            adjudicated_by="GM",
            rule_reference=ground.reference(40),
        )
    raise ValueError("Unsupported power activation; no resources spent")
