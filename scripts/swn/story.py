"""Explicit knowledge flow and finite narrative clocks, not faction mechanics."""

import hashlib
import re
from copy import deepcopy
from pathlib import Path

from . import play, storage
from .characters import exact_equal, require
from .state import fields, integer, records, string, validate

ROOT_FIELDS = "schema_version ruleset_id ruleset_version campaign_id revision characters world npcs relationships clock events gm next_decision commands ground story"
STORY_FIELDS = "version player profiles places routes situations fronts messages history imports relations"
SHAPES = {
    "enable": "type origin place decision profiles",
    "fact": "type id text visibility",
    "npc": "type id name alias location introduced",
    "place": "type id name description visible",
    "route": "type id origin destination seconds visible",
    "learn": "type target fact belief certainty source_kind source_actor source_label",
    "communicate": "type sender recipients facts channel delay available",
    "meet": "type npc",
    "relocate": "type npc location",
    "dialogue": "type npc references channel available context_revision",
    "relationship": "type id subject object attitude visible",
    "situation": "type id title location description opportunities stakes visible",
    "ignore": "type situation reason",
    "resolve": "type situation outcome",
    "decision": "type text",
    "continuity": "type text",
    "front": "type id name faction intent location interval next_at steps",
    "front-control": "type id paused next_at reason",
    "travel": "type route reason",
    "advance": "type seconds reason",
    "import-notes": "type id title text",
}
SOURCE_KINDS = {
    "legacy",
    "observation",
    "testimony",
    "record",
    "speech",
    "radio",
    "courier",
    "front",
}


def identifier(value):
    require(
        type(value) is str
        and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value),
        "Portable story ID required",
    )


def unique(values):
    require(
        type(values) is list
        and all(type(v) is str for v in values)
        and len(values) == len(set(values)),
        "Unique string list required",
    )


def boolean(value):
    require(type(value) is bool, "Boolean required")


def ref(state, kind, value):
    return hashlib.sha256(
        (state["campaign_id"] + ":" + kind + ":" + value).encode()
    ).hexdigest()[:24]


def indexed(value):
    for key, entry in records(value):
        identifier(key)
        yield key, entry


def knowledge(state, target):
    if target == "player":
        return state["story"]["player"]["knowledge"]
    require(target in state["npcs"], "Unknown knowledge owner")
    return state["npcs"][target]["knowledge"]


def location(state, target):
    if target == "player":
        return state["story"]["player"]["location"]
    require(target in state["story"]["profiles"], "Unknown NPC profile")
    return state["story"]["profiles"][target]["location"]


def can_receive(state, target):
    keys = list(state["characters"]) if target == "player" else [target]
    return any(
        key not in state["ground"]["actors"]
        or state["ground"]["actors"][key]["condition"]
        in ("healthy", "fragile")
        for key in keys
    )


def advance_time(state, seconds):
    """Interleave existing physical deadlines and finite narrative events."""
    start = state["clock"]
    end = start + seconds
    times = {end}
    for front in state["story"]["fronts"].values():
        if not front["paused"]:
            for index in range(front["cursor"], len(front["steps"])):
                due = (
                    front["next_at"]
                    + (index - front["cursor"]) * front["interval"]
                )
                if start < due <= end:
                    times.add(due)
    for message in state["story"]["messages"].values():
        if (
            message["delivered_at"] is None
            and start < message["arrive_at"] <= end
        ):
            times.add(message["arrive_at"])
    for actor in state["ground"]["actors"].values():
        for due in (
            actor["recover_at"],
            actor["medical_death_at"],
            None if actor["down_at"] is None else actor["down_at"] + 36,
        ):
            if due is not None and start < due <= end:
                times.add(due)
    if state["schema_version"] == 5:
        from .space import deadlines

        times.update(deadlines(state, start, end))
    for stamp in sorted(times):
        previous = state["clock"]
        if state["schema_version"] == 5:
            from .space import elapse

            elapse(state, stamp - previous)
        play._tick_ground(state, stamp - previous)
        advance_due(state, previous, stamp)


