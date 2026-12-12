"""Synthetic source-backed Phase 2 cases; RFE printed pages 4–25, 56–70."""

from copy import deepcopy

import pytest

from scripts.swn import character_commands as commands
from scripts.swn import characters as c
from scripts.swn import storage
from scripts.swn.state import validate

PATHS = [
    ("expert", []),
    ("warrior", []),
    ("psychic", []),
    ("adventurer", ["expert", "warrior"]),
    ("adventurer", ["expert", "psychic"]),
    ("adventurer", ["warrior", "psychic"]),
]


def focus(key, skill=None):
    return dict(id=key, skill=skill, background_approved=True)


def entry(item, quantity=1, location="stowed", bundled=False):
    return dict(
        item=item, quantity=quantity, location=location, bundled=bundled
    )


def update(character, **action):
    return c.update_character(character, action)


@pytest.mark.parametrize("class_id,partials", PATHS)
@pytest.mark.parametrize("background", list(c.DATA["backgrounds"]))
def test_a06_all_class_background_paths(class_id, partials, background):
    spec = c.quick_spec(
        class_id=class_id, partials=partials, background_id=background
    )
    before = deepcopy(spec)
    character = c.create_character(spec)
    assert character == c.create_character(spec)
    c.validate_character(character)
    assert spec == before
    assert character["record"]["level"] == 1
    assert max(character["record"]["skills"].values()) <= 1
    assert character["record"]["derived"]["attack_bonus"] == int(
        "warrior" == class_id or "warrior" in partials
    )


@pytest.mark.parametrize(
    "score,expected",
    [(3, -2), (4, -1), (7, -1), (8, 0), (13, 0), (14, 1), (17, 1), (18, 2)],
)
def test_attribute_modifier_source_boundaries(score, expected):
    assert c.modifier(score) == expected


@pytest.mark.parametrize(
    "focus_id,skill",
    [
        (key, skill)
        for key, row in c.DATA["foci"].items()
        for skill in (
            [None]
            if row["bonus"] is None
            else [
                s for s in c.SKILLS + c.PSYCHIC if c.matches(row["bonus"], s)
            ]
        )
    ],
)
def test_supported_focus_selection(focus_id, skill):
    spec = c.quick_spec(class_id="psychic")
    if focus_id == "psychic-training" and skill in spec["psychic_skills"]:
        spec["techniques"] = [
            next(
                k
                for k, v in c.DATA["techniques"].items()
                if v["discipline"] == skill and v["level"] == 1
            )
        ]
    spec["foci"] = [focus(focus_id, skill)]
    character = c.create_character(spec)
    assert any(
        v["id"] == focus_id for v in character["record"]["foci"].values()
    )
    c.validate_character(character)


@pytest.mark.parametrize("package", list(c.DATA["packages"]))
def test_all_starting_packages(package):
    spec = c.quick_spec(class_id="warrior")
    spec["equipment"]["package"] = package
    character = c.create_character(spec)
    assert character["credits"] == c.DATA["packages"][package]["credits"]
    assert (
        character["record"]["inventory"]
        == c.DATA["packages"][package]["items"]
    )
    assert character["record"]["derived"]["load"]["movement"] in (5, 7, 10)


def test_rolled_attributes_growth_and_explicit_skill_choices():
    spec = c.quick_spec(class_id="psychic")
    spec["attributes"] = dict(
        method="rolled",
        dice=[
            [1, 1, 1],
            [2, 2, 2],
            [3, 3, 3],
            [4, 4, 4],
            [5, 5, 5],
            [6, 6, 6],
        ],
        replace="str",
    )
    spec["background"] = dict(
        id="scholar",
        method="roll",
        free="know",
        choices=[],
        rolls=[
            dict(table="growth", die=2, choice={"int": 2}),
            dict(table="learning", die=4, choice="know"),
            dict(table="learning", die=8, choice="talk"),
        ],
    )
    char = c.create_character(spec)
    assert char["record"]["attributes"] == dict(
        str=14, dex=6, con=9, int=14, wis=15, cha=18
    )
    assert char["record"]["skills"]["know"] == 1
    spec["background"] = dict(
        id="pilot",
        method="choose",
        free="pilot",
        choices=["pilot", "pilot"],
        rolls=[],
    )
    spec["replacements"] = ["exert"]
    assert c.create_character(spec)["record"]["skills"]["exert"] == 0


