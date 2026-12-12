"""Reproducible sector/world generation; geometry policy is explicit."""

import hashlib
from copy import deepcopy

from .characters import require
from .ships import DATA, reference
from .state import fields, integer, string

ATMOS = {
    2: "corrosive",
    3: "inert",
    4: "airless-or-thin",
    5: "breathable",
    6: "breathable",
    7: "breathable",
    8: "breathable",
    9: "breathable",
    10: "dense",
    11: "invasive",
    12: "corrosive-invasive",
}
TEMP = {
    2: "frozen",
    3: "cold",
    4: "variable-cold",
    5: "variable-cold",
    6: "temperate",
    7: "temperate",
    8: "temperate",
    9: "variable-warm",
    10: "variable-warm",
    11: "warm",
    12: "burning",
}
BIO = {
    2: "remnant",
    3: "microbial",
    4: "none",
    5: "none",
    6: "human-miscible",
    7: "human-miscible",
    8: "human-miscible",
    9: "immiscible",
    10: "immiscible",
    11: "hybrid",
    12: "engineered",
}
POP = {
    2: "failed",
    3: "outpost",
    4: "under-million",
    5: "under-million",
    6: "millions",
    7: "millions",
    8: "millions",
    9: "hundred-millions",
    10: "hundred-millions",
    11: "billions",
    12: "alien",
}
POP_VALUE = {
    "failed": 0,
    "outpost": 1000,
    "under-million": 100000,
    "millions": 5000000,
    "hundred-millions": 500000000,
    "billions": 5000000000,
    "alien": 0,
}
TECH = {2: 0, 3: 1, 4: 2, 5: 2, 6: 4, 7: 4, 8: 4, 9: 3, 10: 3, 11: 4, 12: 5}


class SeedDice:
    """Version1 SHA256-counter/rejection sampler, independent of Python random."""

    def __init__(self, seed):
        string(seed)
        require(len(seed) <= 256, "Seed too long")
        self.seed = seed
        self.counter = 0

    def die(self, sides):
        limit = (1 << 256) // sides * sides
        while True:
            value = int.from_bytes(
                hashlib.sha256(
                    (self.seed + ":" + str(self.counter)).encode()
                ).digest(),
                "big",
            )
            self.counter += 1
            if value < limit:
                return value % sides + 1


def distance(a, b):
    dq = a["q"] - b["q"]
    dr = a["r"] - b["r"]
    return (abs(dq) + abs(dr) + abs(dq + dr)) // 2


def world(seed, q, r):
    rng = SeedDice(seed)
    rolls = {
        key: [rng.die(6), rng.die(6)]
        for key in (
            "atmosphere",
            "temperature",
            "biosphere",
            "population",
            "tech",
        )
    }
    a, t, b, p, tl = [sum(rolls[key]) for key in rolls]
    tags = [rng.die(100), rng.die(100)]
    while tags[1] == tags[0]:
        tags[1] = rng.die(100)
    return dict(
        name=f"System {q+1:02}{r+1:02}",
        q=q,
        r=r,
        atmosphere=ATMOS[a],
        temperature=TEMP[t],
        biosphere=BIO[b],
        population_band=POP[p],
        population=POP_VALUE[POP[p]],
        tech_level=TECH[tl],
        tech_specialty=tl == 11,
        tags=tags,
        shipyard=TECH[tl] >= 4 and POP_VALUE[POP[p]] >= 500000,
        known_fields=[],
        seed=seed,
        rolls=rolls,
        source=reference(130),
    )


def generate(seed, count=None):
    rng = SeedDice(seed)
    amount = 20 + rng.die(10) if count is None else count
    integer(amount, 1)
    require(amount <= 80, "Sector exceeds8x10 full axial cells")
    positions = []
    while len(positions) < amount:
        desired = (rng.die(8) - 1, rng.die(10) - 1)
        if desired in positions:
            empty = [
                (q, r)
                for q in range(8)
                for r in range(10)
                if (q, r) not in positions
            ]
            desired = min(
                empty,
                key=lambda p: (
                    distance(
                        dict(q=p[0], r=p[1]), dict(q=desired[0], r=desired[1])
                    ),
                    min(p[0], 7 - p[0], p[1], 9 - p[1]),
                    p,
                ),
            )
        if (
            positions
            and min(
                distance(dict(q=desired[0], r=desired[1]), dict(q=q, r=r))
                for q, r in positions
            )
            > 3
        ):
            candidates = [
                (q, r)
                for q in range(8)
                for r in range(10)
                if (q, r) not in positions
                and min(
                    distance(dict(q=q, r=r), dict(q=a, r=b))
                    for a, b in positions
                )
                <= 3
            ]
            desired = min(
                candidates,
                key=lambda p: (
                    distance(
                        dict(q=p[0], r=p[1]), dict(q=desired[0], r=desired[1])
                    ),
                    p,
                ),
            )
        positions.append(desired)
    worlds = {
        f"w-{q+1:02}{r+1:02}": world(seed + ":" + str(index), q, r)
        for index, (q, r) in enumerate(positions)
    }
    links = sorted(
        [
            sorted([a, b])
            for a in worlds
            for b in worlds
            if a < b and distance(worlds[a], worlds[b]) <= 3
        ]
    )
    return dict(
        seed=seed,
        algorithm="sha256-counter-v1/axial-8x10/nearest-free-connected",
        worlds=worlds,
        links=links,
    )


def validate_world(value):
    fields(
        value,
        "name q r atmosphere temperature biosphere population_band population tech_level tech_specialty tags shipyard known_fields seed rolls source",
    )
    string(value["name"])
    integer(value["q"])
    integer(value["r"])
    require(value["q"] < 8 and value["r"] < 10, "World outside sector")
    for key, table in (
        ("atmosphere", ATMOS),
        ("temperature", TEMP),
        ("biosphere", BIO),
        ("population_band", POP),
    ):
        require(value[key] in table.values(), "Unknown world property")
    integer(value["population"])
    integer(value["tech_level"])
    require(
        value["tech_level"] <= 5
        and type(value["tech_specialty"]) is bool
        and type(value["shipyard"]) is bool,
        "Invalid tech/infrastructure",
    )
    require(
        type(value["tags"]) is list
        and len(value["tags"]) == 2
        and len(set(value["tags"])) == 2
        and all(type(n) is int and 1 <= n <= 100 for n in value["tags"]),
        "Two distinct tag rolls required",
    )
    permitted = {
        "name",
        "coordinates",
        "atmosphere",
        "temperature",
        "biosphere",
        "population",
        "tech_level",
        "tags",
    }
    require(
        type(value["known_fields"]) is list
        and len(set(value["known_fields"])) == len(value["known_fields"])
        and set(value["known_fields"]) <= permitted,
        "Invalid world disclosure",
    )
    string(value["seed"])
    fields(value["rolls"], "atmosphere temperature biosphere population tech")
    for row in value["rolls"].values():
        require(
            type(row) is list
            and len(row) == 2
            and all(type(d) is int and 1 <= d <= 6 for d in row),
            "Invalid world roll trace",
        )
    require(value["source"] == reference(130), "Wrong world generation source")


def public(worlds):
    result = {}
    for key, value in worlds.items():
        if not value["known_fields"]:
            continue
        row = {}
        for field in value["known_fields"]:
            if field == "coordinates":
                row[field] = [value["q"], value["r"]]
            elif field == "tags":
                row[field] = [
                    DATA["world_tags"][n - 1]["name"] for n in value["tags"]
                ]
            else:
                row[field] = deepcopy(value[field])
        result[key] = row
    return result