def event(state, event_id, kind, text, at=None):
    string(text)
    require(
        not any(e["id"] == event_id for e in state["events"]),
        "Event ID already exists",
    )
    state["events"].append(
        dict(
            id=event_id,
            at=state["clock"] if at is None else at,
            text=f"{kind}: {text}",
        )
    )


def journal(state, event_id, text, at=None):
    string(text)
    state["story"]["player"]["journal"].append(
        dict(
            event=event_id, at=state["clock"] if at is None else at, text=text
        )
    )


def learn(
    state,
    target,
    fact,
    belief,
    certainty,
    event_id,
    kind,
    source_actor=None,
    label=None,
    at=None,
):
    require(fact in state["world"], "Unknown world fact")
    string(belief)
    require(
        certainty in ("certain", "uncertain") and kind in SOURCE_KINDS,
        "Invalid belief provenance",
    )
    if source_actor is not None:
        knowledge(state, source_actor)
    if label is not None:
        string(label)
    stamp = state["clock"] if at is None else at
    key = "h-" + ref(state, "history", event_id + ":" + target + ":" + fact)
    require(key not in state["story"]["history"], "Duplicate acquisition")
    state["story"]["history"][key] = dict(
        event=event_id,
        target=target,
        fact=fact,
        belief=belief,
        certainty=certainty,
        source_kind=kind,
        source_actor=source_actor,
        source_label=label,
        at=stamp,
    )
    knowledge(state, target)[fact] = dict(
        belief=belief, source=key, acquired_at=stamp, certainty=certainty
    )


def validate_request(req):
    fields(req, "expected_revision at actor operation payload")
    integer(req["expected_revision"])
    integer(req["at"])
    require(
        req["actor"] == "gm" and req["operation"] == "story",
        "Explicit GM story boundary required",
    )
    p = req["payload"]
    require(
        type(p) is dict and type(p.get("type")) is str and p["type"] in SHAPES,
        "Unsupported story action",
    )
    fields(p, SHAPES[p["type"]])
    play.json_tree(p)