def test_known_derived_values_and_untrained_weapon():
    spec = c.quick_spec(class_id="warrior")
    spec["equipment"]["package"] = "gunslinger"
    character = c.create_character(spec)
    record = character["record"]
    assert record["max_hp"] == 9  # d6=4 + Con1 + Warrior2 + DieHard2
    assert record["derived"]["saves"] == dict(
        physical=14, evasion=15, mental=15
    )
    assert record["derived"]["weapons"][0] == dict(
        item="laser-pistol", hit=0, damage_dice="1d6", damage_bonus=0
    )
    assert record["derived"]["armor_class"] == 13


@pytest.mark.parametrize("discipline", c.PSYCHIC)
def test_psychic_rank_one_requires_free_technique(discipline):
    spec = c.quick_spec(class_id="psychic")
    spec["psychic_skills"] = [discipline, discipline]
    spec["techniques"] = [
        next(
            k
            for k, v in c.DATA["techniques"].items()
            if v["discipline"] == discipline and v["level"] == 1
        )
    ]
    char = c.create_character(spec)
    assert char["record"]["skills"][discipline] == 1
    assert char["record"]["derived"]["effort"] == (
        4 if discipline == "metapsionics" else 3
    )
    spec["techniques"] = []
    with pytest.raises(ValueError):
        c.create_character(spec)


def test_illegal_character_choices_are_rejected():
    base = c.quick_spec()
    variants = []
    for key, value in [
        ("partials", ["warrior"]),
        ("hp_die", True),
        ("hobby", "biopsionics"),
        ("replacements", ["work"]),
        ("psychic_skills", ["telepathy"]),
    ]:
        bad = deepcopy(base)
        bad[key] = value
        variants.append(bad)
    bad = deepcopy(base)
    bad["attributes"]["values"]["str"] = 18
    variants.append(bad)
    bad = deepcopy(base)
    bad["foci"][1] = focus("armsman", "stab")
    variants.append(bad)
    bad = deepcopy(base)
    bad["foci"][0] = focus("psychic-training", "telepathy")
    variants.append(bad)
    bad = deepcopy(base)
    bad["background"].update(method="choose", choices=["biopsionics", "know"])
    variants.append(bad)
    bad = deepcopy(base)
    bad["equipment"].update(credit_dice=[6, 6])
    variants.append(bad)
    for bad in variants:
        with pytest.raises(ValueError):
            c.create_character(bad)


def leveled(class_id="expert", partials=None, upto=2):
    char = c.create_character(
        c.quick_spec(class_id=class_id, partials=partials)
    )
    char = update(char, type="xp", amount=100)
    for level in range(2, upto + 1):
        picked = {
            2: focus("connected", "connect"),
            5: focus("connected", "connect"),
            7: focus("wanderer", "survive"),
            10: focus("wanderer", "survive"),
        }.get(level)
        char = update(
            char,
            type="advance",
            hp_dice=[1] * level,
            focus=picked,
            techniques=[],
        )
    return char


@pytest.mark.parametrize("class_id,partials", PATHS)
def test_a08_level_progression_and_restricted_point_pools(class_id, partials):
    char = leveled(class_id, partials, upto=10)
    c.validate_character(char)
    assert char["record"]["level"] == 10
    assert char["record"]["derived"]["saves"]["physical"] == 5
    assert char["record"]["points"]["expert"] == (
        9 if class_id == "expert" or "expert" in partials else 0
    )
    assert char["record"]["points"]["psychic"] == (
        9 if class_id == "psychic" or "psychic" in partials else 0
    )
    assert char["record"]["derived"]["attack_bonus"] == (
        10 if class_id == "warrior" else 7 if "warrior" in partials else 5
    )


def test_xp_boundaries_hp_floor_and_focus_credit_exception():
    spec = c.quick_spec()
    spec["foci"][0] = focus("connected", "connect")
    char = c.create_character(spec)
    with pytest.raises(ValueError):
        update(
            char,
            type="advance",
            hp_dice=[1, 1],
            focus=focus("connected", "connect"),
            techniques=[],
        )
    char = update(char, type="xp", amount=3)
    char = update(
        char,
        type="advance",
        hp_dice=[1, 1],
        focus=focus("specialist", "connect"),
        techniques=[],
    )
    assert char["record"]["max_hp"] == 6
    assert (
        char["record"]["skills"]["connect"] == 2
    )  # p57 focus grant bypasses normal level-3 minimum
    with pytest.raises(ValueError):
        update(
            char,
            type="skill",
            skill="connect",
            technique=None,
            training="End-of-level study",
        )


