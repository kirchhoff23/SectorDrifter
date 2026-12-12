"""Actor-bound A09–A12 synthetic acceptance and crash/retry integration."""

from copy import deepcopy
from itertools import product

import pytest

from scripts.swn import (
    characters as c,
    character_commands as cc,
    play as p,
    storage,
)
from scripts.swn.state import new_state, validate


def spec(class_id="expert", package="civilian", partials=None):
    s = c.quick_spec(class_id=class_id, partials=partials)
    s["equipment"]["package"] = package
    # Explicit starting ready/stow choices are recorded through actions below.
    return s


def make(class_id="expert", package="civilian", partials=None, other=None):
    state = new_state("synthetic-ground")
    state["schema_version"] = 2
    state["characters"] = {
        "pc": c.create_character(spec(class_id, package, partials))
    }
    if other:
        state["characters"]["ally"] = c.create_character(other)
    return run(state, "enable")[0]


def run(state, kind, who="pc", ident=None, **data):
    request = dict(
        expected_revision=state["revision"],
        at=state["clock"],
        actor=who,
        operation="ground",
        payload=dict(type=kind, **data),
    )
    return p.transition(
        state, ident or "cmd-" + str(state["revision"]), request
    )


def npc(**changes):
    return dict(
        dict(
            name="Synthetic Adversary",
            hp=12,
            max_hp=12,
            ac=10,
            attack=2,
            skill=1,
            skills=["stab", "exert"],
            weapon="medium-primitive",
            armor="modern",
            shield=False,
            saves=dict(physical=14, evasion=14, mental=14),
            reloads=2,
            hit_dice=2,
            constitution=12,
        ),
        **changes
    )


def ready(state, who, item):
    idx = next(
        i
        for i, e in enumerate(state["characters"][who]["record"]["inventory"])
        if e["item"] == item
    )
    return run(
        state, "gear", who, index=idx, location="readied", bundled=False
    )[0]


def encounter(state, foes=None, distance=0):
    foes = foes if foes is not None else {"foe": npc()}
    names = list(state["characters"]) + list(foes)
    distances = {
        p.pair(a, b): distance for a in names for b in names if a != b
    }
    rolls = {key: [8] if key in state["characters"] else [1] for key in names}
    for who in state["characters"]:
        if p.focus(state, who, "alert") == 1:
            rolls[who] = [8, 7]
    return run(
        state,
        "scene",
        npcs=foes,
        distances=distances,
        engaged=list(distances) if distance == 0 else [],
        initiative=rolls,
        tie_order=names,
        surprised=[],
    )[0]


def rotate(state, who="pc"):
    state = run(
        state, "end_turn", state["ground"]["order"][state["ground"]["cursor"]]
    )[0]
    for _ in range(20):
        current = state["ground"]["order"][state["ground"]["cursor"]]
        if current == who:
            return state
        state = run(state, "end_turn", current)[0]
    raise AssertionError("Turn rotation stuck")


def attack(
    state,
    who="pc",
    target="foe",
    weapon="unarmed",
    die=20,
    damage_dice=None,
    **changes
):
    data = dict(
        target=target,
        weapon=weapon,
        die=die,
        damage_dice=damage_dice or [1],
        burst=False,
        cover=0,
        prepared=False,
        luck=False,
        defender_luck=False,
        nonlethal=False,
        miss_die=None,
    )
    data.update(changes)
    return run(state, "attack", who, **data)


def check(**changes):
    return dict(
        dict(
            skill="pilot",
            attribute="int",
            target=8,
            purpose="general",
            dice=[1, 2],
            replacements=[],
            reroll=[],
            reroll_replacements=[],
        ),
        **changes
    )


def test_actor_bound_expert_and_partial_restriction():
    state = make()
    out, res = run(state, "check", **check(reroll=[6, 6]))
    assert res["result"]["outcome"] == "success"
    with pytest.raises(ValueError, match="already used"):
        run(out, "check", **check(reroll=[6, 6]))
    hybrid = make("adventurer", partials=["expert", "warrior"])
    with pytest.raises(ValueError, match="full Expert"):
        run(hybrid, "check", **check(reroll=[6, 6]))


@pytest.mark.parametrize("a,b", list(product(range(1, 7), repeat=2)))
def test_actor_bound_ordinary_outcomes(a, b):
    _, result = run(make(), "check", **check(dice=[a, b]))
    assert result["result"]["outcome"] == (
        "success" if a + b - 1 >= 8 else "failure"
    )


def test_composed_specialist_diplomat_and_reroll():
    s = spec()
    s["foci"] = [
        dict(id="diplomat", skill="talk", background_approved=True),
        dict(id="specialist", skill="talk", background_approved=True),
    ]
    char = c.create_character(s)
    char = c.update_character(char, dict(type="xp", amount=3))
    char = c.update_character(
        char,
        dict(
            type="advance",
            hp_dice=[2, 2],
            focus=dict(
                id="specialist", skill="talk", background_approved=True
            ),
            techniques=[],
        ),
    )
    state = new_state("synthetic-combined")
    state["schema_version"] = 2
    state["characters"] = {"pc": char}
    state = run(state, "enable")[0]
    _, result = run(
        state,
        "check",
        **check(
            skill="talk",
            attribute="cha",
            purpose="negotiation",
            dice=[1, 1, 2, 3],
            replacements=[6, 5],
            reroll=[2, 3, 4, 5],
            target=12,
        )
    )
    assert result["result"]["total"] == 11
    assert result["result"]["dice_count"] == 4


