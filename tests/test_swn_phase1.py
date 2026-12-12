"""Synthetic Phase 1 acceptance and interruption cases; no real campaigns."""

import copy
import json
import zipfile

import pytest

from scripts import campaign_save
from scripts.swn import storage
from scripts.swn.checks import skill_check
from scripts.swn.state import command, new_state, validate


def fixture():
    state = new_state("synthetic-campaign")
    state["characters"] = {
        "pc": {"name": "Test Pilot", "hp": 6, "credits": 100}
    }
    state["world"] = {"fact": {"text": "Beacon exists", "visibility": "gm"}}
    state["npcs"] = {
        "npc": {
            "name": "Test Contact",
            "knowledge": {
                "fact": {
                    "belief": "Beacon is silent",
                    "source": "observation",
                    "acquired_at": 0,
                    "certainty": "uncertain",
                }
            },
        }
    }
    state["relationships"] = {
        "r": {"subject": "pc", "object": "npc", "attitude": "neutral"}
    }
    validate(state)
    return state


@pytest.fixture
def campaign(tmp_path):
    root = tmp_path / "synthetic"
    storage.initialize(root, "Synthetic", fixture(), "2026-12-07")
    return root


def request():
    return {"expected_revision": 0, "at": 5, "character": "pc", "spend": 10}


MALFORMED = [
    ("schema_version", 2),
    ("schema_version", True),
    ("ruleset_id", "dnd5e"),
    ("ruleset_version", "deluxe"),
    ("characters.pc.hp", True),
    ("characters.pc.credits", -1),
    ("characters.pc.name", ""),
    ("world.fact.visibility", "everyone"),
    ("world.fact.text", []),
    ("npcs.npc.knowledge.fact.source", 8),
    ("npcs.npc.knowledge.fact.acquired_at", 1),
    ("npcs.npc.knowledge.fact.certainty", "maybe"),
    ("relationships.r.subject", "missing"),
    ("relationships.r.attitude", None),
    ("clock", -1),
    ("gm.continuity", {}),
    ("next_decision", ""),
    ("events", [{"id": "e", "at": 2, "text": "future"}]),
    ("commands", {"c": {"request": {}, "result": {}}}),
]


@pytest.mark.parametrize("field,value", MALFORMED)
def test_a03_reject_before_write(campaign, tmp_path, field, value):
    state = fixture()
    target = state
    keys = field.split(".")
    for key in keys[:-1]:
        target = target[key]
    target[keys[-1]] = value
    before = storage.inventory(campaign)
    with pytest.raises(ValueError):
        storage.save(campaign, state, 0)
    assert storage.inventory(campaign) == before
    destination = tmp_path / "invalid"
    with pytest.raises(ValueError):
        storage.initialize(destination, "Bad", state, "2026-12-07")
    assert not destination.exists()


@pytest.mark.parametrize("state", [{"version": 1, "characters": {}}, {}])
def test_dnd_unknown_rejected_without_partial_start(tmp_path, state):
    root = tmp_path / "not-created"
    with pytest.raises(ValueError):
        storage.initialize(root, "Test", state, "2026-12-07")
    assert not root.exists()


def test_invalid_date_and_name_create_nothing(tmp_path):
    for name, day in [("", "2026-12-07"), ("Test", "bad-date")]:
        with pytest.raises(ValueError):
            storage.initialize(tmp_path / "absent", name, fixture(), day)
        assert not (tmp_path / "absent").exists()


def mutate(campaign):
    state = storage.load(campaign)
    state["characters"]["pc"].update(hp=1, credits=2)
    state["world"]["fact"]["text"] = "Changed world"
    state["npcs"]["npc"]["knowledge"]["fact"]["belief"] = "Changed belief"
    state["relationships"]["r"]["attitude"] = "hostile"
    state["clock"] = 50
    state["events"] = [{"id": "e1", "at": 50, "text": "Changed event"}]
    state["gm"]["continuity"] = "Changed continuity"
    state["next_decision"] = "Changed next decision"
    state["revision"] = 1
    storage.save(campaign, state, 0)
    for name in (
        "player-journal.md",
        "dm/adventure-spine.md",
        "sessions/session-001.md",
        "characters/test.md",
        "images/prompts/new.md",
        "dm/late-fact.md",
    ):
        (campaign / name).parent.mkdir(parents=True, exist_ok=True)
        (campaign / name).write_text(
            "Changed synthetic prose", encoding="utf-8"
        )