def test_skill_and_attribute_costs_reconcile():
    char = leveled(upto=3)
    char = update(
        char,
        type="skill",
        skill="pilot",
        technique=None,
        training="Mentor week",
    )
    assert char["record"]["skills"]["pilot"] == 0
    assert char["record"]["points"] == dict(general=6, expert=1, psychic=0)
    char = update(
        char, type="attribute", attribute="con", training="Physical training"
    )
    assert char["record"]["attributes"]["con"] == 15
    assert char["record"]["points"]["general"] == 5


def test_purchase_move_and_bundling_do_not_mutate_original():
    char = c.create_character(c.quick_spec())
    before = deepcopy(char)
    bought = update(char, type="buy", entry=entry("cell-a", 6, bundled=True))
    assert char == before
    assert bought["credits"] == 640
    assert bought["record"]["derived"]["load"]["stowed"] == 1
    moved = update(
        bought, type="move", index=2, location="readied", bundled=False
    )
    assert moved["record"]["derived"]["load"]["readied"] == 7
    assert moved["record"]["derived"]["load"]["category"] == "light"
    with pytest.raises(ValueError):
        update(char, type="buy", entry=entry("cell-b", 100))
    with pytest.raises(ValueError):
        update(char, type="buy", entry=entry("small-primitive", 100))
    assert char == before


@pytest.fixture
def campaign(tmp_path):
    root = tmp_path / "synthetic-phase2"
    commands.start(
        root,
        dict(
            campaign_id="synthetic",
            name="Synthetic",
            date="2026-12-07",
            character="pc",
            spec=c.quick_spec(),
        ),
    )
    return root


def test_schema2_transactions_retry_checkpoint_and_nested_tamper(campaign):
    state = storage.load(campaign)
    validate(state)
    storage.checkpoint(campaign, "before")
    request = dict(
        expected_revision=0,
        at=1,
        character="pc",
        operation="update",
        payload=dict(type="buy", entry=entry("laser-pistol")),
    )
    result = commands.execute(campaign, "buy", request)
    assert commands.execute(campaign, "buy", request) == result
    assert storage.load(campaign)["characters"]["pc"]["credits"] == 500
    assert (campaign / "characters/pc.md").exists()
    before = storage.inventory(campaign)
    invalid = deepcopy(request)
    invalid.update(expected_revision=1)
    invalid["payload"]["entry"]["quantity"] = 100
    with pytest.raises(ValueError):
        commands.execute(campaign, "overspend", invalid)
    assert storage.inventory(campaign) == before
    corrupt = storage.load(campaign)
    corrupt["characters"]["pc"]["record"]["skills"]["telepathy"] = 4
    with pytest.raises(ValueError):
        storage.save(campaign, corrupt, 1)
    assert storage.inventory(campaign) == before
    storage.restore(campaign, "before", 1)
    assert storage.load(campaign)["characters"]["pc"]["credits"] == 700
    assert not (campaign / "characters/pc.md").exists()


def test_invalid_character_start_creates_no_campaign(tmp_path):
    spec = c.quick_spec()
    spec["hp_die"] = 9
    root = tmp_path / "absent"
    with pytest.raises(ValueError):
        commands.start(
            root,
            dict(
                campaign_id="bad",
                name="Synthetic",
                date="2026-12-07",
                character="pc",
                spec=spec,
            ),
        )
    assert not root.exists()


@pytest.mark.parametrize("background", list(c.DATA["backgrounds"]))
@pytest.mark.parametrize(
    "table,roll",
    [("growth", n) for n in range(1, 7)]
    + [("learning", n) for n in range(1, 9)],
)
def test_background_table_outcomes(background, table, roll):
    spec = c.quick_spec(class_id="psychic", background_id=background)
    token = c.DATA["backgrounds"][background][table][roll - 1]
    if token == "stat":
        choice = {"str": 1}
    elif token == "physical":
        choice = {"str": 1, "dex": 1}
    elif token == "mental":
        choice = {"int": 1, "wis": 1}
    else:
        choice = next(skill for skill in c.SKILLS if c.matches(token, skill))
    spec["background"].update(
        method="roll",
        choices=[],
        rolls=[dict(table=table, die=roll, choice=choice)],
    )
    c.validate_character(c.create_character(spec))


@pytest.mark.parametrize("bad", [True, 1.0, "1", None])
def test_replay_rejects_numeric_type_substitution(bad):
    char = c.create_character(c.quick_spec())
    char["record"]["skills"]["know"] = bad
    with pytest.raises(ValueError):
        c.validate_character(char)


def test_outputs_do_not_alias_input_or_rule_catalog():
    spec = c.quick_spec(class_id="adventurer", partials=["expert", "warrior"])
    before = deepcopy(spec)
    char = c.create_character(spec)
    char["record"]["parts"][0] = "psychic"
    assert spec == before
    catalog = c.options()
    catalog["equipment"]["laser-pistol"]["price"] = 0
    assert c.DATA["equipment"]["laser-pistol"]["price"] == 200