def test_attack_action_and_loaded_ammo_are_owned():
    state = make("warrior", "gunslinger")
    state = ready(state, "pc", "laser-pistol")
    state = encounter(state, distance=10)
    before = deepcopy(state)
    with pytest.raises(ValueError, match="ammunition"):
        attack(state, weapon="laser-pistol")
    assert state == before


def ranged_ready():
    s = spec("warrior")
    s["foci"] = [
        dict(id="gunslinger", skill="shoot", background_approved=True)
    ] * 2
    s["equipment"] = dict(
        package=None,
        credit_dice=[6, 6],
        purchases=[
            dict(
                item="laser-pistol",
                quantity=1,
                location="readied",
                bundled=False,
            ),
            dict(item="cell-a", quantity=2, location="readied", bundled=False),
        ],
    )
    state = new_state("synthetic-ranged")
    state["schema_version"] = 2
    state["characters"] = {"pc": c.create_character(s)}
    state = run(state, "enable")[0]
    return state


def test_loaded_ammunition_spend_and_no_second_main():
    state = ranged_ready()
    state = run(state, "reload", weapon="laser-pistol")[0]
    assert state["ground"]["actors"]["pc"]["ammo"]["laser-pistol"] == 10
    assert (
        sum(
            e["quantity"]
            for e in state["characters"]["pc"]["record"]["inventory"]
            if e["item"] == "cell-a"
        )
        == 1
    )
    state = encounter(state, distance=10)
    state, result = attack(state, weapon="laser-pistol", damage_dice=[4])
    assert state["ground"]["actors"]["pc"]["ammo"]["laser-pistol"] == 9
    assert result["result"]["damage"] == 4
    with pytest.raises(ValueError, match="already spent"):
        attack(state, weapon="laser-pistol")


@pytest.mark.parametrize(
    "ac,die,expected", [(10, 7, False), (10, 8, True), (10, 9, True)]
)
def test_npc_attack_boundaries(ac, die, expected):
    state = encounter(make(), foes={"foe": npc()})
    # Civilian AC13, NPC attack+2; use exact boundary around 13 instead.
    state = run(state, "end_turn")[0]
    state, res = attack(
        state, who="foe", target="pc", weapon="medium-primitive", die=die + 3
    )
    assert res["result"]["hit"] == expected


def test_shock_floor_and_armor_immunity():
    state = make("warrior", "barbarian")
    state = ready(state, "pc", "medium-primitive")
    state = encounter(state, foes={"foe": npc(armor="powered", ac=18)})
    state, result = attack(state, weapon="medium-primitive", damage_dice=[6])
    assert result["result"]["damage"] == 0
    assert p.hp(state, "foe") == 12


def downed_pair():
    healer = spec("psychic")
    healer["psychic_skills"] = ["biopsionics", "biopsionics"]
    healer["techniques"] = ["remote-repair"]
    state = make(other=healer)
    state = encounter(state)
    # NPC's actual action drops the PC; no arbitrary caller-supplied damage command.
    state = run(state, "end_turn")[0]
    state = run(state, "end_turn", "ally")[0]
    state, _ = attack(
        state,
        who="foe",
        target="pc",
        weapon="medium-primitive",
        damage_dice=[6],
    )
    assert p.actor(state, "pc")["condition"] == "dying"
    return state


def test_mortality_stabilization_fragility_and_advanced_healing():
    state = downed_pair()
    state = run(state, "finish")[0]
    state, res = run(
        state,
        "power",
        "ally",
        ability="psychic-succor",
        target="pc",
        dice=[3],
        options=dict(remote=False),
    )
    assert p.hp(state, "pc") == 4
    assert p.actor(state, "pc")["condition"] == "healthy"
    assert p.actor(state, "pc")["strain"] == 2
    assert len(p.actor(state, "ally")["commitments"]) == 1
    state, _ = run(
        state,
        "power",
        "ally",
        ability="psychic-succor",
        target="pc",
        dice=[1],
        options=dict(remote=False),
    )
    assert len(p.actor(state, "ally")["commitments"]) == 1
    state = run(
        state,
        "rest",
        "ally",
        actors=["pc", "ally"],
        days=1,
        adequate=True,
        care=4,
        physical_dice={},
        extra_weeks={},
    )[0]
    assert p.actor(state, "ally")["commitments"] == {}
    assert (
        p.actor(state, "pc")["strain"] == 2
    )  # 2 +1 from the second use, minus one night


def test_six_round_death_and_no_revive():
    state = run(downed_pair(), "finish")[0]
    state = run(state, "wait", seconds=36)[0]
    assert p.actor(state, "pc")["condition"] == "dead"
    with pytest.raises(ValueError, match="dead"):
        run(
            state,
            "power",
            "ally",
            ability="psychic-succor",
            target="pc",
            dice=[6],
            options=dict(remote=False),
        )


def test_strain_ceiling_refuses_before_mutation():
    state = run(downed_pair(), "finish")[0]
    # Raise target strain only by repeated legal healing activations in one scene.
    while p.actor(state, "pc")["strain"] < 14:
        state = run(
            state,
            "power",
            "ally",
            ability="psychic-succor",
            target="pc",
            dice=[1],
            options=dict(remote=False),
        )[0]
    before = deepcopy(state)
    with pytest.raises(ValueError, match="Strain ceiling"):
        run(
            state,
            "power",
            "ally",
            ability="psychic-succor",
            target="pc",
            dice=[1],
            options=dict(remote=False),
        )
    assert state == before