def test_a04_whole_rollback_and_portable_checkpoint(campaign, tmp_path):
    original = storage.inventory(campaign)
    initial_manifest = json.loads(original["questforge.json"])
    storage.checkpoint(campaign, "before")
    checkpoint = campaign / "checkpoints/before.swn.json"
    assert storage.decode(json.loads(checkpoint.read_bytes())) == original
    mutate(campaign)
    (campaign / "images/assets").mkdir(parents=True)
    (campaign / "images/assets/optional.png").write_bytes(b"synthetic-media")
    live_manifest = json.loads((campaign / "questforge.json").read_bytes())
    storage.restore(campaign, "before", 1)
    result = storage.load(campaign)
    assert result == dict(fixture(), revision=2)
    restored = storage.inventory(campaign)
    assert set(restored) == set(original)
    for name in original.keys() - {"game-state.json", "questforge.json"}:
        assert restored[name] == original[name]
    manifest = json.loads(restored["questforge.json"])
    assert (
        manifest["storage"]["snapshot"]
        != initial_manifest["storage"]["snapshot"]
    )
    assert (
        manifest["storage"]["snapshot"]["parentSaveId"]
        == live_manifest["storage"]["snapshot"]["saveId"]
    )
    assert (campaign / "images/assets/optional.png").exists()
    assert checkpoint.exists()
    assert campaign_save.inspect_campaign(campaign).ok
    assert manifest["storage"]["snapshot"][
        "files"
    ] == campaign_save.file_records(campaign, "canonical")
    archive = campaign_save.build_portable_archive(
        campaign, tmp_path / "export.zip"
    )
    assert archive
    with zipfile.ZipFile(tmp_path / "export.zip") as package:
        assert package.testzip() is None
        assert any(
            name.endswith("checkpoints/before.swn.json")
            for name in package.namelist()
        )


@pytest.mark.parametrize(
    "point",
    [
        "restore-validation",
        "before-commit",
        "after-file:game-state.json",
        "after-file:player-journal.md",
        "before-manifest",
        "after-manifest",
    ],
)
@pytest.mark.parametrize("operation", ["save", "restore"])
def test_a05_failure_rolls_back(campaign, point, operation):
    storage.checkpoint(campaign, "before")
    storage.execute(campaign, "spend", request())
    before = storage.inventory(campaign)

    def fail(actual):
        if actual == point:
            raise OSError("Injected interruption")

    with pytest.raises(OSError, match="Injected"):
        if operation == "restore":
            storage.restore(campaign, "before", 1, fail)
        else:
            state = storage.load(campaign)
            state.update(clock=6, revision=2)
            storage.save(campaign, state, 1, fail)
    assert storage.inventory(campaign) == before
    assert storage.load(campaign)["revision"] == 1
    assert campaign_save.inspect_campaign(campaign).ok


class ProcessDeath(BaseException):
    pass


@pytest.mark.parametrize(
    "point",
    [
        "restore-validation",
        "before-commit",
        "after-file:game-state.json",
        "before-manifest",
        "after-manifest",
    ],
)
def test_process_death_requires_recovery(campaign, point):
    storage.checkpoint(campaign, "before")
    storage.execute(campaign, "spend", request())
    before = storage.inventory(campaign)

    def die(actual):
        if actual == point:
            raise ProcessDeath()

    with pytest.raises(ProcessDeath):
        storage.restore(campaign, "before", 1, die)
    with pytest.raises(ValueError, match="transaction"):
        storage.load(campaign)
    with pytest.raises(ValueError, match="transaction"):
        campaign_save.record_local_save(campaign)
    assert storage.recover(campaign)["status"] == "recovered"
    assert storage.inventory(campaign) == before
    assert storage.recover(campaign)["status"] == "no-recovery-needed"


def test_duplicate_commands_survive_reload(campaign):
    first = storage.execute(campaign, "spend", request())
    before = storage.inventory(campaign)
    assert storage.execute(campaign, "spend", request()) == first
    assert storage.inventory(campaign) == before
    assert storage.load(campaign)["characters"]["pc"]["credits"] == 90
    for command_id, payload in [
        ("spend", dict(request(), spend=20)),
        ("new-id", request()),
    ]:
        with pytest.raises(ValueError):
            storage.execute(campaign, command_id, payload)
        assert storage.inventory(campaign) == before


def test_command_is_pure_and_injected():
    state = fixture()
    before = copy.deepcopy(state)
    assert command(state, "c", request()) == command(state, "c", request())
    assert state == before