def validate_story(state):
    fields(state, ROOT_FIELDS)
    base = deepcopy(state)
    s = base.pop("story")
    base["schema_version"] = 3
    require(type(state["commands"]) is dict, "Command object required")
    for receipt in state["commands"].values():
        fields(receipt, "request result")
        require(type(receipt["request"]) is dict, "Request object required")
    base["commands"] = {
        key: value
        for key, value in state["commands"].items()
        if value["request"].get("operation") != "story"
    }
    play.validate_play(base)
    fields(s, STORY_FIELDS)
    require(
        type(s["version"]) is int and s["version"] == 1,
        "Unsupported narrative version",
    )
    fields(s["player"], "knowledge location visited journal")
    unique(s["player"]["visited"])
    for key, place in indexed(s["places"]):
        fields(place, "name description visible")
        string(place["name"])
        string(place["description"])
        boolean(place["visible"])
    require(
        s["player"]["location"] in s["places"]
        and set(s["player"]["visited"]) <= set(s["places"]),
        "Unknown player place",
    )
    require(
        type(s["profiles"]) is dict
        and set(s["profiles"]) == set(state["npcs"]),
        "Every narrative NPC needs one profile",
    )
    for key, profile in indexed(s["profiles"]):
        require(key not in ("player", "gm"), "Reserved NPC ID")
        fields(profile, "alias location introduced")
        string(profile["alias"])
        boolean(profile["introduced"])
        require(
            profile["location"] is None or profile["location"] in s["places"],
            "Unknown NPC place",
        )
    event_ids = {e["id"] for e in state["events"]}
    for key, history in indexed(s["history"]):
        fields(
            history,
            "event target fact belief certainty source_kind source_actor source_label at",
        )
        require(
            history["event"] in event_ids
            and history["fact"] in state["world"],
            "Unknown acquisition source/fact",
        )
        knowledge(state, history["target"])
        string(history["belief"])
        require(
            history["certainty"] in ("certain", "uncertain")
            and history["source_kind"] in SOURCE_KINDS,
            "Invalid acquisition",
        )
        integer(history["at"])
        require(history["at"] <= state["clock"], "Future acquisition")
        if history["source_actor"] is not None:
            knowledge(state, history["source_actor"])
        if history["source_label"] is not None:
            string(history["source_label"])
        require(
            key
            == "h-"
            + ref(
                state,
                "history",
                history["event"]
                + ":"
                + history["target"]
                + ":"
                + history["fact"],
            ),
            "Acquisition identity mismatch",
        )
    for target in ["player", *state["npcs"]]:
        for fact, entry in records(knowledge(state, target)):
            fields(entry, "belief source acquired_at certainty")
            require(
                fact in state["world"] and entry["source"] in s["history"],
                "Belief lacks acquisition",
            )
            h = s["history"][entry["source"]]
            require(
                exact_equal(
                    [
                        target,
                        fact,
                        entry["belief"],
                        entry["certainty"],
                        entry["acquired_at"],
                    ],
                    [
                        h["target"],
                        h["fact"],
                        h["belief"],
                        h["certainty"],
                        h["at"],
                    ],
                ),
                "Belief/source mismatch",
            )
    require(type(s["player"]["journal"]) is list, "Journal must be a list")
    for row in s["player"]["journal"]:
        fields(row, "event at text")
        string(row["text"])
        integer(row["at"])
        require(
            row["event"] in event_ids and row["at"] <= state["clock"],
            "Invalid journal event",
        )
    for _, route in indexed(s["routes"]):
        fields(route, "origin destination seconds visible")
        require(
            route["origin"] in s["places"]
            and route["destination"] in s["places"]
            and route["origin"] != route["destination"],
            "Unknown/same route endpoint",
        )
        integer(route["seconds"], 1)
        boolean(route["visible"])
    for _, situation in indexed(s["situations"]):
        fields(
            situation,
            "title location description opportunities stakes visible status",
        )
        for k in ("title", "description", "stakes"):
            string(situation[k])
        require(
            situation["location"] in s["places"]
            and situation["status"] in ("open", "ignored", "resolved"),
            "Invalid situation",
        )
        unique(situation["opportunities"])
        for value in situation["opportunities"]:
            string(value)
        boolean(situation["visible"])
    for key, front in indexed(s["fronts"]):
        fields(
            front,
            "name faction intent location interval next_at steps cursor paused",
        )
        for k in ("name", "faction", "intent"):
            string(front[k])
        require(front["location"] in s["places"], "Unknown front place")
        integer(front["interval"], 1)
        integer(front["next_at"])
        integer(front["cursor"])
        boolean(front["paused"])
        require(
            type(front["steps"]) is list
            and 1 <= len(front["steps"]) <= 100
            and front["cursor"] <= len(front["steps"]),
            "Invalid finite front",
        )
        require(
            front["paused"]
            or front["cursor"] == len(front["steps"])
            or front["next_at"] > state["clock"],
            "Unprocessed front deadline",
        )
        for step in front["steps"]:
            fields(step, "changes observers text")
            string(step["text"])
            unique(step["observers"])
            for observer in step["observers"]:
                knowledge(state, observer)
            require(
                type(step["changes"]) is dict and step["changes"],
                "Front changes required",
            )
            for fact, text in step["changes"].items():
                require(fact in state["world"], "Unknown front fact")
                string(text)
    for key, message in indexed(s["messages"]):
        fields(
            message,
            "sender recipients channel sent_at arrive_at delivered_at claims",
        )
        knowledge(state, message["sender"])
        unique(message["recipients"])
        require(
            message["recipients"]
            and message["sender"] not in message["recipients"],
            "Invalid recipients",
        )
        for target in message["recipients"]:
            knowledge(state, target)
        require(
            message["channel"] in ("speech", "radio", "courier"),
            "Unknown channel",
        )
        integer(message["sent_at"])
        integer(message["arrive_at"])
        require(
            message["sent_at"] <= state["clock"]
            and message["arrive_at"] >= message["sent_at"],
            "Invalid transmission time",
        )
        require(
            (
                message["delivered_at"] is None
                and message["arrive_at"] > state["clock"]
            )
            or (
                type(message["delivered_at"]) is int
                and message["delivered_at"]
                == message["arrive_at"]
                <= state["clock"]
            ),
            "Unprocessed/invalid message",
        )
        require(
            type(message["claims"]) is dict and message["claims"],
            "Message claims required",
        )
        for fact, claim in message["claims"].items():
            fields(claim, "belief certainty source")
            require(
                claim["source"] in s["history"], "Missing transmission source"
            )
            h = s["history"][claim["source"]]
            require(
                h["at"] <= message["sent_at"],
                "Transmission source acquired after dispatch",
            )
            require(
                [message["sender"], fact, claim["belief"], claim["certainty"]]
                == [h["target"], h["fact"], h["belief"], h["certainty"]],
                "Transmission changed its source belief",
            )
    require(
        type(s["relations"]) is dict
        and set(s["relations"]) == set(state["relationships"]),
        "Missing relationship visibility",
    )
    for visible in s["relations"].values():
        boolean(visible)
    for _, imported in indexed(s["imports"]):
        fields(imported, "title text sha256 trust")
        string(imported["title"])
        string(imported["text"])
        require(
            len(imported["text"]) <= 100000
            and imported["trust"] == "untrusted"
            and imported["sha256"]
            == hashlib.sha256(imported["text"].encode()).hexdigest(),
            "Invalid inert import",
        )
    for key, receipt in state["commands"].items():
        if receipt["request"].get("operation") != "story":
            continue
        string(key)
        validate_request(receipt["request"])
        result = receipt["result"]
        fields(result, "command_id revision status action result")
        require(
            result["command_id"] == key
            and result["status"] == "applied"
            and result["action"] == receipt["request"]["payload"]["type"],
            "Invalid story receipt",
        )
        integer(result["revision"], 1)
        require(
            result["revision"]
            == receipt["request"]["expected_revision"] + 1
            <= state["revision"],
            "Invalid story revision",
        )
        play.json_tree(result["result"])