def test_unknown_power_fails_without_effort():
    state = make("psychic")
    before = deepcopy(state)
    with pytest.raises(ValueError, match="Unsupported power"):
        run(
            state, "power", ability="unknown", target="pc", dice=[], options={}
        )
    assert state == before


def test_load_move_reverses_and_turn_is_bounded():
    state = make("warrior", "barbarian")
    state = encounter(state, distance=5)
    state, res = run(
        state,
        "move",
        meters=5,
        distances={"foe": 10},
        engaged=[],
        terrain="normal",
        second_move=False,
    )
    assert res["result"]["movement"] == 10
    with pytest.raises(ValueError, match="already spent"):
        run(
            state,
            "move",
            meters=1,
            distances={"foe": 11},
            engaged=[],
            terrain="normal",
            second_move=False,
        )


def test_save_does_not_spend_main_and_psi_npc_has_no_free_meta_bonus():
    state = encounter(make())
    state, res = run(state, "save", category="physical", die=14, psychic=False)
    assert res["result"]["success"]
    assert not p.actor(state, "pc")["main"]
    assert p.skill(state, "foe", "metapsionics") == -1


def test_schema3_rejects_malformed_nested_resources():
    state = make("psychic")
    bad = deepcopy(state)
    p.actor(bad, "pc")["ammo"]["laser-pistol"] = True
    with pytest.raises(ValueError):
        validate(bad)
    bad = deepcopy(state)
    p.actor(bad, "pc")["commitments"] = {"fake": "forever"}
    with pytest.raises(ValueError):
        validate(bad)


@pytest.fixture
def campaign(tmp_path):
    root = tmp_path / "synthetic-ground"
    state = ranged_ready()
    # Initialize the already explicit schema-3 envelope through the staging path.
    storage.initialize(root, "Synthetic ground", state, "2026-12-07")
    return root


def test_persistent_retry_crash_restore_and_zip(campaign, tmp_path):
    from scripts import campaign_save
    import zipfile

    state = storage.load(campaign)
    req = dict(
        expected_revision=state["revision"],
        at=state["clock"],
        actor="pc",
        operation="ground",
        payload=dict(type="reload", weapon="laser-pistol"),
    )
    storage.checkpoint(campaign, "before")
    first = p.execute(campaign, "reload", req)
    before = storage.inventory(campaign)
    assert p.execute(campaign, "reload", req) == first
    assert storage.inventory(campaign) == before
    storage.restore(campaign, "before", first["revision"])
    assert p.actor(storage.load(campaign), "pc")["ammo"] == {}
    archive = tmp_path / "synthetic.zip"
    campaign_save.build_portable_archive(campaign, archive)
    with zipfile.ZipFile(archive) as z:
        z.extractall(tmp_path / "resumed")
    assert storage.load(tmp_path / "resumed") == storage.load(campaign)


@pytest.mark.parametrize(
    "point",
    [
        "before-commit",
        "after-file:game-state.json",
        "before-manifest",
        "after-manifest",
    ],
)
def test_interrupted_resource_transaction_recovers_all_bytes(campaign, point):
    state = storage.load(campaign)
    before = storage.inventory(campaign)
    req = dict(
        expected_revision=state["revision"],
        at=state["clock"],
        actor="pc",
        operation="ground",
        payload=dict(type="reload", weapon="laser-pistol"),
    )

    def fail(actual):
        if actual == point:
            raise OSError("Injected ground interruption")

    with pytest.raises(OSError):
        p.execute(campaign, "reload", req, fail)
    assert storage.inventory(campaign) == before


def test_failed_patch_is_spent_and_stabilized_target_is_fragile():
    state = downed_pair()
    state = run(state, "finish")[0]
    # Purchase and ready two actual patches through the same replay-validated ledger.
    for who in ("ally",):
        state = run(
            state,
            "character",
            who,
            action=dict(
                type="buy",
                entry=dict(
                    item="lazarus-patch",
                    quantity=2,
                    location="readied",
                    bundled=False,
                ),
            ),
        )[0]
    state, res = run(
        state,
        "stabilize",
        "ally",
        target="pc",
        tools="lazarus",
        dice=[1, 1],
        reroll=[],
        replacements=[],
        reroll_replacements=[],
    )
    assert res["result"]["patches_spent"] == 1
    assert p.actor(state, "pc")["condition"] == "dying"
    with pytest.raises(ValueError, match="already used"):
        run(
            state,
            "stabilize",
            "ally",
            target="pc",
            tools="lazarus",
            dice=[6, 6],
            reroll=[],
            replacements=[],
            reroll_replacements=[],
        )
    state = run(state, "wait", seconds=6)[0]
    state = run(
        state,
        "stabilize",
        "ally",
        target="pc",
        tools="lazarus",
        dice=[6, 6],
        reroll=[],
        replacements=[],
        reroll_replacements=[],
    )[0]
    assert p.actor(state, "pc")["condition"] == "stabilized"
    assert not any(
        e["item"] == "lazarus-patch"
        for e in state["characters"]["ally"]["record"]["inventory"]
    )
    state = run(state, "wait", seconds=600)[0]
    assert (
        p.hp(state, "pc") == 1
        and p.actor(state, "pc")["condition"] == "fragile"
    )
    before = deepcopy(state)
    with pytest.raises(ValueError):
        run(state, "reload", weapon="unarmed")
    assert state == before
    state = encounter(state, foes={"second": npc()})
    state = run(state, "end_turn")[0]
    state = run(state, "end_turn", "ally")[0]
    state, _ = attack(state, "second", "pc", "medium-primitive", 20, [1])
    assert p.actor(state, "pc")["condition"] == "dead"


