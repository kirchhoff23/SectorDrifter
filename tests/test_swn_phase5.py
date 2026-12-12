"""Synthetic A16–A18 designs, ship turns, transit and faction transactions."""

import json
from copy import deepcopy

import pytest

from scripts.swn import (
    factions,
    play,
    sectors,
    ships,
    space,
    storage,
    story,
    views,
)
from scripts.swn.state import validate
from tests.test_swn_phase4 import activate


def request(state, kind, **data):
    return dict(
        operation="space",
        actor="gm",
        expected_revision=state["revision"],
        at=state["clock"],
        payload=dict(type=kind, **data),
    )


def act(state, kind, **data):
    return space.transition(
        state, "space-" + str(state["revision"]), request(state, kind, **data)
    )[0]


def foundation():
    s = act(activate(), "enable", seed="synthetic-space", count=4)
    # Explicit GM world overrides: a small connected, known synthetic chart.
    keys = list(s["space"]["worlds"])
    for index, key in enumerate(keys):
        w = deepcopy(s["space"]["worlds"][key])
        w.update(q=index, r=0, tech_level=4, population=5000000, shipyard=True)
        # Set coordinates together before validation to avoid temporary collision.
        s["space"]["worlds"][key] = w
    s["space"]["sector"]["links"] = sorted(
        [sorted([a, b]) for a in keys for b in keys if a < b]
    )
    validate(s)
    return s


def funded():
    return act(
        foundation(),
        "treasury",
        amount=100000000,
        reason="Synthetic fixture allocation",
    )


def add_ship(
    s,
    key="ship",
    owner="player",
    blueprint=None,
    pcs=None,
    npcs=2,
    skill=1,
    attack=2,
):
    return act(
        s,
        "ship",
        id=key,
        name="Synthetic " + key,
        blueprint=blueprint or ships.spec(),
        owner=owner,
        world=next(iter(s["space"]["worlds"])),
        pcs=(["pc"] if owner == "player" else []) if pcs is None else pcs,
        npcs=npcs,
        skill=skill,
        attack=attack,
        cp=5,
        purchase=owner == "player",
    )


def stocked(s, key="ship", days=60):
    return act(s, "stock", ship=key, days=days, loads=1, ammunition={})


def assignments(who="pc"):
    return dict.fromkeys(ships.DEPARTMENTS, who)


def engagement(weapon="multifocal-laser"):
    d = ships.spec()
    d["weapons"] = [weapon]
    s = stocked(add_ship(funded(), blueprint=d))
    s = add_ship(s, "enemy", "gm", npcs=3)
    return act(
        s,
        "engage",
        ships=["ship", "enemy"],
        pilots={"ship": "pc", "enemy": "npc-1"},
        initiative={"ship": 8, "enemy": 1},
        heads={"ship": assignments(), "enemy": assignments("npc-1")},
    )


def action(s, dept, kind, **inputs):
    return act(s, "ship-action", department=dept, action=kind, inputs=inputs)


def shot(**data):
    value = dict(
        weapon="w:0",
        gunner="pc",
        target="enemy",
        skill="shoot",
        hit=20,
        damage=[4],
        flak_hit=None,
        flak_damage=[],
        warrior=False,
        system=None,
        response=dict(burst=False, gravity=None, crisis=None, mortal=None),
    )
    value.update(data)
    return value


def faction(s, key="alpha", ratings=None, tags=None):
    return act(
        s,
        "faction",
        id=key,
        name="Synthetic " + key,
        ratings=ratings or dict(force=2, cunning=2, wealth=2),
        homeworld=next(iter(s["space"]["worlds"])),
        tags=tags or [],
        governments=[],
        faccreds=20,
    )


def asset(s, key="unit", owner="alpha", typ="security-personnel"):
    return act(
        s,
        "asset",
        id=key,
        owner=owner,
        asset_type=typ,
        world=next(iter(s["space"]["worlds"])),
        permission=True,
        reason="Synthetic initial roster",
    )


def plan(s, owner, kind="wait", operations=None, goal=None):
    return dict(
        action=kind,
        operations=operations or [],
        upkeep_order=[
            k for k, a in factions.units(s).items() if a["owner"] == owner
        ],
        upgrades=[],
        goal=goal,
        abandon=False,
    )


def round_request(s, plans):
    return request(
        s,
        "faction-turn",
        roster=list(plans),
        die_sides=len(plans),
        initiative=[1],
        plans=plans,
    )


@pytest.mark.parametrize("hull", list(ships.DATA["hulls"]))
def test_catalog_empty_hulls(hull):
    d = ships.design(ships.spec(hull))
    r = ships.DATA["hulls"][hull]
    assert d["price"] == r["price"] and d["mass_left"] == r["mass"]
    assert d["drive"] == (0 if r["station"] else 1)


def test_catalog_counts_and_provenance():
    for group, count, page in [
        ("hulls", 12, 95),
        ("fittings", 43, 97),
        ("defenses", 9, 101),
        ("weapons", 18, 103),
    ]:
        assert len(ships.DATA[group]) == count
        assert {
            r["source"]["printed_page"] for r in ships.DATA[group].values()
        } == {page}
    assert (
        len(ships.DATA["assets"]) == 72
        and len(ships.DATA["world_tags"]) == 100
    )


def test_primary_tables_worked_ship_discrepancy():
    d = ships.spec()
    d.update(
        fittings={
            "drive-2": 1,
            "atmospheric-configuration": 1,
            "fuel-scoops": 1,
            "fuel-bunkers": 1,
            "ships-locker": 1,
            "cargo-space": 7,
        },
        weapons=["fractal-impact-charge"],
        magazines={},
        ammo={"w:0": 8},
    )
    result = ships.design(d)
    assert result["price"] == 949000
    assert result["cargo_kg"] == 140000
    assert result["ammo_capacity"] == {"w:0": 8}
    assert result["mass_left"] == 0


@pytest.mark.parametrize(
    "change",
    [
        dict(fittings={"drive-2": 1, "drive-3": 1}),
        dict(fittings={"system-drive": 1, "drive-2": 1}),
        dict(fittings={"psionic-anchorpoint": 1}),
        dict(weapons=["singularity-gun"]),
        dict(weapons=["multifocal-laser"] * 3),
        dict(fittings={"cargo-space": 16}),
        dict(defenses=["burst-ecm-generator"] * 2),
        dict(fittings={"fuel-scoops": 2}),
        dict(ammo={"w:0": 1}),
        dict(tech_access=True),
        dict(fittings={"drive-4": 1}),
    ],
)
def test_illegal_designs(change):
    d = ships.spec()
    d.update(change)
    with pytest.raises((ValueError, TypeError)):
        ships.design(d)


def test_system_drive_scaling_and_workshop_rounding():
    d = ships.spec()
    d["fittings"] = {"system-drive": 1, "workshop": 1}
    out = ships.design(d)
    assert (
        out["price"] == 455000
        and out["power_left"] == 11
        and out["mass_left"] == 18
    )
    assert not out["interstellar"]


def test_fitting_slots_survive_canonical_json_sorting_and_storage(tmp_path):
    d = ships.spec()
    d["fittings"] = {"drive-3": 1, "cargo-space": 1, "fuel-bunkers": 1}
    assert ships.design(d) == ships.design(
        json.loads(json.dumps(d, sort_keys=True))
    )
    s = add_ship(funded(), blueprint=d)
    root = tmp_path / "stable-slots"
    storage.initialize(root, "Synthetic ordered fittings", s, "2026-12-08")
    assert storage.load(root) == s


@pytest.mark.parametrize("seed", ["one", "two", "three", "four", "five", "六"])
@pytest.mark.parametrize("count", [1, 2, 20, 30, 80])
def test_generated_sector_reproducible_connected(seed, count):
    a = sectors.generate(seed, count)
    assert a == sectors.generate(seed, count)
    assert len(a["worlds"]) == count
    coords = {(w["q"], w["r"]) for w in a["worlds"].values()}
    assert len(coords) == count
    for w in a["worlds"].values():
        sectors.validate_world(w)
    reached = {next(iter(a["worlds"]))}
    while True:
        expanded = reached | {
            p for pair in a["links"] if set(pair) & reached for p in pair
        }
        if expanded == reached:
            break
        reached = expanded
    assert reached == set(a["worlds"])