def test_partial_psychic_cannot_learn_second_discipline():
    char = leveled("adventurer", ["expert", "psychic"])
    before = deepcopy(char)
    with pytest.raises(ValueError):
        update(
            char,
            type="skill",
            skill="telepathy",
            technique=None,
            training="Level-up",
        )
    assert char == before


def test_expert_bonus_cannot_pay_for_combat_or_attributes():
    char = leveled()
    char = update(char, type="attribute", attribute="str", training="Level-up")
    char = update(char, type="attribute", attribute="str", training="Level-up")
    assert char["record"]["points"] == dict(general=0, expert=1, psychic=0)
    with pytest.raises(ValueError):
        update(
            char,
            type="skill",
            skill="shoot",
            technique=None,
            training="Level-up",
        )
    assert (
        update(
            char,
            type="skill",
            skill="pilot",
            technique=None,
            training="Level-up",
        )["record"]["skills"]["pilot"]
        == 0
    )


def test_psychic_training_rank_credit_can_buy_technique():
    spec = c.quick_spec(class_id="psychic")
    spec["foci"] = [focus("psychic-training", "biopsionics")]
    spec["techniques"] = ["mastered-succor"]
    char = c.create_character(spec)
    char = update(char, type="xp", amount=3)
    char = update(
        char,
        type="advance",
        hp_dice=[2, 2],
        focus=focus("psychic-training", "biopsionics"),
        techniques=[],
    )
    assert char["record"]["skill_credit"]["biopsionics"] == 1
    before = deepcopy(char["record"]["points"])
    char = update(
        char, type="technique", technique="remote-repair", training="Level-up"
    )
    assert char["record"]["points"] == before
    assert char["record"]["skill_credit"]["biopsionics"] == 0


@pytest.mark.parametrize(
    "point",
    [
        "before-commit",
        "after-file:game-state.json",
        "before-manifest",
        "after-manifest",
    ],
)
def test_phase2_interrupted_mutation_restores_previous_bytes(campaign, point):
    before = storage.inventory(campaign)
    req = dict(
        expected_revision=0,
        at=1,
        character="pc",
        operation="update",
        payload=dict(type="xp", amount=3),
    )

    def fail(actual):
        if actual == point:
            raise OSError("Injected Phase 2 interruption")

    with pytest.raises(OSError):
        commands.execute(campaign, "xp", req, fail)
    assert storage.inventory(campaign) == before
    assert storage.load(campaign)["revision"] == 0


def test_catalog_has_item_scoped_provenance():
    for group in (
        "backgrounds",
        "foci",
        "equipment",
        "packages",
        "techniques",
    ):
        for key, row in c.DATA[group].items():
            assert key
            source = row["source"]
            assert source["pdf_page"] == source["printed_page"] + 4
            assert source["author"] == "Kevin Crawford"
            assert source["treatment"] and source["rights"] and source["ship"]


def test_maxed_focus_skill_can_redirect_three_points():
    char = leveled(upto=9)
    for _ in range(5):
        char = update(
            char,
            type="skill",
            skill="heal",
            technique=None,
            training="Level-up study",
        )
    assert char["record"]["skills"]["heal"] == 4
    picked = dict(focus("healer", "heal"), redirect="pilot")
    char = update(
        char, type="advance", hp_dice=[1] * 10, focus=picked, techniques=[]
    )
    assert char["record"]["skills"]["pilot"] == 1
    c.validate_character(char)


def test_corrupt_command_receipt_payload_is_rejected(campaign):
    req = dict(
        expected_revision=0,
        at=1,
        character="pc",
        operation="update",
        payload=dict(type="buy", entry=entry("laser-pistol")),
    )
    commands.execute(campaign, "buy", req)
    state = storage.load(campaign)
    state["commands"]["buy"]["request"]["payload"]["entry"]["quantity"] = True
    with pytest.raises(ValueError):
        validate(state)


def test_malformed_focus_object_rejected_without_state_change(campaign):
    before = storage.inventory(campaign)
    req = dict(
        expected_revision=0,
        at=1,
        character="pc",
        operation="update",
        payload=dict(type="advance", hp_dice=[1, 1], focus=[], techniques=[]),
    )
    with pytest.raises(ValueError, match="Focus grant object"):
        commands.execute(campaign, "invalid", req)
    assert storage.inventory(campaign) == before