def fragile():
    state = run(downed_pair(), "finish")[0]
    state = run(
        state,
        "stabilize",
        "ally",
        target="pc",
        tools="none",
        dice=[6, 6],
        reroll=[],
        replacements=[],
        reroll_replacements=[],
    )[0]
    return run(state, "wait", seconds=600)[0]


def test_medical_week_and_natural_healing_start_after_recovery():
    state = fragile()
    state = run(
        state,
        "rest",
        "ally",
        actors=["pc", "ally"],
        days=6,
        adequate=True,
        care=4,
        physical_dice={},
        extra_weeks={},
    )[0]
    assert p.actor(state, "pc")["condition"] == "fragile"
    assert p.hp(state, "pc") == 1
    state = run(
        state,
        "rest",
        "ally",
        actors=["pc", "ally"],
        days=1,
        adequate=True,
        care=4,
        physical_dice={},
        extra_weeks={},
    )[0]
    assert (
        p.actor(state, "pc")["condition"] == "healthy"
        and p.hp(state, "pc") == 1
    )
    state = run(
        state,
        "rest",
        "ally",
        actors=["pc", "ally"],
        days=1,
        adequate=True,
        care=4,
        physical_dice={},
        extra_weeks={},
    )[0]
    assert p.hp(state, "pc") == 2


@pytest.mark.parametrize("die,condition", [(20, "healthy"), (1, "dead")])
def test_primitive_care_save_then_d4_weeks(die, condition):
    state = fragile()
    state = run(
        state,
        "rest",
        "ally",
        actors=["pc", "ally"],
        days=30,
        adequate=True,
        care=2,
        physical_dice={"pc": die},
        extra_weeks={"pc": 1},
    )[0]
    assert p.actor(state, "pc")["condition"] == "fragile"
    state = run(
        state,
        "rest",
        "ally",
        actors=["pc", "ally"],
        days=7,
        adequate=True,
        care=2,
        physical_dice={},
        extra_weeks={},
    )[0]
    assert p.actor(state, "pc")["condition"] == condition


def test_nonlethal_incapacitation_recovers_without_fragility():
    state = encounter(make())
    state = run(state, "end_turn")[0]
    state, _ = attack(
        state, "foe", "pc", "medium-primitive", 20, [6], nonlethal=True
    )
    assert p.actor(state, "pc")["condition"] == "incapacitated"
    state = run(state, "finish")[0]
    state = run(state, "wait", seconds=600)[0]
    assert (
        p.hp(state, "pc") == 1
        and p.actor(state, "pc")["condition"] == "healthy"
    )


def psi_spec():
    s = spec("psychic")
    s["psychic_skills"] = ["telekinesis", "telekinesis"]
    s["techniques"] = ["kinetic-transversal"]
    s["foci"] = [
        dict(
            id="psychic-training",
            skill="teleportation",
            background_approved=True,
        )
    ]
    char = c.create_character(s)
    char = c.update_character(char, dict(type="xp", amount=3))
    char = c.update_character(
        char,
        dict(
            type="advance",
            hp_dice=[2, 2],
            focus=dict(id="alert", skill="notice", background_approved=True),
            techniques=[],
        ),
    )
    char = c.update_character(
        char,
        dict(
            type="skill",
            skill="precognition",
            technique=None,
            training="Level-up",
        ),
    )
    state = new_state("synthetic-psi")
    state["schema_version"] = 2
    state["characters"] = {"pc": char}
    return run(state, "enable")[0]


def apport(state, **changes):
    options = dict(
        meters=5,
        visible=True,
        visited=False,
        safe=True,
        planetary=True,
        distances={},
        engaged=[],
    )
    options.update(changes)
    return run(
        state,
        "power",
        ability="personal-apportation",
        target="pc",
        dice=[],
        options=options,
    )


def test_actual_effort_ongoing_scene_day_recover_separately():
    state = psi_spec()
    state = run(
        state,
        "power",
        ability="kinetic-transversal",
        target="pc",
        dice=[],
        options={},
    )[0]
    state = apport(state)[0]
    state = run(
        state,
        "power",
        ability="oracle",
        target="pc",
        dice=[],
        options=dict(
            topic="door",
            changed=False,
            horizon_seconds=60,
            vision="Synthetic warning",
        ),
    )[0]
    assert sorted(p.actor(state, "pc")["commitments"].values()) == [
        "day",
        "ongoing",
        "scene",
    ]
    state = run(state, "finish")[0]
    assert sorted(p.actor(state, "pc")["commitments"].values()) == [
        "day",
        "ongoing",
    ]
    state = run(
        state,
        "power",
        ability="release",
        target="pc",
        dice=[],
        options=dict(effect="kinetic-transversal"),
    )[0]
    assert list(p.actor(state, "pc")["commitments"].values()) == ["day"]
    state = run(
        state,
        "rest",
        actors=["pc"],
        days=1,
        adequate=True,
        care=0,
        physical_dice={},
        extra_weeks={},
    )[0]
    assert not p.actor(state, "pc")["commitments"]


def test_aborted_teleport_spends_effort_but_unknown_destination_does_not():
    state = psi_spec()
    before = deepcopy(state)
    with pytest.raises(ValueError, match="Unknown destination"):
        apport(state, visible=False, visited=False)
    assert state == before
    state, res = apport(state, safe=False)
    assert (
        res["result"]["aborted"]
        and len(p.actor(state, "pc")["commitments"]) == 1
    )