def test_deterministic_check_is_sourced_and_pure():
    payload = dict(
        command_id="check",
        dice=[1, 6],
        modifiers={"skill": 0, "attribute": 1},
        target=8,
        at=10,
        exception=None,
    )
    before = copy.deepcopy(payload)
    assert skill_check(payload) == skill_check(payload)
    result = skill_check(payload)
    assert result["status"] == "resolved"
    assert result["outcome"] == "success"
    assert result["total"] == 8
    assert result["rule_reference"]["printed_page"] == 47
    assert result["rule_reference"]["pdf_page"] == 51
    assert result["inputs"] == before
    result["inputs"]["dice"][0] = 6
    assert payload == before
    with pytest.raises(ValueError):
        skill_check(dict(payload, dice=[True]))


@pytest.mark.parametrize(
    "dice", [(a, b) for a in range(1, 7) for b in range(1, 7)]
)
@pytest.mark.parametrize(
    "skill,attribute,target,successes",
    [(0, 0, 8, 15), (-1, 0, 8, 10), (1, 1, 10, 15)],
)
def test_all_ordinary_2d6_results(dice, skill, attribute, target, successes):
    # Source: Revised Free Edition p.47. The independent enumeration below
    # verifies both threshold outcomes and known triangular 2d6 counts.
    payload = dict(
        command_id="ordinary",
        dice=list(dice),
        modifiers=dict(skill=skill, attribute=attribute),
        target=target,
        at=0,
        exception=None,
    )
    result = skill_check(payload)
    assert result["total"] == dice[0] + dice[1] + skill + attribute
    assert result["outcome"] == (
        "success" if result["total"] >= target else "failure"
    )
    assert (
        sum(
            a + b + skill + attribute >= target
            for a in range(1, 7)
            for b in range(1, 7)
        )
        == successes
    )


@pytest.mark.parametrize(
    "target,outcome", [(7, "success"), (8, "success"), (9, "failure")]
)
def test_check_threshold_and_no_automatic_partial_success(target, outcome):
    payload = dict(
        command_id="boundary",
        dice=[3, 5],
        modifiers=dict(skill=0, attribute=0),
        target=target,
        at=42,
        exception=None,
    )
    result = skill_check(payload)
    assert result["outcome"] == outcome
    assert result["at"] == 42
    assert result["delta"] == {}


@pytest.mark.parametrize(
    "dice", [[], [1], [1, 2, 3], [0, 6], [1, 7], [True, 6]]
)
def test_invalid_ordinary_dice_rejected(dice):
    with pytest.raises(ValueError):
        skill_check(
            dict(
                command_id="bad",
                dice=dice,
                modifiers=dict(skill=0, attribute=0),
                target=8,
                at=0,
                exception=None,
            )
        )


@pytest.mark.parametrize(
    "exception",
    [
        "expert-reroll",
        "focus-alternate-dice",
        "opposed",
        "technical-untrained",
    ],
)
def test_check_exceptions_explicitly_unsupported(exception):
    result = skill_check(
        dict(
            command_id="exception",
            dice=[2, 4, 6],
            modifiers=dict(skill=0, attribute=0),
            target=8,
            at=0,
            exception=exception,
        )
    )
    assert result["status"] == "unsupported"
    assert result["total"] is None
    assert result["outcome"] is None


@pytest.mark.parametrize(
    "modifiers",
    [
        {"proficiency": 2},
        {"skill": -2, "attribute": 0},
        {"skill": 0, "attribute": True},
        {"skill": 0, "attribute": 0, "aid": 1},
    ],
)
def test_check_modifier_boundary(modifiers):
    with pytest.raises(ValueError):
        skill_check(
            dict(
                command_id="bad",
                dice=[3, 4],
                modifiers=modifiers,
                target=8,
                at=0,
                exception=None,
            )
        )


@pytest.mark.parametrize(
    "checkpoint_id", ["../escape", "UPPER", "con:", "a/b", "İ", ""]
)
def test_checkpoint_path_safety(campaign, checkpoint_id):
    with pytest.raises(ValueError):
        storage.checkpoint(campaign, checkpoint_id)


def test_checkpoint_corruption_and_wrong_identity(campaign):
    storage.checkpoint(campaign, "before")
    path = campaign / "checkpoints/before.swn.json"
    payload = json.loads(path.read_bytes())
    payload["game-state.json"]["sha256"] = "broken"
    path.write_bytes(storage.encode(payload))
    before = storage.inventory(campaign)
    with pytest.raises(ValueError, match="hash"):
        storage.restore(campaign, "before", 0)
    assert storage.inventory(campaign) == before


def test_optional_media_failure_does_not_block_canonical(
    campaign, monkeypatch
):
    original = campaign_save.campaign_files

    def media_failure(root, profile):
        if profile == "complete":
            raise OSError("Optional media unavailable")
        return original(root, profile)

    monkeypatch.setattr(campaign_save, "campaign_files", media_failure)
    storage.execute(campaign, "spend", request())
    storage.checkpoint(campaign, "after")
    assert storage.load(campaign)["revision"] == 1