def advance_due(state, previous, now):
    """Finite authored consequences; simultaneous fronts precede deliveries."""
    s = state["story"]
    due = []
    for key, front in s["fronts"].items():
        if front["paused"]:
            continue
        for index in range(front["cursor"], len(front["steps"])):
            at = (
                front["next_at"]
                + (index - front["cursor"]) * front["interval"]
            )
            if at <= now:
                due.append((at, "front", key, index))
    for key, message in s["messages"].items():
        if message["delivered_at"] is None and message["arrive_at"] <= now:
            due.append((message["arrive_at"], "message", key, 0))
    for at, kind, key, index in sorted(due):
        if kind == "front":
            front = s["fronts"][key]
            step = front["steps"][index]
            eid = "front-" + key + "-" + str(index)
            event(state, eid, "consequence", step["text"], at)
            for fact, text in step["changes"].items():
                state["world"][fact]["text"] = text
                for observer in step["observers"]:
                    if location(state, observer) == front[
                        "location"
                    ] and can_receive(state, observer):
                        learn(
                            state,
                            observer,
                            fact,
                            text,
                            "certain",
                            eid,
                            "front",
                            label=key,
                            at=at,
                        )
                        if observer == "player":
                            journal(state, eid, "You observe: " + text, at)
            front["cursor"] += 1
            front["next_at"] += front["interval"]
        else:
            m = s["messages"][key]
            eid = "delivery-" + key
            event(state, eid, "communication", "Recorded delivery", at)
            for target in m["recipients"]:
                if not can_receive(state, target):
                    continue
                for fact, claim in m["claims"].items():
                    learn(
                        state,
                        target,
                        fact,
                        claim["belief"],
                        claim["certainty"],
                        eid,
                        m["channel"],
                        m["sender"],
                        key,
                        at,
                    )
                    if target == "player":
                        journal(
                            state,
                            eid,
                            "You receive a claim: " + claim["belief"],
                            at,
                        )
            m["delivered_at"] = at