@pytest.mark.parametrize(
    "focus_id",
    [key for key, row in c.DATA["foci"].items() if row["kind"] != "psychic"],
)
def test_legal_starting_second_focus_levels(focus_id):
    row = c.DATA["foci"][focus_id]
    spec = c.quick_spec(
        class_id="expert" if row["kind"] == "noncombat" else "warrior"
    )
    skill = (
        None
        if row["bonus"] is None
        else next(s for s in c.SKILLS if c.matches(row["bonus"], s))
    )
    spec["foci"] = [focus(focus_id, skill), focus(focus_id, skill)]
    char = c.create_character(spec)
    assert next(iter(char["record"]["foci"].values()))["level"] == 2
    c.validate_character(char)


@pytest.mark.parametrize("rank,minimum", [(2, 3), (3, 6), (4, 9)])
def test_normal_skill_rank_level_gates_and_exact_cost(rank, minimum):
    for level, allowed in [(minimum - 1, False), (minimum, True)]:
        char = leveled(upto=level)
        for _ in range(rank):
            char = update(
                char,
                type="skill",
                skill="heal",
                technique=None,
                training="Level-up",
            )
        points = sum(char["record"]["points"].values())
        if allowed:
            trained = update(
                char,
                type="skill",
                skill="heal",
                technique=None,
                training="Level-up",
            )
            assert trained["record"]["skills"]["heal"] == rank
            assert (
                points - sum(trained["record"]["points"].values()) == rank + 1
            )
        else:
            with pytest.raises(ValueError, match="Skill rank/level"):
                update(
                    char,
                    type="skill",
                    skill="heal",
                    technique=None,
                    training="Level-up",
                )


def test_every_xp_threshold_one_below_and_at_requirement():
    char = c.create_character(c.quick_spec())
    for level, threshold in enumerate(c.DATA["xp"][1:], start=2):
        char = update(
            char, type="xp", amount=threshold - 1 - char["record"]["xp"]
        )
        picked = {
            2: focus("connected", "connect"),
            5: focus("connected", "connect"),
            7: focus("wanderer", "survive"),
            10: focus("wanderer", "survive"),
        }.get(level)
        advance = dict(
            type="advance", hp_dice=[1] * level, focus=picked, techniques=[]
        )
        with pytest.raises(ValueError, match="Insufficient XP"):
            update(char, **advance)
        char = update(char, type="xp", amount=1)
        char = update(char, **advance)
        assert char["record"]["level"] == level


@pytest.mark.parametrize("chosen", list(c.DATA["techniques"]))
def test_supported_technique_acquisition_prerequisites_and_cost(chosen):
    row = c.DATA["techniques"][chosen]
    discipline = row["discipline"]
    spec = c.quick_spec(class_id="psychic", background_id="technician")
    spec["psychic_skills"] = [discipline, discipline]
    spec["techniques"] = [
        next(
            k
            for k, v in c.DATA["techniques"].items()
            if v["discipline"] == discipline
            and v["level"] == 1
            and k != chosen
        )
    ]
    char = c.create_character(spec)
    char = update(char, type="xp", amount=100)
    for level in range(2, 10):
        picked = {
            2: focus("connected", "connect"),
            5: focus("connected", "connect"),
            7: focus("wanderer", "survive"),
        }.get(level)
        char = update(
            char,
            type="advance",
            hp_dice=[1] * level,
            focus=picked,
            techniques=[],
        )
        if level in (3, 6, 9):
            rank = char["record"]["skills"][discipline] + 1
            free = next(
                k
                for k, v in c.DATA["techniques"].items()
                if v["discipline"] == discipline
                and v["level"] <= rank
                and k != chosen
                and k not in char["record"]["techniques"]
            )
            char = update(
                char,
                type="skill",
                skill=discipline,
                technique=free,
                training="Level-up",
            )
    before = sum(char["record"]["points"].values())
    char = update(
        char, type="technique", technique=chosen, training="Academy training"
    )
    assert before - sum(char["record"]["points"].values()) == row["level"]
    assert chosen in char["record"]["techniques"]
    c.validate_character(char)


def test_unarmed_sheet_includes_effective_punch_skill():
    # p68 adds Punch to unarmed damage; absent skill has effective rank -1.
    spec = c.quick_spec(class_id="psychic")
    char = c.create_character(spec)
    assert char["record"]["derived"]["unarmed"] == dict(
        hit=-2, damage_dice="1d2", damage_bonus=-1
    )
    spec["foci"] = [focus("unarmed-combatant", "punch")]
    char = c.create_character(spec)
    assert char["record"]["derived"]["unarmed"] == dict(
        hit=0, damage_dice="1d6", damage_bonus=0
    )