def test_enable_explicit_and_retry_before_revision():
    s = activate()
    req = request(s, "enable", seed="fixture", count=3)
    a, r = space.transition(s, "enable", req)
    b, r2 = space.transition(a, "enable", req)
    assert a == b and r == r2 and a["schema_version"] == 5
    req["payload"]["seed"] = "changed"
    with pytest.raises(ValueError):
        space.transition(a, "enable", req)
    with pytest.raises(ValueError):
        act(a, "enable", seed="new", count=3)


def test_ship_purchase_stocks_cargo_and_wallet_are_atomic():
    s = funded()
    before = deepcopy(s)
    s["space"]["treasury"] = 1
    with pytest.raises(ValueError):
        add_ship(s)
    assert before["space"]["ships"] == {}
    s = add_ship(before)
    base = s["space"]["treasury"]
    s = stocked(s, days=10)
    assert s["space"]["treasury"] == base - 600 - 500
    s = act(s, "transfer", character="pc", amount=10, direction="withdraw")
    assert (
        s["characters"]["pc"]["credits"]
        == before["characters"]["pc"]["credits"] + 10
    )
    with pytest.raises(ValueError):
        act(
            s,
            "cargo",
            ship="ship",
            id="too-big",
            name="Cargo",
            kg=1,
            quote=1,
            direction="buy",
            reason="No hold",
        )


def test_accounting_segmentation_and_supply_failure():
    s = stocked(add_ship(funded()), days=10)
    a = act(s, "advance", seconds=1001, reason="Synthetic wait")
    b = act(
        act(s, "advance", seconds=501, reason="First"),
        "advance",
        seconds=500,
        reason="Second",
    )
    assert a["space"]["treasury"] == b["space"]["treasury"]
    assert a["space"]["ships"] == b["space"]["ships"]
    old = deepcopy(s)
    with pytest.raises(ValueError):
        act(s, "advance", seconds=11 * ships.DAY, reason="Insufficient food")
    assert s == old


def test_travel_auto_drill_fuel_time_wages_and_replay():
    s = stocked(add_ship(funded()), days=20)
    keys = list(s["space"]["worlds"])
    s = act(
        s,
        "rutter",
        origin=keys[0],
        destination=keys[1],
        charted_at=s["clock"],
        known=True,
    )
    s = act(
        s,
        "travel",
        ship="ship",
        pilot="pc",
        region="rim",
        point="transition-zone",
        trim=False,
        dice=[],
        reroll=[],
    )
    treasury = s["space"]["treasury"]
    start = s["clock"]
    req = request(
        s,
        "drill",
        ship="ship",
        pilot="pc",
        destination=keys[1],
        rutter=keys[0] + ":" + keys[1],
        trim=False,
        rush=False,
        dice=[],
        reroll=[],
        mishap=None,
    )
    a, r = space.transition(s, "drill-once", req)
    assert a["clock"] - start == 6 * ships.DAY + 1800
    assert a["space"]["ships"]["ship"]["fuel"] == 0
    assert a["space"]["ships"]["ship"]["position"]["world"] == keys[1]
    assert a["space"]["treasury"] < treasury
    assert space.transition(a, "drill-once", req) == (a, r)


def test_failed_drill_retains_voyage_single_fuel_and_recheck():
    s = stocked(add_ship(funded()), days=30)
    keys = list(s["space"]["worlds"])
    s = act(
        s,
        "travel",
        ship="ship",
        pilot="pc",
        region="rim",
        point="transition-zone",
        trim=False,
        dice=[],
        reroll=[],
    )
    mishap = dict(
        dice=[4, 5, 5], choice=None, systems=[], scatter=[], emergence=None
    )
    s = act(
        s,
        "drill",
        ship="ship",
        pilot="npc-1",
        destination=keys[1],
        rutter=None,
        trim=False,
        rush=False,
        dice=[1, 1],
        reroll=[],
        mishap=mishap,
    )
    assert s["space"]["ships"]["ship"]["voyage"] is not None
    assert s["space"]["ships"]["ship"]["fuel"] == 0
    s = act(
        s, "drill-recheck", ship="ship", dice=[6, 6], reroll=[], mishap=None
    )
    assert s["space"]["ships"]["ship"]["voyage"] is None
    assert s["space"]["ships"]["ship"]["fuel"] == 0


def test_single_actor_departments_cp_fire_retry_and_exclusion():
    s = engagement()
    for dept in ("bridge", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="gunnery")
    assert s["space"]["combat"]["turns"]["ship"]["cp"] == 4
    req = request(
        s,
        "ship-action",
        department="gunnery",
        action="fire-one",
        inputs=dict(shots=[shot()], targeted=False),
    )
    a, r = space.transition(s, "fire", req)
    assert r["result"]["result"]["shots"][0]["damage"] == 4
    assert a["space"]["ships"]["enemy"]["hp"] == 16
    assert a["space"]["combat"]["turns"]["ship"]["cp"] == 2
    assert space.transition(a, "fire", req) == (a, r)
    with pytest.raises(ValueError):
        action(a, "gunnery", "duty", reason="Cannot mix categories")
    with pytest.raises(ValueError):
        act(a, "advance", seconds=1, reason="Combat bypass")
    with pytest.raises(ValueError):
        story.transition(
            a,
            "bad",
            dict(
                operation="story",
                actor="gm",
                at=a["clock"],
                expected_revision=a["revision"],
                payload=dict(
                    type="advance", seconds=900, reason="Combat bypass"
                ),
            ),
        )


def test_ammunition_and_system_target_halved_before_armor():
    d = ships.spec()
    d.update(weapons=["fractal-impact-charge"], ammo={"w:0": 2})
    s = stocked(add_ship(funded(), blueprint=d))
    s = add_ship(s, "enemy", "gm", npcs=3)
    s = act(
        s,
        "engage",
        ships=["ship", "enemy"],
        pilots={"ship": "pc", "enemy": "npc-1"},
        initiative={"ship": 8, "enemy": 1},
        heads={"ship": assignments(), "enemy": assignments("npc-1")},
    )
    for dept in ("bridge", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="gunnery")
    s = action(s, "gunnery", "target-system")
    s = action(
        s,
        "gunnery",
        "fire-one",
        shots=[shot(damage=[6, 5], system="drive")],
        targeted=True,
    )
    assert s["space"]["ships"]["ship"]["ammo"]["w:0"] == 1
    assert s["space"]["ships"]["enemy"]["hp"] == 14
    assert s["space"]["ships"]["enemy"]["drive_damage"] == 1


def test_ship_round_advances_once_and_engineering_repairs():
    s = engagement()
    s["space"]["ships"]["ship"]["hp"] = 10
    for dept in ("bridge", "gunnery", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="engineering")
    s = action(
        s, "engineering", "damage-control", dice=[6, 6], reroll=[], system=None
    )
    # The default character is not automatically a trained ship engineer.
    assert s["space"]["combat"]["turns"]["ship"]["damage_controls"] == 1
    s = act(s, "ship-turn", heads=assignments("npc-1"))
    assert s["clock"] == 0
    s = act(s, "ship-turn", heads=assignments())
    assert s["clock"] == 900 and s["space"]["combat"]["round"] == 2