def apply(state, p, eid):
    s = state.get("story")
    kind = p["type"]
    if kind == "enable":
        require(
            state["schema_version"] == 3,
            "Story activation requires legal schema 3",
        )
        identifier(p["origin"])
        fields(p["place"], "name description")
        string(p["decision"])
        state["schema_version"] = 4
        state["story"] = dict(
            version=1,
            player=dict(
                knowledge={},
                location=p["origin"],
                visited=[p["origin"]],
                journal=[],
            ),
            profiles=deepcopy(p["profiles"]),
            places={p["origin"]: dict(p["place"], visible=True)},
            routes={},
            situations={},
            fronts={},
            messages={},
            history={},
            imports={},
            relations={key: False for key in state["relationships"]},
        )
        state["next_decision"] = p["decision"]
        event(state, eid, kind, "Explicit story activation")
        for key, npc in state["npcs"].items():
            for fact, k in list(npc["knowledge"].items()):
                learn(
                    state,
                    key,
                    fact,
                    k["belief"],
                    k["certainty"],
                    eid,
                    "legacy",
                    label=k["source"],
                    at=k["acquired_at"],
                )
        for fact, value in state["world"].items():
            if value["visibility"] == "player":
                learn(
                    state,
                    "player",
                    fact,
                    value["text"],
                    "certain",
                    eid,
                    "legacy",
                    label="Prior explicit player disclosure",
                )
        return dict(schema_version=4)
    event(state, eid, kind, "Explicit GM story action")
    if "id" in p:
        identifier(p["id"])
    if kind == "fact":
        require(p["visibility"] in ("gm", "player"), "Unknown visibility")
        string(p["text"])
        state["world"][p["id"]] = dict(
            text=p["text"], visibility=p["visibility"]
        )
        # A disclosure is explicit; subsequent hidden changes do not rewrite belief.
        if p["visibility"] == "player":
            learn(
                state,
                "player",
                p["id"],
                p["text"],
                "certain",
                eid,
                "observation",
            )
            journal(state, eid, "You learn: " + p["text"])
    elif kind == "place":
        s["places"][p["id"]] = {
            k: deepcopy(p[k]) for k in ("name", "description", "visible")
        }
    elif kind == "npc":
        require(
            p["id"] not in state["characters"]
            and p["id"] not in state["npcs"]
            and p["id"] not in ("player", "gm"),
            "NPC identity already exists/reserved",
        )
        state["npcs"][p["id"]] = dict(name=p["name"], knowledge={})
        s["profiles"][p["id"]] = dict(
            alias=p["alias"],
            location=p["location"],
            introduced=p["introduced"],
        )
    elif kind == "route":
        s["routes"][p["id"]] = {
            k: deepcopy(p[k])
            for k in ("origin", "destination", "seconds", "visible")
        }
    elif kind == "learn":
        require(
            p["source_kind"] in ("observation", "testimony", "record"),
            "Use communication for modeled channels",
        )
        if p["source_actor"] is not None:
            source = knowledge(state, p["source_actor"])
            require(
                p["source_kind"] == "testimony"
                and p["fact"] in source
                and source[p["fact"]]["belief"] == p["belief"]
                and source[p["fact"]]["certainty"] == p["certainty"],
                "Testimony must preserve the source belief",
            )
        learn(
            state,
            p["target"],
            p["fact"],
            p["belief"],
            p["certainty"],
            eid,
            p["source_kind"],
            p["source_actor"],
            p["source_label"],
        )
        if p["target"] == "player":
            journal(state, eid, "You learn a claim: " + p["belief"])
    elif kind == "communicate":
        unique(p["recipients"])
        unique(p["facts"])
        boolean(p["available"])
        require(p["available"], "Channel unavailable")
        require(
            p["channel"] in ("speech", "radio", "courier"),
            "Unsupported communication channel",
        )
        integer(p["delay"])
        require(
            p["facts"]
            and p["recipients"]
            and p["sender"] not in p["recipients"],
            "Nonempty recipients/facts required",
        )
        if p["channel"] in ("speech", "radio"):
            require(p["delay"] == 0, "Speech/radio delivery must be immediate")
        else:
            require(p["delay"] > 0, "Courier requires explicit travel time")
        own = knowledge(state, p["sender"])
        require(can_receive(state, p["sender"]), "Sender cannot communicate")
        for target in p["recipients"]:
            knowledge(state, target)
            if p["channel"] in ("speech", "radio"):
                require(can_receive(state, target), "Recipient cannot receive")
            if p["channel"] == "speech":
                require(
                    location(state, p["sender"]) is not None
                    and location(state, p["sender"])
                    == location(state, target),
                    "Speech requires co-location",
                )
        claims = {}
        for fact in p["facts"]:
            require(fact in own, "Sender does not know this fact")
            claims[fact] = {
                k: own[fact][k] for k in ("belief", "certainty", "source")
            }
        mid = "m-" + ref(state, "message", eid)
        s["messages"][mid] = dict(
            sender=p["sender"],
            recipients=list(p["recipients"]),
            channel=p["channel"],
            sent_at=state["clock"],
            arrive_at=state["clock"] + p["delay"],
            delivered_at=None,
            claims=claims,
        )
        advance_due(state, state["clock"], state["clock"])
        return dict(message=mid, arrive_at=s["messages"][mid]["arrive_at"])
    elif kind == "meet":
        require(
            location(state, p["npc"]) == location(state, "player"),
            "NPC not present",
        )
        s["profiles"][p["npc"]]["introduced"] = True
        journal(
            state, eid, "You meet " + s["profiles"][p["npc"]]["alias"] + "."
        )
    elif kind == "relocate":
        require(
            p["npc"] in s["profiles"] and p["location"] in s["places"],
            "Unknown NPC/place",
        )
        s["profiles"][p["npc"]]["location"] = p["location"]
    elif kind == "dialogue":
        from .views import context, render_dialogue

        require(
            p["context_revision"] == state["revision"],
            "Stale dialogue context",
        )
        boolean(p["available"])
        require(
            p["available"] and p["channel"] in ("speech", "radio"),
            "Dialogue channel unavailable",
        )
        require(
            can_receive(state, p["npc"]) and can_receive(state, "player"),
            "Participant cannot converse",
        )
        if p["channel"] == "speech":
            require(
                location(state, p["npc"]) == location(state, "player"),
                "Speaker not present",
            )
        require(
            s["profiles"][p["npc"]]["introduced"],
            "Introduce the speaker before conversation",
        )
        view = context(state, "npc", p["npc"], checked=True)
        response = render_dialogue(view, p["references"])
        by_ref = {
            ref(state, "fact", fact): fact
            for fact in knowledge(state, p["npc"])
        }
        for opaque in p["references"]:
            fact = by_ref[opaque]
            claim = knowledge(state, p["npc"])[fact]
            learn(
                state,
                "player",
                fact,
                claim["belief"],
                claim["certainty"],
                eid,
                p["channel"],
                p["npc"],
            )
        journal(state, eid, response["text"])
        return response
    elif kind == "relationship":
        state["relationships"][p["id"]] = {
            k: p[k] for k in ("subject", "object", "attitude")
        }
        s["relations"][p["id"]] = p["visible"]
    elif kind == "situation":
        s["situations"][p["id"]] = {
            k: deepcopy(p[k])
            for k in (
                "title",
                "location",
                "description",
                "opportunities",
                "stakes",
                "visible",
            )
        }
        s["situations"][p["id"]]["status"] = "open"
    elif kind == "ignore":
        require(
            p["situation"] in s["situations"]
            and s["situations"][p["situation"]]["visible"],
            "Unknown player situation",
        )
        string(p["reason"])
        s["situations"][p["situation"]]["status"] = "ignored"
        journal(state, eid, "You leave this situation behind: " + p["reason"])
    elif kind == "resolve":
        require(p["situation"] in s["situations"], "Unknown situation")
        string(p["outcome"])
        s["situations"][p["situation"]]["status"] = "resolved"
        if s["situations"][p["situation"]]["visible"]:
            journal(state, eid, p["outcome"])
    elif kind in ("decision", "continuity"):
        string(p["text"])
        if kind == "decision":
            state["next_decision"] = p["text"]
        else:
            state["gm"]["continuity"] = p["text"]
    elif kind == "front":
        require(
            p["id"] not in s["fronts"],
            "Front already exists; preserve its history",
        )
        s["fronts"][p["id"]] = {
            k: deepcopy(p[k])
            for k in (
                "name",
                "faction",
                "intent",
                "location",
                "interval",
                "next_at",
                "steps",
            )
        }
        s["fronts"][p["id"]]["cursor"] = 0
        s["fronts"][p["id"]]["paused"] = False
    elif kind == "front-control":
        require(p["id"] in s["fronts"], "Unknown front")
        boolean(p["paused"])
        integer(p["next_at"])
        string(p["reason"])
        s["fronts"][p["id"]].update(paused=p["paused"], next_at=p["next_at"])
    elif kind == "travel":
        require(p["route"] in s["routes"], "Unknown route")
        route = s["routes"][p["route"]]
        require(
            location(state, "player") == route["origin"],
            "Route starts elsewhere",
        )
        string(p["reason"])
        s["player"]["location"] = None
        play.tick(state, route["seconds"])
        s["player"]["location"] = route["destination"]
        if route["destination"] not in s["player"]["visited"]:
            s["player"]["visited"].append(route["destination"])
        state["next_decision"] = (
            "What do you do in "
            + s["places"][route["destination"]]["name"]
            + "?"
        )
        journal(
            state,
            eid,
            "You travel to "
            + s["places"][route["destination"]]["name"]
            + ". "
            + p["reason"],
        )
    elif kind == "advance":
        integer(p["seconds"], 1)
        string(p["reason"])
        play.tick(state, p["seconds"])
        journal(state, eid, p["reason"])
    elif kind == "import-notes":
        require(p["id"] not in s["imports"], "Import already exists")
        string(p["title"])
        string(p["text"])
        s["imports"][p["id"]] = dict(
            title=p["title"],
            text=p["text"],
            sha256=hashlib.sha256(p["text"].encode()).hexdigest(),
            trust="untrusted",
        )
    return dict(action=kind)