def test_power_prerequisite_and_pool_exhaustion():
    state = psi_spec()
    with pytest.raises(ValueError, match="not known"):
        run(
            state,
            "power",
            ability="spatial-awareness",
            target="pc",
            dice=[],
            options={},
        )
    for _ in range(4):
        state = apport(state)[0]
    with pytest.raises(ValueError, match="Effort"):
        apport(state)


def test_oracle_repeat_topic_guard():
    state = psi_spec()
    options = dict(
        topic="door",
        changed=False,
        horizon_seconds=60,
        vision="Synthetic warning",
    )
    state = run(
        state, "power", ability="oracle", target="pc", dice=[], options=options
    )[0]
    with pytest.raises(ValueError, match="unchanged"):
        run(
            state,
            "power",
            ability="oracle",
            target="pc",
            dice=[],
            options=options,
        )


def test_telepathic_contact_and_psychic_refinement_are_bound():
    state = make("psychic", other=spec("psychic"))
    # Default psychic picks Biopsionics and Teleportation; buy access by legal progression.
    for who, disc in [("pc", "telepathy"), ("ally", "metapsionics")]:
        state = run(state, "character", who, action=dict(type="xp", amount=3))[
            0
        ]
        state = run(
            state,
            "character",
            who,
            action=dict(
                type="advance",
                hp_dice=[1, 1],
                focus=dict(
                    id="connected", skill="connect", background_approved=True
                ),
                techniques=[],
            ),
        )[0]
        state = run(
            state,
            "character",
            who,
            action=dict(
                type="skill", skill=disc, technique=None, training="Academy"
            ),
        )[0]
    state = encounter(state, foes={})
    state = run(
        state,
        "power",
        ability="telepathic-contact",
        target="ally",
        dice=[],
        options=dict(
            visible=True,
            biological=True,
            depth=0,
            information="Synthetic calm",
            save_die=None,
        ),
    )[0]
    _, result = run(
        state,
        "power",
        "ally",
        ability="psychic-refinement",
        target="ally",
        dice=[],
        options=dict(visible_actors=["pc", "ally"]),
    )
    assert result["result"]["detected"][0]["ability"] == "telepathic-contact"


def test_end_to_end_actual_damage_retry_power_save_restore(tmp_path):
    root = tmp_path / "synthetic-complete"
    state = downed_pair()
    state = run(state, "finish")[0]
    storage.initialize(root, "Synthetic complete", state, "2026-12-07")
    storage.checkpoint(root, "wounded")
    req = dict(
        expected_revision=state["revision"],
        at=state["clock"],
        actor="ally",
        operation="ground",
        payload=dict(
            type="power",
            ability="psychic-succor",
            target="pc",
            dice=[3],
            options=dict(remote=False),
        ),
    )
    result = p.execute(root, "heal-once", req)
    saved = storage.load(root)
    assert p.execute(root, "heal-once", req) == result
    assert storage.load(root) == saved
    assert p.hp(saved, "pc") == 4 and p.actor(saved, "pc")["strain"] == 2
    storage.restore(root, "wounded", saved["revision"])
    assert p.hp(storage.load(root), "pc") == 0
    assert p.actor(storage.load(root), "pc")["condition"] == "dying"


def test_persistent_attack_retry_changes_no_damage_ammo_or_sheets(tmp_path):
    campaign = tmp_path / "synthetic-attack"
    state = run(ranged_ready(), "reload", weapon="laser-pistol")[0]
    state = encounter(state, distance=10)
    storage.initialize(campaign, "Synthetic attack", state, "2026-12-07")
    state = storage.load(campaign)
    req = dict(
        expected_revision=state["revision"],
        at=state["clock"],
        actor="pc",
        operation="ground",
        payload=dict(
            type="attack",
            target="foe",
            weapon="laser-pistol",
            die=20,
            damage_dice=[4],
            burst=False,
            cover=0,
            prepared=False,
            luck=False,
            defender_luck=False,
            nonlethal=False,
            miss_die=None,
        ),
    )
    first = p.execute(campaign, "actual-attack", req)
    inventory = storage.inventory(campaign)
    assert p.hp(storage.load(campaign), "foe") == 8
    assert p.actor(storage.load(campaign), "pc")["ammo"]["laser-pistol"] == 9
    assert p.execute(campaign, "actual-attack", req) == first
    assert storage.inventory(campaign) == inventory
    changed = deepcopy(req)
    changed["payload"]["damage_dice"] = [6]
    with pytest.raises(ValueError, match="different inputs"):
        p.execute(campaign, "actual-attack", changed)
    assert storage.inventory(campaign) == inventory


@pytest.mark.parametrize(
    "point",
    [
        "restore-validation",
        "after-file:characters/pc.md",
        "after-file:game-state.json",
        "before-manifest",
        "after-manifest",
    ],
)
@pytest.mark.parametrize("restoring", [False, True])
def test_process_death_recovers_ground_transactions(
    campaign, point, restoring
):
    class ProcessDeath(BaseException):
        pass

    storage.checkpoint(campaign, "before")
    state = storage.load(campaign)
    req = dict(
        expected_revision=state["revision"],
        at=state["clock"],
        actor="pc",
        operation="ground",
        payload=dict(type="reload", weapon="laser-pistol"),
    )
    if restoring:
        p.execute(campaign, "reload", req)
    before = storage.inventory(campaign)

    def die(actual):
        if actual == point:
            raise ProcessDeath()

    with pytest.raises(ProcessDeath):
        if restoring:
            storage.restore(
                campaign, "before", storage.load(campaign)["revision"], die
            )
        else:
            p.execute(campaign, "reload", req, die)
    with pytest.raises(ValueError, match="transaction"):
        storage.load(campaign)
    assert storage.recover(campaign)["status"] == "recovered"
    assert storage.inventory(campaign) == before