def test_legacy_entry_points_refuse_swn_campaign(campaign):
    from scripts.campaign_memory import create_campaign
    from scripts.game_state import new_state as dnd_state, save_state

    before = storage.inventory(campaign)
    with pytest.raises(ValueError, match="SWN"):
        save_state(campaign, dnd_state("Synthetic"))
    with pytest.raises(ValueError, match="SWN"):
        create_campaign(campaign.parent, campaign.name)
    assert storage.inventory(campaign) == before


def test_immutable_checkpoint_and_wrong_campaign(campaign, tmp_path):
    storage.checkpoint(campaign, "before")
    with pytest.raises(FileExistsError):
        storage.checkpoint(campaign, "before")
    other = tmp_path / "other"
    state = fixture()
    state["campaign_id"] = "other-campaign"
    storage.initialize(other, "Other", state, "2026-12-07")
    (other / "checkpoints/before.swn.json").write_bytes(
        (campaign / "checkpoints/before.swn.json").read_bytes()
    )
    before = storage.inventory(other)
    with pytest.raises(ValueError, match="Wrong campaign"):
        storage.restore(other, "before", 0)
    assert storage.inventory(other) == before


def test_recovery_itself_can_be_interrupted(campaign, monkeypatch):
    storage.checkpoint(campaign, "before")
    storage.execute(campaign, "spend", request())
    before = storage.inventory(campaign)

    def die(point):
        if point == "after-file:game-state.json":
            raise ProcessDeath()

    with pytest.raises(ProcessDeath):
        storage.restore(campaign, "before", 1, die)
    original = storage.atomic

    def fail(path, data):
        if path.name == "game-state.json":
            raise OSError("Recovery interrupted")
        return original(path, data)

    monkeypatch.setattr(storage, "atomic", fail)
    with pytest.raises(OSError):
        storage.recover(campaign)
    assert storage.transaction_path(campaign).exists()
    monkeypatch.setattr(storage, "atomic", original)
    storage.recover(campaign)
    assert storage.inventory(campaign) == before


def test_restore_removes_session_and_restores_manifest_metadata(campaign):
    storage.checkpoint(campaign, "before")
    (campaign / "sessions/session-002.md").write_text("Synthetic session")
    manifest_path = campaign / "questforge.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest["currentSession"] = 2
    manifest["currentScene"] = {"id": "later", "label": "later"}
    manifest_path.write_bytes(storage.encode(manifest))
    campaign_save.record_local_save(campaign)
    storage.restore(campaign, "before", 0)
    assert not (campaign / "sessions/session-002.md").exists()
    manifest = json.loads(manifest_path.read_bytes())
    assert manifest["currentSession"] == 1
    assert manifest["currentScene"]["label"] == "opening"
    assert campaign_save.cloud_plan(campaign)[
        "files"
    ] == campaign_save.file_records(campaign, "canonical")


def test_initialization_io_failure_never_exposes_destination(
    tmp_path, monkeypatch
):
    original = storage.atomic

    def fail(path, data):
        if path.name == "game-state.json":
            raise OSError("Injected startup write failure")
        return original(path, data)

    monkeypatch.setattr(storage, "atomic", fail)
    destination = tmp_path / "absent"
    with pytest.raises(OSError):
        storage.initialize(destination, "Test", fixture(), "2026-12-07")
    assert not destination.exists()
    assert not list(tmp_path.glob(".swn-start-*"))


def test_pending_transaction_blocks_cloud_manifest_commit(campaign, tmp_path):
    storage.transaction_path(campaign).mkdir()
    with pytest.raises(ValueError, match="transaction"):
        campaign_save.commit_cloud_manifest(
            campaign, tmp_path / "none", tmp_path / "none"
        )
    storage.recover(campaign)


def test_canonical_prose_transaction_and_corrupt_undo(campaign):
    target = storage.inventory(campaign)
    state = json.loads(target["game-state.json"])
    state["revision"] = 1
    target["game-state.json"] = storage.encode(state)
    target["player-journal.md"] = b"Synthetic journal update\n"
    target["dm/new-fact.md"] = b"Synthetic GM fact\n"
    storage.commit(campaign, target, 0)
    assert (campaign / "dm/new-fact.md").read_bytes() == target[
        "dm/new-fact.md"
    ]
    before = storage.inventory(campaign)
    journal = storage.transaction_path(campaign)
    journal.mkdir()
    (journal / "undo.json").write_text('{"broken": {}}')
    with pytest.raises(ValueError):
        storage.recover(campaign)
    assert storage.inventory(campaign) == before
    assert journal.exists()