def transition(state, command_id, req):
    validate(state)
    string(command_id)
    validate_request(req)
    old = state["commands"].get(command_id)
    if old:
        require(
            exact_equal(old["request"], req),
            "Command ID reused with different inputs",
        )
        return deepcopy(state), deepcopy(old["result"])
    require(
        req["expected_revision"] == state["revision"]
        and req["at"] == state["clock"],
        "Stale revision/clock",
    )
    require(
        state["schema_version"] in (3, 4, 5),
        "Story requires the legal ground foundation",
    )
    require(
        state["schema_version"] in (4, 5)
        or req["payload"]["type"] == "enable",
        "Explicit story activation required",
    )
    require(
        not state["ground"]["combat"],
        "Resolve ground turns before story mutations",
    )
    updated = deepcopy(state)
    require(
        not state.get("space", {}).get("combat", {}).get("active"),
        "Resolve ship turns before story mutations",
    )
    eid = "story-" + ref(state, "command", command_id)
    if state["schema_version"] == 5 and req["payload"]["type"] == "travel":
        require(
            state["space"]["aboard"] is None,
            "Use space disembark before a ground story route",
        )
        route = state["story"]["routes"].get(req["payload"]["route"])
        require(route is not None, "Unknown route")
        require(
            state["space"]["locations"][route["origin"]]
            == state["space"]["locations"][route["destination"]],
            "Ordinary story routes cannot cross star systems",
        )
    result = apply(updated, req["payload"], eid)
    if updated["schema_version"] == 5 and req["payload"]["type"] == "place":
        updated["space"]["locations"][req["payload"]["id"]] = state["space"][
            "locations"
        ][state["story"]["player"]["location"]]
    updated["revision"] += 1
    receipt = dict(
        command_id=command_id,
        revision=updated["revision"],
        status="applied",
        action=req["payload"]["type"],
        result=result,
    )
    updated["commands"][command_id] = dict(
        request=deepcopy(req), result=deepcopy(receipt)
    )
    validate(updated)
    return updated, receipt


def execute(root, command_id, req, fault=lambda point: None):
    from .views import derived_files

    root = Path(root)
    state = storage.load(root)
    updated, result = transition(state, command_id, req)
    if updated != state:
        target = storage.inventory(root)
        target["game-state.json"] = storage.encode(updated)
        target.update(derived_files(updated))
        storage.commit(root, target, state["revision"], fault)
    return result