def test_opposed_tie_and_expert_reroll_preserve_aid():
    state = encounter(make(other=spec()), distance=10)
    state = run(state, "finish")[0]
    helper = dict(type="check", **check(dice=[6, 6]))
    state = run(
        state,
        "aid",
        "ally",
        target="pc",
        skill="pilot",
        method="Synthetic navigation assistance",
        check=helper,
    )[0]
    own = dict(type="check", **check(dice=[1, 1], reroll=[6, 6]))
    other = dict(type="check", **check(dice=[5, 5]))
    state, res = run(
        state, "opposed", opponent="foe", own=own, other=other, tie_winner="pc"
    )
    assert res["result"] == dict(winner="pc", own=12, other=10)
    assert "aid:pc" not in state["ground"]["effects"]
    assert "expert" in p.actor(state, "pc")["used_scene"]
    # Fresh equal totals: NPC untrained role=0, PC untrained=-1.
    state = run(state, "finish")[0]
    _, res = run(
        state,
        "opposed",
        opponent="foe",
        own=dict(type="check", **check(dice=[5, 6])),
        other=dict(type="check", **check(dice=[5, 5])),
        tie_winner="pc",
    )
    assert res["result"]["winner"] == "pc"


def test_shield_first_shock_then_damage_and_tl4_ignores_shield():
    state = ready(make("warrior", "barbarian"), "pc", "medium-primitive")
    state = encounter(state, foes={"foe": npc(ac=10, shield=True)})
    # AC13 from shield; first eligible Shock is absorbed, next is not.
    state, res = attack(state, weapon="medium-primitive", die=1)
    assert res["result"]["damage"] == 0
    assert p.actor(state, "foe")["shield_round"] == 1
    # Savage Fray's separate Shock helper shares the same shield consumption.
    assert p.shock_only(state, "pc", "foe", "medium-primitive") > 0
    ranged = encounter(
        run(ranged_ready(), "reload", weapon="laser-pistol")[0],
        foes={"foe": npc(ac=15, shield=True)},
        distance=10,
    )
    _, result = attack(ranged, weapon="laser-pistol", die=13, damage_dice=[2])
    # The sourced total hits AC15, not shielded AC16.
    assert result["result"]["total"] == 15 and result["result"]["hit"]


def test_ironhide_remains_when_primitive_armor_is_ignored():
    s = spec("warrior", "barbarian")
    s["foci"] = [dict(id="ironhide", skill=None, background_approved=True)] * 2
    char = c.create_character(s)
    for i, e in enumerate(char["record"]["inventory"]):
        if e["item"] == "hide-armor":
            char = c.update_character(
                char,
                dict(type="move", index=i, location="readied", bundled=False),
            )
    state = new_state("synthetic-ironhide")
    state["schema_version"] = 2
    state["characters"] = {"pc": char}
    state = run(state, "enable")[0]
    assert p.armor(state, "pc", True) == (16, "powered", False)
    state = encounter(state)
    state = run(state, "end_turn")[0]
    _, result = attack(state, "foe", "pc", "medium-primitive", 20, [6])
    assert result["result"]["damage"] == 0


def test_warrior_defensive_intervention_cancels_shock_too():
    state = encounter(make("warrior"))
    state = run(state, "end_turn")[0]
    state, res = attack(
        state, "foe", "pc", "medium-primitive", 20, [6], defender_luck=True
    )
    assert res["result"]["damage"] == 0
    state = rotate(state, "foe")
    before = deepcopy(state)
    with pytest.raises(ValueError, match="already used"):
        attack(
            state, "foe", "pc", "medium-primitive", 20, [6], defender_luck=True
        )
    assert state == before


def test_load_effect_applies_once_and_reverses_by_actual_gear_change():
    state = make("warrior", "barbarian")
    # Strength12: six unpacked rations make Readied load10, burden8.
    state = run(
        state,
        "character",
        action=dict(
            type="buy",
            entry=dict(
                item="rations", quantity=6, location="stowed", bundled=True
            ),
        ),
    )[0]
    index = len(state["characters"]["pc"]["record"]["inventory"]) - 1
    state = run(state, "gear", index=index, location="readied", bundled=False)[
        0
    ]
    load = state["characters"]["pc"]["record"]["derived"]["load"]
    assert load["category"] == "heavy" and load["movement"] == 5
    state = encounter(state, distance=10)
    with pytest.raises(ValueError, match="speed"):
        run(
            state,
            "move",
            meters=6,
            distances={"foe": 16},
            engaged=[],
            terrain="normal",
            second_move=False,
        )
    state = run(
        state,
        "move",
        meters=5,
        distances={"foe": 15},
        engaged=[],
        terrain="normal",
        second_move=False,
    )[0]
    state = run(state, "gear", index=index, location="stowed", bundled=True)[0]
    state = rotate(state)
    _, res = run(
        state,
        "move",
        meters=10,
        distances={"foe": 25},
        engaged=[],
        terrain="normal",
        second_move=False,
    )
    assert res["result"]["movement"] == 10