def test_crisis_negates_hit_and_explicit_repair():
    s = engagement()
    for dept in ("bridge", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="gunnery")
    c = dict(
        die=4, system=None, cargo_die=None, breach=[], victim=None, mortal=None
    )
    s = action(
        s,
        "gunnery",
        "fire-one",
        shots=[
            shot(
                response=dict(burst=False, gravity=None, crisis=c, mortal=None)
            )
        ],
        targeted=False,
    )
    assert s["space"]["ships"]["enemy"]["hp"] == 20
    assert s["space"]["combat"]["turns"]["enemy"]["crises"][0]["kind"] == 4
    s = act(s, "ship-turn", heads=assignments("npc-1"))
    with pytest.raises(ValueError):
        action(s, "bridge", "evasive", dice=[6, 6], reroll=[], system=None)


def test_faction_income_attack_base_cap_and_retry():
    s = asset(faction(faction(foundation()), "beta"), typ="security-personnel")
    # Source: FvF, 1d3+1 damage; base HP caps the faction HP loss.
    w = next(iter(s["space"]["worlds"]))
    factions.faction(s, "beta")["bases"][w]["hp"] = 1
    attack = dict(
        attacker="unit",
        defender_faction="beta",
        defender="base",
        bypass=False,
        attack=dict(dice=[10], ones=[]),
        defense=dict(dice=[1], ones=[]),
        attack_tags=[],
        defense_tags=[],
        damage=[3],
        counter=[],
        side_effect={},
        rescue={},
    )
    plans = {
        "alpha": plan(s, "alpha", "attack", [attack]),
        "beta": plan(s, "beta"),
    }
    req = round_request(s, plans)
    a, r = space.transition(s, "round", req)
    assert factions.faction(a, "alpha")["faccreds"] == 22
    assert factions.faction(a, "beta")["hp"] == 9
    assert w not in factions.faction(a, "beta")["bases"]
    assert space.transition(a, "round", req) == (a, r)


def test_faction_purchase_delays_and_multiple_action_rejection():
    s = faction(foundation())
    w = next(iter(s["space"]["worlds"]))
    purchase = dict(
        id="new", type="security-personnel", world=w, permission=True
    )
    req = round_request(s, {"alpha": plan(s, "alpha", "buy", [purchase])})
    a, _ = space.transition(s, "buy", req)
    assert factions.units(a)["new"]["ready"] == 2 and not factions.alive(
        a, factions.units(a)["new"]
    )
    assert factions.faction(a, "alpha")["faccreds"] == 20
    req["payload"]["plans"]["alpha"]["operations"].append(
        dict(purchase, id="second")
    )
    with pytest.raises(ValueError):
        space.transition(s, "bad-buy", req)
    assert not factions.units(s)


def test_faction_stealth_target_and_remote_attack_rejected():
    s = asset(
        asset(faction(faction(foundation()), "beta", tags=["secretive"])),
        "hidden",
        "beta",
    )
    attack = dict(
        attacker="unit",
        defender_faction="beta",
        defender="hidden",
        bypass=False,
        attack=dict(dice=[10], ones=[]),
        defense=dict(dice=[1], ones=[]),
        attack_tags=[],
        defense_tags=[],
        damage=[3],
        counter=[],
        side_effect={},
        rescue={},
    )
    req = round_request(
        s,
        {
            "alpha": plan(s, "alpha", "attack", [attack]),
            "beta": plan(s, "beta"),
        },
    )
    with pytest.raises(ValueError):
        space.transition(s, "hidden-attack", req)


def test_faction_goals_xp_and_mandatory_upkeep():
    s = faction(foundation())
    for index in range(4):
        goal = (
            dict(kind="peaceable-kingdom", target=None) if index == 0 else None
        )
        s, _ = space.transition(
            s,
            "peace-" + str(index),
            round_request(s, {"alpha": plan(s, "alpha", goal=goal)}),
        )
    assert factions.faction(s, "alpha")["xp6"] == 6
    assert factions.faction(s, "alpha")["goal"] is None


def test_public_packet_has_no_hidden_factions_or_enemy_ships():
    s = add_ship(add_ship(funded()), "PRIVATE-ENEMY".lower(), "gm", npcs=3)
    s = faction(s)
    factions.faction(s, "alpha")["name"] = "SECRET-STRATEGY-551"
    w = next(iter(s["space"]["worlds"]))
    s["space"]["worlds"][w]["name"] = "HIDDEN-WORLD-552"
    packet = views.packet(s)
    text = json.dumps(packet)
    assert all(
        v not in text
        for v in ("SECRET-STRATEGY-551", "HIDDEN-WORLD-552", "private-enemy")
    )
    assert views.resume_packet(packet)["version"] == 2
    bad = deepcopy(packet["context"])
    bad["space"]["factions"] = {}
    with pytest.raises(ValueError):
        views.validate_context(bad)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda s: s["space"].update(version=True),
        lambda s: s["space"].update(treasury=-1),
        lambda s: s["space"]["ships"]["ship"]["derived"].update(price=1),
        lambda s: s["space"]["ships"]["ship"].update(fuel=99),
        lambda s: s["space"]["ships"]["ship"]["systems"].update(
            drive="magical"
        ),
        lambda s: s["space"]["ships"]["ship"]["crew"].update(pcs=["unknown"]),
        lambda s: s["space"]["ships"]["ship"].update(ammo={"fake": 1}),
        lambda s: s["space"]["sector"].update(links=[["unknown", "world"]]),
    ],
)
def test_nested_corruption_rejected(mutation):
    s = add_ship(funded())
    mutation(s)
    with pytest.raises((ValueError, KeyError, TypeError)):
        validate(s)


def test_checkpoint_and_fault_recovery_cover_all_space_owners(tmp_path):
    s = stocked(asset(faction(add_ship(funded()))))
    root = tmp_path / "campaign"
    storage.initialize(root, "Synthetic space", s, "2026-12-08")
    storage.checkpoint(root, "before")
    req = request(s, "advance", seconds=86400, reason="Synthetic expense")

    def interrupt(point):
        if point == "before-manifest":
            raise RuntimeError("Injected interruption")

    with pytest.raises(RuntimeError):
        space.execute(root, "expense", req, interrupt)
    storage.recover(root)
    assert storage.load(root) == s
    result = space.execute(root, "expense", req)
    assert result["revision"] == s["revision"] + 1
    updated = storage.load(root)
    assert updated["space"]["treasury"] == s["space"]["treasury"] - 200
    storage.restore(root, "before", updated["revision"])
    restored = storage.load(root)
    assert restored["revision"] == updated["revision"] + 1
    restored["revision"] = s["revision"]
    assert restored == s


def defensive_engagement(defense, hull="free-merchant", npcs=3, ammo=None):
    d = ships.spec()
    d["weapons"] = ["multifocal-laser"]
    s = stocked(add_ship(funded(), blueprint=d))
    d = ships.spec(hull)
    d["defenses"] = [defense]
    d["ammo"] = ammo or {}
    s = add_ship(s, "enemy", "gm", blueprint=d, npcs=npcs)
    s = act(
        s,
        "engage",
        ships=["ship", "enemy"],
        pilots={"ship": "pc", "enemy": "npc-1"},
        initiative={"ship": 8, "enemy": 1},
        heads={"ship": assignments(), "enemy": assignments("npc-1")},
    )
    for dept in ("bridge", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="gunnery")
    return s


def test_untrained_gunnery_uses_normal_attack_minus_two():
    s = engagement()
    for dept in ("bridge", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="gunnery")
    req = request(
        s,
        "ship-action",
        department="gunnery",
        action="fire-one",
        inputs=dict(shots=[shot(hit=15)], targeted=False),
    )
    a, r = space.transition(s, "untrained", req)
    report = r["result"]["result"]["shots"][0]
    assert (
        report["bonus"] == -2
        and not report["hit"]
        and a["space"]["ships"]["enemy"]["hp"] == 20
    )


def test_burst_ecm_is_once_per_engagement():
    s = defensive_engagement("burst-ecm-generator")
    q = shot(response=dict(burst=True, gravity=None, crisis=None, mortal=None))
    s = action(s, "gunnery", "fire-one", shots=[q], targeted=False)
    assert s["space"]["ships"]["enemy"]["hp"] == 20
    with pytest.raises(ValueError, match="Burst ECM"):
        action(s, "gunnery", "fire-one", shots=[q], targeted=False)


