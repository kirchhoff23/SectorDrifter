"""Strict, deliberately small Phase 1 storage schema."""

from copy import deepcopy

RULESET = "swn-revised-free"
VERSION = "revised-free-2017"


def fields(value, names):
    if type(value) is not dict or set(value) != set(names.split()):
        raise ValueError(f"Expected exact fields: {names}")


def string(value):
    if type(value) is not str or not value.strip():
        raise ValueError("Expected nonempty string")


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"Expected integer >= {minimum}")


def records(value):
    if type(value) is not dict:
        raise ValueError("Expected ID-indexed object")
    for key in value:
        string(key)
    return value.items()


def validate(state):
    if (
        type(state) is dict
        and type(state.get("schema_version")) is int
        and state.get("schema_version") == 5
    ):
        from .space import validate as validate_space

        validate_space(state)
        return
    if (
        type(state) is dict
        and type(state.get("schema_version")) is int
        and state.get("schema_version") == 4
    ):
        from .story import validate_story

        validate_story(state)
        return
    if (
        type(state) is dict
        and type(state.get("schema_version")) is int
        and state.get("schema_version") == 3
    ):
        from .play import validate_play

        validate_play(state)
        return
    fields(
        state,
        "schema_version ruleset_id ruleset_version campaign_id "
        "revision characters world npcs relationships clock events gm "
        "next_decision commands",
    )
    if (
        type(state["schema_version"]) is not int
        or state["schema_version"] not in (1, 2)
        or state["ruleset_id"] != RULESET
        or state["ruleset_version"] != VERSION
    ):
        raise ValueError(
            "Unsupported SWN schema/ruleset/version; no conversion"
        )
    string(state["campaign_id"])
    integer(state["revision"])
    integer(state["clock"])
    for _, character in records(state["characters"]):
        if state["schema_version"] == 2:
            from .characters import validate_character

            validate_character(character)
            continue
        fields(character, "name hp credits")
        string(character["name"])
        integer(character["hp"])
        integer(character["credits"])
    for _, fact in records(state["world"]):
        fields(fact, "text visibility")
        string(fact["text"])
        if fact["visibility"] not in ("gm", "player"):
            raise ValueError("Unknown visibility")
    for _, npc in records(state["npcs"]):
        fields(npc, "name knowledge")
        string(npc["name"])
        for fact_id, knowledge in records(npc["knowledge"]):
            if fact_id not in state["world"]:
                raise ValueError("Unknown fact")
            fields(knowledge, "belief source acquired_at certainty")
            string(knowledge["belief"])
            string(knowledge["source"])
            integer(knowledge["acquired_at"])
            if knowledge["acquired_at"] > state["clock"]:
                raise ValueError("Knowledge acquired in future")
            if knowledge["certainty"] not in ("certain", "uncertain"):
                raise ValueError("Unknown certainty")
    entities = set(state["characters"]) | set(state["npcs"])
    if set(state["characters"]) & set(state["npcs"]):
        raise ValueError("Entity IDs must be unique")
    for _, relation in records(state["relationships"]):
        fields(relation, "subject object attitude")
        string(relation["subject"])
        string(relation["object"])
        if (
            relation["subject"] not in entities
            or relation["object"] not in entities
        ):
            raise ValueError("Unknown relationship entity")
        string(relation["attitude"])
    if type(state["events"]) is not list:
        raise ValueError("Expected event list")
    ids = set()
    for event in state["events"]:
        fields(event, "id at text")
        string(event["id"])
        integer(event["at"])
        string(event["text"])
        if event["id"] in ids or event["at"] > state["clock"]:
            raise ValueError("Duplicate/future event")
        ids.add(event["id"])
    fields(state["gm"], "continuity")
    string(state["gm"]["continuity"])
    string(state["next_decision"])
    for command_id, receipt in records(state["commands"]):
        fields(receipt, "request result")
        if state["schema_version"] == 2:
            from .character_commands import validate_receipt

            validate_receipt(command_id, receipt, state["revision"])
            continue
        validate_request(receipt["request"])
        result = receipt["result"]
        fields(result, "command_id revision status delta")
        if result["command_id"] != command_id or result["status"] != "applied":
            raise ValueError("Invalid command receipt")
        integer(result["revision"], 1)
        if result["revision"] > state["revision"]:
            raise ValueError("Future receipt")
        fields(result["delta"], "character credits clock")
        string(result["delta"]["character"])
        integer(result["delta"]["credits"], -(10**18))
        integer(result["delta"]["clock"])
        request = receipt["request"]
        if (
            result["revision"] != request["expected_revision"] + 1
            or result["delta"]["character"] != request["character"]
            or result["delta"]["credits"] != -request["spend"]
        ):
            raise ValueError("Receipt does not match request")


def new_state(campaign_id):
    state = dict(
        schema_version=1,
        ruleset_id=RULESET,
        ruleset_version=VERSION,
        campaign_id=campaign_id,
        revision=0,
        characters={},
        world={},
        npcs={},
        relationships={},
        clock=0,
        events=[],
        gm={"continuity": "No events yet."},
        next_decision="Choose the opening situation.",
        commands={},
    )
    validate(state)
    return state


def validate_request(request):
    fields(request, "expected_revision at character spend")
    integer(request["expected_revision"])
    integer(request["at"])
    string(request["character"])
    integer(request["spend"])


def command(state, command_id, request):
    """Record an explicit credit expenditure, not a purchase rules engine."""
    validate(state)
    if state["schema_version"] != 1:
        raise ValueError("Use character commands for schema-2 characters")
    string(command_id)
    validate_request(request)
    previous = state["commands"].get(command_id)
    if previous:
        if previous["request"] != request:
            raise ValueError("Command ID reused with different inputs")
        return deepcopy(state), deepcopy(previous["result"])
    if request["expected_revision"] != state["revision"]:
        raise ValueError("Stale revision")
    if request["at"] < state["clock"]:
        raise ValueError("Clock cannot move backwards")
    updated = deepcopy(state)
    character = updated["characters"].get(request["character"])
    if character is None or character["credits"] < request["spend"]:
        raise ValueError("Unknown character or insufficient credits")
    character["credits"] -= request["spend"]
    updated["revision"] += 1
    updated["clock"] = request["at"]
    result = dict(
        command_id=command_id,
        revision=updated["revision"],
        status="applied",
        delta=dict(
            character=request["character"],
            credits=-request["spend"],
            clock=request["at"] - state["clock"],
        ),
    )
    updated["commands"][command_id] = dict(
        request=deepcopy(request), result=deepcopy(result)
    )
    validate(updated)
    return updated, result