def test_ongoing_effect_rest_and_scene_entry_reconcile_commitments():
    state = psi_spec()
    state = run(
        state,
        "power",
        ability="kinetic-transversal",
        target="pc",
        dice=[],
        options={},
    )[0]
    state = apport(state)[0]
    state = encounter(state, distance=10)
    assert sorted(p.actor(state, "pc")["commitments"].values()) == ["ongoing"]
    state = run(state, "finish")[0]
    state = run(
        state,
        "rest",
        actors=["pc"],
        days=1,
        adequate=True,
        care=0,
        physical_dice={},
        extra_weeks={},
    )[0]
    assert (
        not p.actor(state, "pc")["commitments"]
        and not state["ground"]["effects"]
    )


def psychic_with(discipline, technique, focus_skill="teleportation"):
    s = spec("psychic")
    s["psychic_skills"] = [discipline] * 2
    s["techniques"] = [technique]
    s["foci"] = [
        dict(
            id="psychic-training", skill=focus_skill, background_approved=True
        )
    ]
    state = new_state("synthetic-technique")
    state["schema_version"] = 2
    state["characters"] = {"pc": c.create_character(s)}
    return run(state, "enable")[0]


def test_kinetic_transversal_moves_at_full_load_speed_and_release_revokes():
    state = psychic_with("telekinesis", "kinetic-transversal")
    state = encounter(state, distance=10)
    state = run(
        state,
        "power",
        ability="kinetic-transversal",
        target="pc",
        dice=[],
        options={},
    )[0]
    state = run(
        state,
        "move",
        meters=10,
        distances={"foe": 20},
        engaged=[],
        terrain="ceiling",
        second_move=False,
    )[0]
    assert not p.actor(state, "pc")["main"]
    state = run(
        state,
        "power",
        ability="release",
        target="pc",
        dice=[],
        options=dict(effect="kinetic-transversal"),
    )[0]
    state = rotate(state)
    with pytest.raises(ValueError, match="Kinetic Transversal"):
        run(
            state,
            "move",
            meters=1,
            distances={"foe": 21},
            engaged=[],
            terrain="ceiling",
            second_move=False,
        )


def test_telekinetic_armory_actual_attack_and_ac_release():
    state = psychic_with("telekinesis", "telekinetic-armory")
    state = encounter(state)
    before = p.armor(state, "pc")[0]
    state = run(
        state,
        "power",
        ability="telekinetic-armory",
        target="pc",
        dice=[],
        options=dict(weapon="medium-advanced"),
    )[0]
    assert p.armor(state, "pc")[0] == 16
    state, res = attack(state, weapon="telekinetic-weapon", damage_dice=[4])
    assert res["result"]["damage"] >= 5
    state = run(
        state,
        "power",
        ability="release",
        target="pc",
        dice=[],
        options=dict(effect="telekinetic-armory"),
    )[0]
    assert p.armor(state, "pc")[0] == before
    assert p.actor(state, "pc")["wielded"] is None
    state = rotate(state)
    with pytest.raises(ValueError, match="not active"):
        attack(state, weapon="telekinetic-weapon")


def test_pressure_field_self_has_no_invented_effort_cost():
    state = psychic_with("telekinesis", "pressure-field")
    state = run(
        state,
        "power",
        ability="pressure-field",
        target="pc",
        dice=[],
        options={},
    )[0]
    assert not p.actor(state, "pc")["commitments"]
    assert (
        state["ground"]["effects"]["pc:pressure-field"]["duration"]
        == "ongoing"
    )
    state = run(
        state,
        "power",
        ability="end-effect",
        target="pc",
        dice=[],
        options=dict(effect="pressure-field"),
    )[0]
    assert not state["ground"]["effects"]


def test_telekinesis_object_prerequisites_and_lifting_boundary():
    state = psi_spec()
    options = dict(
        object="Synthetic crate",
        visible=True,
        touched=False,
        mobile_living=False,
        held=False,
        strength_sufficient=False,
        kilograms=200,
    )
    before = deepcopy(state)
    with pytest.raises(ValueError, match="capacity"):
        run(
            state,
            "power",
            ability="telekinetic-manipulation",
            target="pc",
            dice=[],
            options=dict(options, kilograms=201),
        )
    assert state == before
    state = run(
        state,
        "power",
        ability="telekinetic-manipulation",
        target="pc",
        dice=[],
        options=options,
    )[0]
    with pytest.raises(ValueError, match="first object"):
        run(
            state,
            "power",
            ability="telekinetic-manipulation",
            target="pc",
            dice=[],
            options=options,
        )
    state = run(
        state,
        "power",
        ability="end-effect",
        target="pc",
        dice=[],
        options=dict(effect="telekinetic-manipulation"),
    )[0]
    assert list(p.actor(state, "pc")["commitments"].values()) == ["scene"]


def test_savage_fray_end_turn_and_total_defense_exclusion():
    s = spec("warrior", "barbarian")
    s["foci"] = [
        dict(id="savage-fray", skill="stab", background_approved=True)
    ] * 2
    char = c.create_character(s)
    char = c.update_character(
        char, dict(type="move", index=0, location="readied", bundled=False)
    )
    state = new_state("synthetic-fray")
    state["schema_version"] = 2
    state["characters"] = {"pc": char}
    state = run(state, "enable")[0]
    state = encounter(state, foes={"first": npc(), "second": npc()})
    state = run(state, "wield", weapon="medium-primitive")[0]
    state = run(state, "defend", "second")[
        0
    ]  # True Instant, outside own turn.
    state = run(state, "end_turn")[0]
    assert p.hp(state, "first") == 10 and p.hp(state, "second") == 12
    state, res = attack(state, "first", "pc", "medium-primitive", 20, [1])
    assert res["result"]["hit"]
    state = run(state, "end_turn", "first")[0]
    state, res = attack(state, "second", "pc", "medium-primitive", 20, [6])
    assert not res["result"]["hit"]