@pytest.mark.parametrize("die,damage", [(1, 0), (2, 4), (6, 4)])
def test_gravity_displacer_negates_only_one_on_d6(die, damage):
    s = defensive_engagement("grav-eddy-displacer")
    s = action(
        s,
        "gunnery",
        "fire-one",
        shots=[
            shot(
                response=dict(
                    burst=False, gravity=die, crisis=None, mortal=None
                )
            )
        ],
        targeted=False,
    )
    assert s["space"]["ships"]["enemy"]["hp"] == 20 - damage


def test_foxer_consumes_real_ammo_and_changes_hit_threshold():
    s = defensive_engagement("foxer-drones", "large-station", 100, {"d:0": 1})
    q = shot(
        hit=19,
        response=dict(
            burst=False, gravity=None, crisis=None, mortal=None, foxer=True
        ),
    )
    req = request(
        s,
        "ship-action",
        department="gunnery",
        action="fire-one",
        inputs=dict(shots=[q], targeted=False),
    )
    a, r = space.transition(s, "foxer", req)
    hit = r["result"]["result"]["shots"][0]
    assert (
        hit["ac"] == 19
        and not hit["hit"]
        and a["space"]["ships"]["enemy"]["ammo"]["d:0"] == 0
    )


def test_hardened_overlay_reduces_ap_before_armor():
    s = defensive_engagement(
        "hardened-polyceramic-overlay", "large-station", 100
    )
    req = request(
        s,
        "ship-action",
        department="gunnery",
        action="fire-one",
        inputs=dict(shots=[shot()], targeted=False),
    )
    a, r = space.transition(s, "overlay", req)
    hit = r["result"]["result"]["shots"][0]
    assert (
        hit["ap"] == 15
        and hit["armor"] == 20
        and hit["damage"] == 0
        and a["space"]["ships"]["enemy"]["hp"] == 120
    )


def test_star_captain_real_focus_applies_every_turn_and_once_instant():
    from scripts.swn import characters, ship_combat

    s = funded()
    spec = characters.quick_spec(class_id="warrior")
    spec["replacements"] = []
    spec["foci"] = [
        dict(id="star-captain", skill="lead", background_approved=True)
    ] * 2
    s["characters"]["pc"] = characters.create_character(spec)
    d = ships.spec()
    d["weapons"] = ["multifocal-laser"]
    s = stocked(add_ship(s, blueprint=d))
    s = add_ship(s, "enemy", "gm", npcs=3)
    s = act(
        s,
        "engage",
        ships=["ship", "enemy"],
        pilots={"ship": "pc", "enemy": "npc-1"},
        initiative={"ship": 8, "enemy": 1},
        heads={"ship": assignments(), "enemy": assignments("npc-1")},
    )
    assert (
        s["space"]["combat"]["turns"]["ship"]["cp"] == 2
        and s["space"]["combat"]["turns"]["ship"]["temporary_hp"] == 4
    )
    c = ship_combat.crisis(
        s,
        "ship",
        dict(
            die=4,
            system=None,
            cargo_die=None,
            breach=[],
            victim=None,
            mortal=None,
        ),
    )
    s = act(
        s,
        "captain-crisis",
        ship="ship",
        crisis=c,
        reason="Rally damage-control crew",
    )
    c = ship_combat.crisis(
        s,
        "ship",
        dict(
            die=4,
            system=None,
            cargo_die=None,
            breach=[],
            victim=None,
            mortal=None,
        ),
        True,
    )
    with pytest.raises(ValueError):
        act(s, "captain-crisis", ship="ship", crisis=c, reason="Cannot repeat")
    s = act(s, "ship-turn", heads=assignments("npc-1"))
    s = act(s, "ship-turn", heads=assignments())
    assert s["space"]["combat"]["turns"]["ship"]["cp"] == 2


def high_factions():
    s = foundation()
    for w in s["space"]["worlds"].values():
        w["tech_level"] = 5
    s = faction(
        faction(s, ratings=dict(force=8, cunning=8, wealth=8)),
        "beta",
        ratings=dict(force=8, cunning=8, wealth=8),
    )
    return s


def test_faction_purchase_not_ready_until_own_next_turn():
    s = faction(faction(foundation()), "beta")
    w = next(iter(s["space"]["worlds"]))
    plans = {
        "alpha": plan(
            s,
            "alpha",
            "buy",
            [
                dict(
                    id="new",
                    type="security-personnel",
                    world=w,
                    permission=True,
                )
            ],
        ),
        "beta": plan(s, "beta"),
    }
    s, _ = space.transition(s, "buy", round_request(s, plans))
    # Beta starts the next global round; Alpha's purchase must still be unavailable.
    fs = s["space"]["factions"]
    fs["round"] += 1
    assert not factions.alive(s, factions.units(s)["new"])


def test_informers_reveal_hidden_without_visible_target():
    s = asset(asset(high_factions(), "spy", typ="informers"), "hidden", "beta")
    factions.units(s)["hidden"]["stealth"] = True
    op = dict(
        attacker="spy",
        defender_faction="beta",
        defender=None,
        bypass=False,
        attack=dict(dice=[10], ones=[]),
        defense=dict(dice=[2], ones=[]),
        attack_tags=[],
        defense_tags=[],
        damage=[],
        counter=[],
        side_effect={},
        rescue={},
    )
    s, _ = space.transition(
        s,
        "inform",
        round_request(
            s,
            {
                "alpha": plan(s, "alpha", "attack", [op]),
                "beta": plan(s, "beta"),
            },
        ),
    )
    assert not factions.units(s)["hidden"]["stealth"]


def test_false_front_nullifies_whole_killing_blow():
    s = asset(asset(high_factions()), "front", typ="false-front")
    hp = factions.units(s)["unit"]["hp"]
    assert factions.hurt(s, "unit", 99, "beta", dict(false_front="front")) == 0
    assert factions.units(s)["unit"][
        "hp"
    ] == hp and "front" not in factions.units(s)
    validate(s)


def test_boltholes_protection_repair_and_loss():
    s = asset(asset(high_factions()), "shelter", typ="boltholes")
    factions.hurt(s, "unit", 99, "beta")
    assert factions.units(s)["unit"][
        "protected_by"
    ] == "shelter" and not factions.alive(s, factions.units(s)["unit"])
    factions.action(
        s, "alpha", "repair", [dict(asset="unit", blocks=1, rounding="up")]
    )
    assert factions.units(s)["unit"]["protected_by"] is None
    factions.hurt(s, "unit", 99, "beta")
    factions.hurt(s, "shelter", 99, "beta")
    assert not factions.units(s)
    validate(s)


def test_faction_transport_provider_radius_and_sedition_cleanup():
    s = asset(
        asset(high_factions(), "carrier", typ="covert-shipping"),
        "troop",
        typ="hitmen",
    )
    worlds = list(s["space"]["worlds"])
    factions.units(s)["troop"]["world"] = worlds[1]
    before = factions.faction(s, "alpha")["faccreds"]
    factions.action(
        s,
        "alpha",
        "use",
        [
            dict(
                asset="carrier",
                ability="transport",
                options=dict(
                    assets=["troop"], destination=worlds[2], permission=True
                ),
            )
        ],
    )
    assert factions.units(s)["troop"]["world"] == worlds[2]
    assert factions.faction(s, "alpha")["faccreds"] == before - 1
    validate(s)


