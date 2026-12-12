"""Synthetic rule-kernel evidence; not full Phase 3 acceptance."""

from copy import deepcopy
from itertools import product

import pytest

from scripts.swn import ground as g


def check(**changes):
    return dict(
        dict(
            dice=[3, 4],
            reroll=[],
            replacements=[],
            modifier=0,
            target=8,
            mode="ordinary",
        ),
        **changes
    )


@pytest.mark.parametrize("a,b", list(product(range(1, 7), repeat=2)))
@pytest.mark.parametrize("modifier,target", [(-1, 8), (0, 8), (2, 10)])
def test_ordinary_outcomes(a, b, modifier, target):
    result = g.check(check(dice=[a, b], modifier=modifier, target=target))
    assert result["outcome"] == (
        "success" if a + b + modifier >= target else "failure"
    )


@pytest.mark.parametrize("values", list(product(range(1, 7), repeat=3)))
def test_specialist_one(values):
    assert g.check(check(dice=list(values), mode="specialist-1"))[
        "total"
    ] == sum(values) - min(values)


def test_exception_paths_and_input_purity():
    req = check(dice=[1, 2, 5, 6], mode="specialist-2")
    before = deepcopy(req)
    assert g.check(req)["total"] == 11
    assert req == before
    assert (
        g.check(check(dice=[1, 1], reroll=[1, 2], mode="expert-reroll"))[
            "total"
        ]
        == 3
    )
    assert (
        g.check(check(dice=[3, 4], reroll=[1, 1], mode="expert-reroll"))[
            "total"
        ]
        == 7
    )
    assert (
        g.check(check(dice=[1, 4], replacements=[6], mode="diplomat"))["total"]
        == 10
    )
    with pytest.raises(ValueError):
        g.check(check(dice=[6, 6], reroll=[1, 1], mode="expert-reroll"))


def attack(**changes):
    return dict(
        dict(
            roll=9,
            hit_bonus=1,
            ac=10,
            damage_dice=[1],
            damage_sides=6,
            damage_bonus=0,
            melee=True,
            shock=2,
            shock_ac=13,
            shock_bonus=1,
            shock_blocked=False,
            weapon_effective=True,
        ),
        **changes
    )


@pytest.mark.parametrize("roll,hit", [(8, False), (9, True), (10, True)])
def test_attack_hit_boundary_and_shock_floor(roll, hit):
    result = g.attack(attack(roll=roll))
    assert result["hit"] == hit
    assert result["damage"] == 3


@pytest.mark.parametrize(
    "changes,damage",
    [
        ({"roll": 1, "ac": 14}, 0),
        ({"roll": 1, "shock_blocked": True}, 0),
        ({"roll": 1, "melee": False}, 0),
        ({"weapon_effective": False}, 0),
        ({"damage_dice": [6]}, 6),
    ],
)
def test_shock_exclusions(changes, damage):
    assert g.attack(attack(**changes))["damage"] == damage


def test_initiative_pc_tie_and_explicit_remaining_tie():
    result = g.initiative(
        dict(
            actors=[
                dict(id="npc", die=4, dexterity=0, pc=False),
                dict(id="pc2", die=3, dexterity=1, pc=True),
                dict(id="pc1", die=4, dexterity=0, pc=True),
            ],
            tie_order=["npc", "pc2", "pc1"],
        )
    )
    assert result["order"] == ["pc2", "pc1", "npc"]


@pytest.mark.parametrize("die,success", [(13, False), (14, True), (15, True)])
def test_save_boundaries(die, success):
    assert (
        g.saving_throw(dict(die=die, target=14, bonus=0))["success"] == success
    )


@pytest.mark.parametrize(
    "tools,base", [("none", 10), ("medkit", 8), ("lazarus", 6)]
)
@pytest.mark.parametrize("rounds", range(6))
def test_stabilization_time_and_patch_cost(tools, base, rounds):
    result = g.stabilization(
        dict(dice=[3, 3], modifier=0, rounds=rounds, tools=tools)
    )
    assert result["target"] == base + rounds
    assert result["stabilized"] == (6 >= base + rounds)
    assert result["patches_spent"] == int(tools == "lazarus")


def test_stabilization_deadline():
    with pytest.raises(ValueError):
        g.stabilization(
            dict(dice=[6, 6], modifier=3, rounds=6, tools="lazarus")
        )


def test_effort_lifecycle_is_pure_and_not_a_power_activation():
    commitments = {"a": "ongoing", "b": "scene", "c": "day"}
    req = dict(
        maximum=3,
        commitments=commitments,
        operation="scene-end",
        id=None,
        duration=None,
    )
    assert g.effort(req)["commitments"] == {"a": "ongoing", "c": "day"}
    assert commitments == {"a": "ongoing", "b": "scene", "c": "day"}
    assert g.effort(dict(req, operation="night-rest"))["available"] == 3
    with pytest.raises(ValueError):
        g.effort(dict(req, operation="commit", id="d", duration="day"))
    with pytest.raises(ValueError):
        g.effort(dict(req, operation="release", id="c"))
    assert g.effort(dict(req, operation="release", id="a"))["available"] == 1


@pytest.mark.parametrize(
    "addition,allowed,new", [(0, True, 9), (1, True, 10), (2, False, 9)]
)
def test_strain_limit(addition, allowed, new):
    result = g.strain(
        dict(
            current=9,
            constitution=10,
            addition=addition,
            rested=False,
            fed=True,
            healthy=True,
        )
    )
    assert result["permitted"] == allowed
    assert result["strain"] == new


def test_preview_never_claims_an_executed_action():
    req = dict(operation="attack", payload=attack())
    before = deepcopy(req)
    result = g.preview(req)
    assert result["status"] == "preview"
    assert result["campaign_mutated"] is False
    assert result["legality_validated"] is False
    assert req == before


@pytest.mark.parametrize(
    "operation,payload",
    [
        ("attack", attack(roll=True)),
        ("check", check(dice=[0, 6])),
        ("save", dict(die=21, target=14, bonus=0)),
        (
            "strain",
            dict(
                current=9,
                constitution=10,
                addition=True,
                rested=False,
                fed=True,
                healthy=True,
            ),
        ),
    ],
)
def test_malformed_nested_inputs_rejected(operation, payload):
    with pytest.raises(ValueError):
        g.preview(dict(operation=operation, payload=payload))