def test_telepathy_deep_save_uses_meta_bonus_and_scene_immunity():
    s = spec("psychic")
    s["psychic_skills"] = ["telepathy"] * 2
    s["techniques"] = ["facile-mind"]
    char = c.create_character(s)
    char = c.update_character(char, dict(type="xp", amount=6))
    for dice, choice in [
        ([1, 1], dict(id="alert", skill="notice", background_approved=True)),
        ([1, 1, 1], None),
    ]:
        char = c.update_character(
            char,
            dict(type="advance", hp_dice=dice, focus=choice, techniques=[]),
        )
    char = c.update_character(
        char,
        dict(
            type="skill",
            skill="telepathy",
            technique="far-thought",
            training="Synthetic academy",
        ),
    )
    ally = spec("psychic")
    ally["foci"] = [
        dict(
            id="psychic-training",
            skill="metapsionics",
            background_approved=True,
        )
    ]
    state = new_state("synthetic-deep-contact")
    state["schema_version"] = 2
    state["characters"] = {"pc": char, "ally": c.create_character(ally)}
    state = encounter(run(state, "enable")[0], foes={})
    state = run(state, "finish")[0]
    options = dict(
        visible=True,
        biological=True,
        depth=2,
        information="Synthetic memory",
        save_die=13,
    )
    state, res = run(
        state,
        "power",
        ability="telepathic-contact",
        target="ally",
        dice=[],
        options=options,
    )
    assert res["result"]["resisted"]  # Mental15; 13+Meta2 reaches it.
    before = deepcopy(state)
    with pytest.raises(ValueError, match="immune"):
        run(
            state,
            "power",
            ability="telepathic-contact",
            target="ally",
            dice=[],
            options=dict(options, save_die=1),
        )
    assert state == before


@pytest.mark.parametrize("a,b", [(7, 8), (8, 8), (9, 8)])
def test_actor_bound_threshold_neighbors(a, b):
    # Untrained Pilot -1: totals7,8,9 around target8.
    dice = [a - 3, 4]
    _, res = run(make(), "check", **check(dice=dice, target=b))
    assert res["result"]["outcome"] == ("success" if a >= b else "failure")


@pytest.mark.parametrize(
    "focus_id,skill,purpose,class_id",
    [
        ("healer", "heal", "healing", "expert"),
        ("hacker", "program", "hacking", "expert"),
        ("sniper", "shoot", "execution", "warrior"),
    ],
)
def test_contextual_focus_dice_entitlement(focus_id, skill, purpose, class_id):
    s = spec(class_id)
    s["foci"] = [dict(id=focus_id, skill=skill, background_approved=True)] * 2
    state = new_state("synthetic-focus")
    state["schema_version"] = 2
    state["characters"] = {"pc": c.create_character(s)}
    state = run(state, "enable")[0]
    before = deepcopy(state)
    with pytest.raises(ValueError, match="dice count"):
        run(state, "check", **check(skill=skill, purpose=purpose, dice=[6, 6]))
    assert state == before
    _, res = run(
        state, "check", **check(skill=skill, purpose=purpose, dice=[1, 4, 6])
    )
    # These foci grant their bonus skill at level1 only; level2 is not a
    # second grant. Skill0 + Int0 and the best two dice produce10.
    assert res["result"]["dice_count"] == 3 and res["result"]["total"] == 10


def test_armsman_quick_draw_and_miss_bypass_powered_armor():
    s = spec("warrior", "barbarian")
    s["foci"] = [
        dict(id="armsman", skill="stab", background_approved=True)
    ] * 2
    state = new_state("synthetic-armsman")
    state["schema_version"] = 2
    state["characters"] = {"pc": c.create_character(s)}
    state = encounter(
        run(state, "enable")[0], foes={"foe": npc(ac=18, armor="powered")}
    )
    state = ready(state, "pc", "medium-primitive")
    assert not p.actor(state, "pc")["main"]
    state, res = attack(state, weapon="medium-primitive", die=1, miss_die=4)
    assert not res["result"]["hit"] and res["result"]["damage"] == 4
    state = run(state, "end_turn")[0]
    index = next(
        i
        for i, e in enumerate(state["characters"]["pc"]["record"]["inventory"])
        if e["item"] == "medium-primitive"
    )
    state = run(state, "gear", index=index, location="stowed", bundled=False)[
        0
    ]
    assert state["ground"]["order"][state["ground"]["cursor"]] == "foe"


def test_shocking_assault_two_grants_shock_to_unarmed_attack():
    s = spec("warrior")
    s["foci"] = [
        dict(id="shocking-assault", skill="punch", background_approved=True)
    ] * 2
    state = new_state("synthetic-shock-focus")
    state["schema_version"] = 2
    state["characters"] = {"pc": c.create_character(s)}
    state = encounter(run(state, "enable")[0], foes={"foe": npc(ac=18)})
    state, res = attack(state, die=1)
    assert not res["result"]["hit"] and res["result"]["damage"] == 2