def test_tripwire_requires_and_applies_actual_reaction():
    s = asset(high_factions(), "cells", "beta", "tripwire-cells")
    factions.faction(s, "alpha")["tags"] = ["secretive"]
    w = next(iter(s["space"]["worlds"]))
    plans = {
        "alpha": plan(
            s,
            "alpha",
            "buy",
            [
                dict(
                    id="new",
                    type="security-personnel",
                    world=w,
                    permission=True,
                )
            ],
        ),
        "beta": plan(s, "beta"),
    }
    req = round_request(s, plans)
    with pytest.raises(ValueError, match="reaction"):
        space.transition(s, "no-dice", req)
    req["payload"]["reactions"] = {
        "tripwire:cells:new": dict(
            attack=dict(dice=[10], ones=[]),
            defense=dict(dice=[2], ones=[]),
            attack_tags=[],
            defense_tags=[],
        )
    }
    a, _ = space.transition(s, "tripwire", req)
    assert not factions.units(a)["new"]["stealth"]


def test_lobbyists_withdraw_permission_without_spending_asset_price():
    s = asset(high_factions(), "lobby", "beta", "lobbyists")
    w = next(iter(s["space"]["worlds"]))
    req = round_request(
        s,
        {
            "alpha": plan(
                s,
                "alpha",
                "buy",
                [
                    dict(
                        id="new",
                        type="elite-skirmishers",
                        world=w,
                        permission=True,
                    )
                ],
            ),
            "beta": plan(s, "beta"),
        },
    )
    req["payload"]["reactions"] = {
        "lobby:lobby:alpha:"
        + w: dict(
            attack=dict(dice=[10], ones=[]),
            defense=dict(dice=[2], ones=[]),
            attack_tags=[],
            defense_tags=[],
        )
    }
    a, _ = space.transition(s, "lobby", req)
    assert (
        "new" not in factions.units(a)
        and factions.faction(a, "alpha")["faccreds"] == 28
    )


def test_faction_seizure_three_full_turns_and_goal_xp():
    s = asset(faction(foundation()))
    w = next(iter(s["space"]["worlds"]))
    for index in range(4):
        goal = dict(kind="planetary-seizure", target=w) if index == 0 else None
        p = plan(
            s,
            "alpha",
            "seize",
            [dict(world=w, opposition=[], attacks=[])],
            goal,
        )
        s, _ = space.transition(
            s, "seize-" + str(index), round_request(s, {"alpha": p})
        )
    f = factions.faction(s, "alpha")
    assert w in f["governments"] and f["seizing"] is None and f["xp6"] == 6


def test_wealth_goal_cannot_repeat_before_stat_increase():
    s = faction(foundation())
    goal = dict(kind="wealth-of-worlds", target=None)
    s, _ = space.transition(
        s, "wealth", round_request(s, {"alpha": plan(s, "alpha", goal=goal)})
    )
    assert (
        factions.faction(s, "alpha")["xp6"] == 12
        and factions.faction(s, "alpha")["faccreds"] == 14
    )
    with pytest.raises(ValueError):
        space.transition(
            s,
            "repeat-goal",
            round_request(s, {"alpha": plan(s, "alpha", goal=goal)}),
        )


@pytest.mark.parametrize(
    "typ,die,gain",
    [
        ("harvesters", 2, 0),
        ("harvesters", 3, 1),
        ("postech-industry", 1, -1),
        ("postech-industry", 4, 1),
        ("postech-industry", 5, 2),
        ("venture-capital", 3, 1),
        ("venture-capital", 7, 2),
        ("venture-capital", 8, 3),
        ("pretech-manufactory", 1, 1),
        ("pretech-manufactory", 8, 4),
    ],
)
def test_income_ability_boundaries(typ, die, gain):
    s = asset(high_factions(), typ=typ)
    before = factions.faction(s, "alpha")["faccreds"]
    factions.action(
        s,
        "alpha",
        "use",
        [dict(asset="unit", ability="income", options=dict(die=die))],
    )
    assert factions.faction(s, "alpha")["faccreds"] == before + gain


def test_marketers_disable_until_paid_and_transit_web_free_action():
    s = asset(
        asset(high_factions(), "marketing", typ="marketers"), "victim", "beta"
    )
    factions.action(
        s,
        "alpha",
        "use",
        [
            dict(
                asset="marketing",
                ability="marketers",
                options=dict(
                    target="victim",
                    attack=dict(dice=[10], ones=[]),
                    defense=dict(dice=[2], ones=[]),
                    attack_tags=[],
                    defense_tags=[],
                    pay=False,
                ),
            )
        ],
    )
    assert factions.units(s)["victim"][
        "disabled_cost"
    ] == 1 and not factions.alive(s, factions.units(s)["victim"])
    s = asset(asset(s, "web", typ="transit-web"), "passenger", typ="informers")
    from scripts.swn import faction_hooks

    dest = list(s["space"]["worlds"])[1]
    faction_hooks.transit_web(
        s,
        "alpha",
        [
            dict(
                web="web",
                assets=["passenger"],
                destination=dest,
                permission=True,
            )
        ],
    )
    assert factions.units(s)["passenger"]["world"] == dest
    validate(s)


def test_fanatical_damage_and_psychic_academy_reroll():
    s = high_factions()
    factions.faction(s, "alpha")["tags"] = ["fanatical"]
    assert (
        factions.damage_dice(s, "alpha", dict(dice=[1, 4], ones=[1, 3]), "2d6")
        == 7
    )
    with pytest.raises(ValueError):
        factions.damage_dice(s, "alpha", [1], "1d6")
    factions.faction(s, "beta")["tags"] = ["psychic-academy"]
    score = factions.roll(
        s,
        "alpha",
        "force",
        next(iter(s["space"]["worlds"])),
        dict(
            dice=[10],
            ones=[],
            rerolls=[
                dict(source="psychic-academy", owner="beta", index=0, value=2)
            ],
        ),
        [],
    )
    assert score == 10
    with pytest.raises(ValueError):
        factions.roll(
            s,
            "alpha",
            "force",
            next(iter(s["space"]["worlds"])),
            dict(
                dice=[10],
                ones=[],
                rerolls=[
                    dict(
                        source="psychic-academy",
                        owner="beta",
                        index=0,
                        value=2,
                    )
                ],
            ),
            [],
        )


def scan(s, **changes):
    p = dict(
        observer="ship",
        target="enemy",
        operator="pc",
        defender="npc-1",
        passive=False,
        hiding=False,
        avoid_centers=False,
        dice=[6, 6],
        defense=[1, 1],
        reroll=[],
        defense_reroll=[],
        mode="acquire",
    )
    p.update(changes)
    return act(s, "scan", **p)


def test_sensor_lock_cooldown_break_and_pursuit():
    s = add_ship(stocked(add_ship(funded())), "enemy", "gm", npcs=3)
    failed = scan(s, dice=[1, 1], defense=[6, 6])
    with pytest.raises(ValueError, match="24 hours"):
        scan(failed)
    s = scan(s)
    assert "ship:enemy" in s["space"]["sensors"]["locks"]
    s = act(
        s,
        "pursuit",
        pursuer="ship",
        target="enemy",
        pilot="pc",
        defender="npc-1",
        dice=[6, 6],
        defense=[1, 1],
        reroll=[],
        defense_reroll=[],
    )
    s = act(
        s,
        "travel",
        ship="enemy",
        pilot="npc-1",
        region="rim",
        point="transition-zone",
        trim=False,
        dice=[],
        reroll=[],
    )
    assert s["space"]["sensors"]["locks"]["ship:enemy"]["pending"]
    with pytest.raises(ValueError):
        act(s, "advance", seconds=1, reason="Cannot skip lock check")
    s = scan(s, mode="break", dice=[1, 1], defense=[6, 6])
    assert not s["space"]["sensors"]["locks"]


def test_dampers_double_actual_travel_time():
    d = ships.spec()
    d["fittings"] = {"emissions-dampers": 1}
    s = stocked(add_ship(funded(), blueprint=d))
    s = act(s, "dampers", ship="ship", enabled=True)
    s = act(
        s,
        "travel",
        ship="ship",
        pilot="pc",
        region="rim",
        point="transition-zone",
        trim=False,
        dice=[],
        reroll=[],
    )
    assert s["clock"] == 96 * 3600


