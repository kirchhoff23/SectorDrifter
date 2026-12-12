"""Revisioned, idempotent Phase 2 adapters over recoverable Phase 1 saves."""

import re
from copy import deepcopy

from . import storage
from .characters import create_character, require, update_character
from .state import fields, integer, new_state, string, validate


def identifier(value):
    require(
        type(value) is str
        and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value),
        "Portable character ID required",
    )


def validate_request(request):
    fields(request, "expected_revision at character operation payload")
    integer(request["expected_revision"])
    integer(request["at"])
    identifier(request["character"])
    require(
        request["operation"] in ("create", "update"),
        "Unknown character operation",
    )
    require(type(request["payload"]) is dict, "Character payload required")
    if request["operation"] == "create":
        create_character(request["payload"])
    else:
        action = request["payload"]
        require("type" in action, "Character action type required")
        shapes = {
            "xp": "type amount",
            "buy": "type entry",
            "move": "type index location bundled",
            "advance": "type hp_dice focus techniques",
            "skill": "type skill technique training",
            "attribute": "type attribute training",
            "technique": "type technique training",
        }
        require(action["type"] in shapes, "Unsupported action")
        fields(action, shapes[action["type"]])
        from .characters import (
            ATTRS,
            DATA,
            PSYCHIC,
            SKILLS,
            die,
            inventory_entry,
            sequence,
        )

        kind = action["type"]
        if kind == "xp":
            integer(action["amount"])
        elif kind == "buy":
            inventory_entry(action["entry"])
        elif kind == "move":
            integer(action["index"])
            require(
                action["location"] in ("readied", "stowed")
                and type(action["bundled"]) is bool,
                "Invalid inventory move",
            )
        elif kind == "advance":
            rolls = sequence(action["hp_dice"])
            require(2 <= len(rolls) <= 10, "Level-up HP dice count invalid")
            for value in rolls:
                die(value)
            for chosen in sequence(action["techniques"]):
                require(chosen in DATA["techniques"], "Unsupported technique")
            if action["focus"] is not None:
                picked = action["focus"]
                require(type(picked) is dict, "Focus grant object required")
                fields(
                    {k: v for k, v in picked.items() if k != "redirect"},
                    "id skill background_approved",
                )
                require(
                    picked.get("redirect") is None
                    or picked["redirect"] in SKILLS + PSYCHIC,
                    "Unknown redirect skill",
                )
                require(
                    picked["id"] in DATA["foci"]
                    and type(picked["background_approved"]) is bool,
                    "Invalid focus",
                )
                require(
                    picked["skill"] is None
                    or picked["skill"] in SKILLS + PSYCHIC,
                    "Invalid focus skill",
                )
        else:
            string(action["training"])
            if kind == "attribute":
                require(action["attribute"] in ATTRS, "Unknown attribute")
            elif kind == "skill":
                require(action["skill"] in SKILLS + PSYCHIC, "Unknown skill")
                require(
                    action["technique"] is None
                    or action["technique"] in DATA["techniques"],
                    "Unknown technique",
                )
            else:
                require(
                    action["technique"] in DATA["techniques"],
                    "Unknown technique",
                )


def validate_receipt(command_id, receipt, revision):
    validate_request(receipt["request"])
    result = receipt["result"]
    fields(result, "command_id revision status delta")
    require(
        result["command_id"] == command_id and result["status"] == "applied",
        "Invalid character receipt",
    )
    integer(result["revision"], 1)
    require(
        result["revision"] == receipt["request"]["expected_revision"] + 1
        and result["revision"] <= revision,
        "Invalid receipt revision",
    )
    fields(result["delta"], "character operation credits level")
    require(
        result["delta"]["character"] == receipt["request"]["character"]
        and result["delta"]["operation"] == receipt["request"]["operation"],
        "Receipt request mismatch",
    )
    require(
        type(result["delta"]["credits"]) is int,
        "Integer credit delta required",
    )
    integer(result["delta"]["level"], 1)


def transition(state, command_id, request):
    validate(state)
    require(
        state["schema_version"] == 2,
        "Create a schema-2 SWN campaign; no silent upgrade",
    )
    string(command_id)
    validate_request(request)
    previous = state["commands"].get(command_id)
    if previous:
        from .characters import exact_equal

        require(
            exact_equal(previous["request"], request),
            "Command ID reused with different inputs",
        )
        return deepcopy(state), deepcopy(previous["result"])
    require(
        request["expected_revision"] == state["revision"], "Stale revision"
    )
    require(request["at"] >= state["clock"], "Clock cannot move backwards")
    updated = deepcopy(state)
    key = request["character"]
    old = state["characters"].get(key)
    if request["operation"] == "create":
        require(
            old is None and key not in state["npcs"],
            "Entity ID already exists",
        )
        character = create_character(request["payload"])
    else:
        require(old is not None, "Unknown character")
        character = update_character(old, request["payload"])
    updated["characters"][key] = character
    updated["revision"] += 1
    updated["clock"] = request["at"]
    result = dict(
        command_id=command_id,
        revision=updated["revision"],
        status="applied",
        delta=dict(
            character=key,
            operation=request["operation"],
            credits=character["credits"] - (old["credits"] if old else 0),
            level=character["record"]["level"],
        ),
    )
    updated["commands"][command_id] = dict(
        request=deepcopy(request), result=deepcopy(result)
    )
    validate(updated)
    return updated, result


def sheet(character):
    record = character["record"]
    return "\n".join(
        [
            "# " + character["name"],
            "",
            "Derived from game-state.json; do not edit as authority.",
            "",
            f"Class: {record['class']}; level: {record['level']}; XP: {record['xp']}",
            f"HP: {character['hp']}/{record['max_hp']}; credits: {character['credits']}",
            f"Goal: {record['goal']}; homeworld: {record['homeworld']}",
            "",
            "```json",
            storage.encode(record).decode("utf-8").rstrip(),
            "```",
            "",
        ]
    )


def execute(root, command_id, request, fault=lambda point: None):
    state = storage.load(root)
    updated, result = transition(state, command_id, request)
    if updated != state:
        target = storage.inventory(root)
        target["game-state.json"] = storage.encode(updated)
        key = request["character"]
        target[f"characters/{key}.md"] = sheet(
            updated["characters"][key]
        ).encode("utf-8")
        storage.commit(root, target, state["revision"], fault)
    return result


def start(root, payload):
    fields(payload, "campaign_id name date character spec")
    identifier(payload["character"])
    state = new_state(payload["campaign_id"])
    state["schema_version"] = 2
    state["characters"][payload["character"]] = create_character(
        payload["spec"]
    )
    validate(state)
    # Initialization validates everything before exposing a campaign. The derived
    # sheet is optional presentation; no second post-start canonical mutation.
    return storage.initialize(root, payload["name"], state, payload["date"])