@pytest.mark.parametrize("kind", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
def test_ship_crisis_table_and_round_deadline(kind):
    from scripts.swn import ship_combat

    s = engagement()
    c = dict(
        die=kind,
        system="drive",
        cargo_die=5,
        breach=[1, 1],
        victim=dict(victim="pc", save=20, npc_heal=[]),
        mortal=None,
    )
    ship_combat.crisis(s, "ship", c)
    validate(s)
    if kind == 10:
        assert not s["space"]["combat"]["turns"]["ship"]["crises"]
        return
    ship_combat.expire(s)
    assert len(s["space"]["combat"]["turns"]["ship"]["crises"]) == 1
    s["space"]["combat"]["round"] = 2
    ship_combat.expire(s)
    if kind in (2, 3, 5, 7):
        assert not s["space"]["combat"]["turns"]["ship"]["crises"]
    validate(s)


def test_vip_mortality_is_ship_turn_bound_not_ground_timer():
    from scripts.swn import ship_combat

    s = engagement()
    c = dict(
        die=10,
        system=None,
        cargo_die=None,
        breach=[],
        victim=dict(victim="pc", save=1, npc_heal=[]),
        mortal=None,
    )
    ship_combat.crisis(s, "ship", c)
    play.tick(s, 900)
    assert play.actor(s, "pc")["condition"] == "dying"
    validate(s)
    s = act(s, "ship-turn", heads=assignments("npc-1"))
    assert (
        play.actor(s, "pc")["condition"] == "dead"
        and not s["space"]["critical"]
    )


def test_mortal_ship_burnout_and_countdown_are_sourced():
    from scripts.swn import ship_combat

    s = engagement()
    ship_combat.hull_damage(
        s,
        "enemy",
        20,
        dict(minutes=[2, 3], engineer="npc-1", dice=[6, 6], reroll=[]),
    )
    assert s["space"]["ships"]["enemy"]["status"] == "hulk"
    s = engagement()
    ship_combat.hull_damage(
        s,
        "enemy",
        20,
        dict(minutes=[2, 3], engineer="npc-1", dice=[1, 1], reroll=[]),
    )
    assert s["space"]["ships"]["enemy"]["mortal_at"] == 300
    play.tick(s, 300)
    assert s["space"]["ships"]["enemy"]["status"] == "destroyed"
    validate(s)


@pytest.mark.parametrize(
    "weapon,expected",
    [
        ("multifocal-laser", 1),
        ("reaper-battery", 0),
        ("fractal-impact-charge", 2),
        ("polyspectral-mes-beam", 2),
        ("sandthrower", 0),
        ("flak-emitter-battery", 4),
        ("torpedo-launcher", 3),
        ("charged-particle-caster", 3),
        ("plasma-beam", 3),
        ("mag-spike-array", 6),
        ("spinal-beam-cannon", 3),
        ("smart-cloud", 0),
        ("gravcannon", 4),
        ("spike-inversion-projector", 3),
        ("vortex-tunnel-inductor", 3),
        ("mass-cannon", 2),
        ("lightning-charge-mantle", 1),
        ("singularity-gun", 5),
    ],
)
def test_every_combat_weapon_executes_its_sourced_damage(weapon, expected):
    import re
    from scripts.swn import ship_combat

    d = ships.spec("large-station")
    d.update(weapons=[weapon], tech_access=5)
    r = ships.DATA["weapons"][weapon]
    if r["ammo"]:
        d["ammo"] = {"w:0": 1}
    s = add_ship(funded(), owner="gm", blueprint=d, pcs=[], npcs=100)
    s = add_ship(
        s,
        "enemy",
        "gm",
        blueprint=ships.spec("strike-fighter"),
        pcs=[],
        npcs=1,
    )
    s = act(
        s,
        "engage",
        ships=["ship", "enemy"],
        pilots={"ship": "npc-1", "enemy": "npc-1"},
        initiative={"ship": 8, "enemy": 1},
        heads={"ship": assignments("npc-1"), "enemy": assignments("npc-1")},
    )
    count = int(re.match(r"(\d+)d", r["damage"])[1])
    flak = "flak" in r["qualities"]
    if "cloud" in r["qualities"]:
        s["space"]["combat"]["turns"]["ship"]["attacked_by"]["enemy"] = 1
    q = shot(
        gunner="npc-1",
        damage=[1] * count,
        flak_hit=20 if flak else None,
        flak_damage=[2] * count if flak else [],
    )
    s = action(s, "gunnery", "fire-one", shots=[q], targeted=False)
    assert s["space"]["ships"]["enemy"]["hp"] == max(0, 8 - expected)
    if r["ammo"]:
        assert s["space"]["ships"]["ship"]["ammo"]["w:0"] == 0
    validate(s)


@pytest.mark.parametrize("defense", list(ships.DATA["defenses"]))
def test_defense_construction_scaling_and_class_gate(defense):
    d = ships.spec("large-station")
    d["defenses"] = [defense]
    r = ships.DATA["defenses"][defense]
    result = ships.design(d)
    assert result["price"] == 40000000 + 100 * r["price"]
    assert result["mass_left"] == 75 - 2 * r["mass_half"]
    if r["class_min"] > 0:
        d["hull"] = "strike-fighter"
        with pytest.raises(ValueError):
            ships.design(d)


@pytest.mark.parametrize(
    "dept,kind,field,value",
    [
        ("bridge", "evasive", "evasive", 1),
        ("comms", "ghost", "ghost", 1),
        ("engineering", "boost", "speed", 2),
        ("engineering", "damage-control", "damage_controls", 1),
    ],
)
def test_bound_department_check_effects(dept, kind, field, value):
    s = engagement()
    s["space"]["combat"]["heads"]["ship"] = assignments("npc-1")
    for other in ships.DEPARTMENTS:
        if other != dept:
            s = action(s, other, "neglect", acting_department=dept)
    s = action(s, dept, kind, dice=[6, 6], reroll=[], system=None)
    assert s["space"]["combat"]["turns"]["ship"][field] == value


def test_auto_targeter_has_fixed_plus_two_and_no_human_bonus():
    d = ships.spec()
    d.update(
        fittings={"auto-targeting-system": 1}, weapons=["multifocal-laser"]
    )
    s = stocked(add_ship(funded(), blueprint=d))
    s = add_ship(s, "enemy", "gm", npcs=3)
    s = act(
        s,
        "engage",
        ships=["ship", "enemy"],
        pilots={"ship": "pc", "enemy": "npc-1"},
        initiative={"ship": 8, "enemy": 1},
        heads={"ship": assignments(), "enemy": assignments("npc-1")},
    )
    for dept in ("bridge", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="gunnery")
    s = action(
        s, "gunnery", "fire-one", shots=[shot(gunner="auto-1")], targeted=False
    )
    assert s["space"]["ships"]["enemy"]["hp"] == 16
    with pytest.raises(ValueError):
        action(
            s,
            "gunnery",
            "fire-one",
            shots=[shot(gunner="auto-2")],
            targeted=False,
        )


def test_shipyard_maintenance_cost_time_and_hull_repairs():
    s = stocked(add_ship(funded()), days=60)
    s["space"]["ships"]["ship"]["hp"] = 17
    before = s["space"]["treasury"]
    s = act(s, "repair-hull", ship="ship", engineer="npc-1", hp=2)
    assert (
        s["clock"] == 2 * ships.DAY and s["space"]["ships"]["ship"]["hp"] == 19
    )
    assert s["space"]["treasury"] == before - 2000 - 400
    before = s["space"]["treasury"]
    s = act(s, "service", ship="ship")
    assert s["clock"] == 9 * ships.DAY
    assert s["space"]["treasury"] == before - 25000 - 1400


def test_monthly_overdue_breakdown_requires_explicit_die_and_repair():
    s = add_ship(funded(), pcs=[], npcs=0)
    s = act(
        s, "advance", seconds=24 * ships.MONTH, reason="Synthetic laid-up ship"
    )
    ship = s["space"]["ships"]["ship"]
    assert (
        ship["maintenance_missed"] == 4
        and ship["breakdown_due"] == 25 * ships.MONTH
    )
    with pytest.raises(ValueError, match="breakdown"):
        act(s, "advance", seconds=ships.MONTH, reason="Cannot skip risk")
    s = act(s, "breakdown-check", checks={"ship": 1})
    assert (
        s["clock"] == 25 * ships.MONTH
        and s["space"]["ships"]["ship"]["broken"]
    )
    before = s["space"]["treasury"]
    s = act(s, "service", ship="ship")
    assert not s["space"]["ships"]["ship"]["broken"]
    assert s["space"]["treasury"] == before - 100000


def test_crisis_aid_is_same_dc_and_total_bonus_capped_at_one():
    from scripts.swn import ship_combat

    s = engagement()
    s["space"]["combat"]["heads"]["ship"] = dict(
        bridge="pc",
        captain="pc",
        gunnery="pc",
        engineering="npc-1",
        comms="npc-2",
    )
    c = ship_combat.crisis(
        s,
        "ship",
        dict(
            die=4,
            system=None,
            cargo_die=None,
            breach=[],
            victim=None,
            mortal=None,
        ),
    )
    req = request(
        s,
        "ship-action",
        department="bridge",
        action="crisis",
        inputs=dict(
            skill="fix",
            attribute="int",
            dice=[5, 5],
            reroll=[],
            reason="Coordinate repairs",
            difficulty=10,
            crisis=c,
            aids=[
                dict(
                    department="engineering",
                    skill="fix",
                    attribute="int",
                    dice=[6, 6],
                    reroll=[],
                    reason="Replace conduits",
                ),
                dict(
                    department="comms",
                    skill="program",
                    attribute="int",
                    dice=[6, 6],
                    reroll=[],
                    reason="Reset control links",
                ),
            ],
        ),
    )
    a, r = space.transition(s, "aided", req)
    assert r["result"]["result"]["total"] == 10
    assert not a["space"]["combat"]["turns"]["ship"]["crises"]
    assert {"bridge", "engineering", "comms"} <= set(
        a["space"]["combat"]["turns"]["ship"]["closed"]
    )


def test_expert_skill_reroll_is_once_per_engagement():
    s = engagement()
    ship = s["space"]["ships"]["ship"]
    assert (
        ships.skill_roll(s, ship, "pc", "pilot", ["int"], [1, 1], [6, 6], 10)
        == 11
    )
    with pytest.raises(ValueError, match="engagement"):
        ships.skill_roll(s, ship, "pc", "pilot", ["int"], [1, 1], [6, 6], 10)


def test_starfarer_two_uses_real_pilot_and_half_effective_drive_time():
    from scripts.swn import characters

    s = funded()
    spec = characters.quick_spec(background_id="pilot")
    spec["foci"] = [
        dict(id="starfarer", skill="pilot", background_approved=True)
    ] * 2
    s["characters"]["pc"] = characters.create_character(spec)
    assert s["characters"]["pc"]["record"]["skills"]["pilot"] == 1
    d = ships.spec()
    d["fittings"] = {"drive-2": 1}
    s = stocked(add_ship(s, blueprint=d), days=20)
    dest = list(s["space"]["worlds"])[1]
    s = act(
        s,
        "travel",
        ship="ship",
        pilot="pc",
        region="rim",
        point="transition-zone",
        trim=False,
        dice=[],
        reroll=[],
    )
    start = s["clock"]
    req = request(
        s,
        "drill",
        ship="ship",
        pilot="pc",
        destination=dest,
        rutter=None,
        trim=False,
        rush=False,
        dice=[6, 6],
        reroll=[],
        mishap=None,
    )
    s, r = space.transition(s, "starfarer", req)
    assert (
        r["result"]["total"] == 14 and s["clock"] - start == ships.DAY + 1800
    )


def test_full_warrior_ship_luck_converts_miss_only_once():
    from scripts.swn import characters

    s = funded()
    s["characters"]["pc"] = characters.create_character(
        characters.quick_spec(class_id="warrior")
    )
    d = ships.spec()
    d["weapons"] = ["multifocal-laser"]
    s = stocked(add_ship(s, blueprint=d))
    s = add_ship(s, "enemy", "gm", npcs=3)
    s = act(
        s,
        "engage",
        ships=["ship", "enemy"],
        pilots={"ship": "pc", "enemy": "npc-1"},
        initiative={"ship": 8, "enemy": 1},
        heads={"ship": assignments(), "enemy": assignments("npc-1")},
    )
    for dept in ("bridge", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="gunnery")
    with pytest.raises(ValueError, match="missed attack"):
        action(
            s,
            "gunnery",
            "fire-one",
            shots=[shot(hit=20, warrior=True)],
            targeted=False,
        )
    s = action(
        s,
        "gunnery",
        "fire-one",
        shots=[shot(hit=1, warrior=True)],
        targeted=False,
    )
    assert s["space"]["ships"]["enemy"]["hp"] == 16
    with pytest.raises(ValueError, match="unavailable"):
        action(
            s,
            "gunnery",
            "fire-one",
            shots=[shot(hit=1, warrior=True)],
            targeted=False,
        )


@pytest.mark.parametrize(
    "fault_point",
    ["after-file:game-state.json", "before-manifest", "after-manifest"],
)
def test_space_transaction_faults_keep_a_loadable_campaign(
    tmp_path, fault_point
):
    s = stocked(add_ship(funded()))
    root = tmp_path / "faulted"
    storage.initialize(root, "Synthetic fault", s, "2026-12-08")
    req = request(s, "advance", seconds=86400, reason="Synthetic")

    def fault(point):
        if point == fault_point:
            raise RuntimeError("Injected crash")

    with pytest.raises(RuntimeError):
        space.execute(root, "once", req, fault)
    storage.recover(root)
    loaded = storage.load(root)
    assert loaded["revision"] in (s["revision"], s["revision"] + 1)
    space.execute(root, "once", req)
    assert (
        storage.load(root)["space"]["treasury"] == s["space"]["treasury"] - 200
    )


def test_fire_all_keeps_paid_volley_when_first_shot_destroys_target():
    s = funded()
    d = ships.spec()
    d["weapons"] = ["multifocal-laser"] * 2
    s = stocked(add_ship(s, blueprint=d))
    s = add_ship(
        s, "enemy", "gm", blueprint=ships.spec("strike-fighter"), npcs=1
    )
    s["space"]["ships"]["enemy"]["hp"] = 3
    s = act(
        s,
        "engage",
        ships=["ship", "enemy"],
        pilots={"ship": "pc", "enemy": "npc-1"},
        initiative={"ship": 8, "enemy": 1},
        heads={"ship": assignments(), "enemy": assignments("npc-1")},
    )
    for dept in ("bridge", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="gunnery")
    req = request(
        s,
        "ship-action",
        department="gunnery",
        action="fire-all",
        inputs=dict(
            shots=[shot(), shot(weapon="w:1", gunner="npc-1")], targeted=False
        ),
    )
    s, r = space.transition(s, "volley", req)
    assert s["space"]["ships"]["enemy"]["status"] == "destroyed"
    assert s["space"]["combat"]["turns"]["ship"]["cp"] == 1
    assert r["result"]["result"]["shots"][1]["overkill"]
    validate(s)


def test_boost_engines_each_paid_success_increases_speed_by_two():
    s = engagement()
    s["space"]["combat"]["heads"]["ship"] = assignments("npc-1")
    for dept in ("bridge", "gunnery", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="engineering")
    s = action(s, "engineering", "boost", dice=[6, 6], reroll=[], system=None)
    s = action(s, "engineering", "boost", dice=[6, 6], reroll=[], system=None)
    assert s["space"]["combat"]["turns"]["ship"]["speed"] == 4
    assert s["space"]["combat"]["turns"]["ship"]["cp"] == 0


def test_expert_opposed_reroll_binds_failure_after_speed_modifiers():
    s = engagement()
    for dept in ("gunnery", "engineering", "comms", "captain"):
        s = action(s, dept, "neglect", acting_department="bridge")
    req = request(
        s,
        "ship-action",
        department="bridge",
        action="escape",
        inputs=dict(
            target="enemy",
            defender="npc-1",
            dice=[1, 1],
            defense=[3, 3],
            reroll=[6, 6],
            defense_reroll=[],
        ),
    )
    a, r = space.transition(s, "expert-escape", req)
    assert r["result"]["result"] == dict(total=14, opposed=10, success=True)
    assert a["space"]["combat"]["expert_used"] == ["pc"]
    assert a["space"]["combat"]["turns"]["ship"]["escape"]["enemy"] == 1


def test_expert_sensor_reroll_includes_size_modifiers():
    s = add_ship(stocked(add_ship(funded())), "enemy", "gm", npcs=3)
    s = scan(s, dice=[1, 1], defense=[3, 3], reroll=[6, 6])
    assert "ship:enemy" in s["space"]["sensors"]["locks"]


def test_negative_speed_penalizes_all_pilot_checks_once():
    d = ships.spec("battleship")
    d["defenses"] = ["augmented-plating"]
    s = add_ship(funded(), owner="gm", pcs=[], npcs=200, blueprint=d)
    assert (
        ships.skill_roll(
            s,
            s["space"]["ships"]["ship"],
            "npc-1",
            "pilot",
            ["int"],
            [6, 6],
            [],
        )
        == 12
    )


@pytest.mark.parametrize(
    "choice,pending", [("recheck", True), ("double-time", False)]
)
def test_ambiguous_mishap_sixteen_requires_and_records_gm_choice(
    choice, pending
):
    s = stocked(add_ship(funded()), days=30)
    destination = list(s["space"]["worlds"])[1]
    s = act(
        s,
        "travel",
        ship="ship",
        pilot="npc-1",
        region="rim",
        point="transition-zone",
        trim=False,
        dice=[],
        reroll=[],
    )
    mishap = dict(
        dice=[5, 5, 5], choice=choice, systems=[], scatter=[], emergence=None
    )
    req = request(
        s,
        "drill",
        ship="ship",
        pilot="npc-1",
        destination=destination,
        rutter=None,
        trim=False,
        rush=False,
        dice=[1, 1],
        reroll=[],
        mishap=mishap,
    )
    a, r = space.transition(s, "mishap16", req)
    assert (a["space"]["ships"]["ship"]["voyage"] is not None) == pending
    assert r["result"]["seconds"] == (0 if pending else 12 * ships.DAY)
    req["payload"]["mishap"]["choice"] = None
    with pytest.raises(ValueError, match="overlaps"):
        space.transition(s, "no-choice", req)


def test_two_unpaid_upkeeps_lose_asset_without_voluntary_skip():
    s = high_factions()
    for index in range(5):
        s = asset(s, "fleet-" + str(index), typ="capital-fleet")
    factions.faction(s, "alpha")["faccreds"] = 0
    for index in range(2):
        s, _ = space.transition(
            s,
            "upkeep-" + str(index),
            round_request(
                s, {"alpha": plan(s, "alpha"), "beta": plan(s, "beta")}
            ),
        )
        if index == 0:
            assert factions.units(s)["fleet-4"]["missed"] == 1
    assert "fleet-4" not in factions.units(s)
    assert factions.faction(s, "alpha")["faccreds"] == 0


def story_action(s, kind, **data):
    return story.transition(
        s,
        "story-space-" + str(s["revision"]),
        dict(
            operation="story",
            actor="gm",
            expected_revision=s["revision"],
            at=s["clock"],
            payload=dict(type=kind, **data),
        ),
    )[0]


def test_party_ship_motion_preserves_npc_locality_and_real_landing():
    s = funded()
    origin = list(s["space"]["worlds"])[0]
    destination = list(s["space"]["worlds"])[1]
    s = story_action(
        s,
        "npc",
        id="port-contact",
        name="Synthetic local",
        alias="Port contact",
        location="harbor",
        introduced=True,
    )
    s = stocked(add_ship(s), days=30)
    ship_place = space.ship_place(s, "ship")
    assert (
        s["story"]["player"]["location"] == ship_place
        and s["space"]["aboard"] == "ship"
    )
    with pytest.raises(ValueError):
        story_action(s, "meet", npc="port-contact")
    s = act(
        s,
        "rutter",
        origin=origin,
        destination=destination,
        charted_at=s["clock"],
        known=True,
    )
    s = act(
        s,
        "travel",
        ship="ship",
        pilot="npc-1",
        region="rim",
        point="transition-zone",
        trim=False,
        dice=[],
        reroll=[],
    )
    s = act(
        s,
        "drill",
        ship="ship",
        pilot="npc-1",
        destination=destination,
        rutter=origin + ":" + destination,
        trim=False,
        rush=False,
        dice=[],
        reroll=[],
        mishap=None,
    )
    assert (
        s["space"]["locations"][ship_place] == destination
        and s["space"]["locations"]["harbor"] == origin
    )
    with pytest.raises(ValueError):
        act(s, "disembark", ship="ship", place="harbor", available=True)
    s = story_action(
        s,
        "place",
        id="arrival",
        name="Arrival port",
        description="A synthetic destination",
        visible=True,
    )
    assert s["space"]["locations"]["arrival"] == destination
    s = act(
        s,
        "travel",
        ship="ship",
        pilot="npc-1",
        region="world",
        point="orbit",
        trim=False,
        dice=[],
        reroll=[],
    )
    s = act(s, "disembark", ship="ship", place="arrival", available=True)
    assert (
        s["story"]["player"]["location"] == "arrival"
        and s["space"]["aboard"] is None
        and not s["space"]["ships"]["ship"]["crew"]["pcs"]
    )
    with pytest.raises(ValueError):
        story_action(s, "meet", npc="port-contact")
    s = act(s, "board", ship="ship", available=True)
    assert s["story"]["player"]["location"] == ship_place


def test_story_routes_cannot_walk_between_systems_or_off_ship():
    s = funded()
    destination = list(s["space"]["worlds"])[1]
    s = story_action(
        s,
        "place",
        id="other",
        name="Other place",
        description="Synthetic",
        visible=True,
    )
    s = story_action(
        s,
        "route",
        id="wrong",
        origin="harbor",
        destination="other",
        seconds=1,
        visible=True,
    )
    s = act(
        s,
        "place-system",
        place="other",
        world=destination,
        reason="Explicit system association",
    )
    with pytest.raises(ValueError, match="star systems"):
        story_action(s, "travel", route="wrong", reason="Cannot walk")
    s = stocked(add_ship(s))
    ship_place = space.ship_place(s, "ship")
    s = story_action(
        s,
        "route",
        id="off-ship",
        origin=ship_place,
        destination="harbor",
        seconds=1,
        visible=True,
    )
    with pytest.raises(ValueError, match="disembark"):
        story_action(
            s, "travel", route="off-ship", reason="Cannot bypass boarding"
        )


def test_new_construction_requires_yard_and_actual_build_time():
    s = funded()
    w = next(iter(s["space"]["worlds"]))
    p = dict(
        id="ship",
        name="Synthetic new hull",
        blueprint=ships.spec(),
        owner="player",
        world=w,
        pcs=["pc"],
        npcs=2,
        skill=1,
        attack=2,
        cp=5,
        purchase=True,
        construction=True,
    )
    s["space"]["worlds"][w]["shipyard"] = False
    with pytest.raises(ValueError, match="shipyard"):
        act(s, "ship", **p)
    assert not s["space"]["ships"] and s["clock"] == 0
    s["space"]["worlds"][w]["shipyard"] = True
    s = act(s, "ship", **p)
    assert s["clock"] == 20 * ships.DAY and s["space"]["treasury"] == 99500000
