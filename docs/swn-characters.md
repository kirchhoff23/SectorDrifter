# Experimental SWN Phase 2 character workflow

Phase 2 adds human character construction, baseline equipment and advancement.
Read [the standalone character reference](swn-character-reference.md) before
making choices. Phase 1's ordinary check and recoverable save contracts still
apply. For actor-bound combat, recovery and supported conditional focus/psionic
execution, explicitly activate schema3 and follow [ground play](swn-ground-play.md).
The acquisition catalog alone does not imply execution of every technique.

## Setup and assisted creation

All operations use `python scripts/swn_campaign.py OPERATION CAMPAIGN`.
The campaign argument is syntactically required even for read-only discovery;
those operations do not create a directory.

```sh
python scripts/swn_campaign.py options unused
python scripts/swn_campaign.py draft unused
```

`options` exposes the catalog, page references and unsupported choices. `draft`
returns an editable legal default; pass --input with JSON keyword arguments
`name`, `class_id`, `background_id`, `partials` to customize that proposal.
The checked-in templates/swn-character-spec.json demonstrates a synthetic Expert.
Quick defaults, assisted edits and explicit specifications use exactly the same
validator. They are convenience paths, not different rule systems.

To start, prepare a JSON object with campaign_id, name, date, character (portable
lowercase ASCII ID), and spec (the full character specification). Then run:

```sh
python scripts/swn_campaign.py start CAMPAIGN --input start.json
python scripts/swn_campaign.py inspect CAMPAIGN
python scripts/swn_campaign.py sheet CAMPAIGN --input selection.json
```

selection.json contains `{"character":"pc"}`. `sheet` returns derived Markdown
as a JSON string; this does not mutate canonical state. Initialization validates
all nested selections before creating a loadable campaign. No PDF is required
at runtime; no data is fetched from the internet. Storage-only schema-1 campaigns
remain readable and do not become legal characters by being opened here.
New character campaigns use mechanics schema 2; SaveSet storage stays schema 2.
There is no silent schema upgrade, D&D conversion or real-campaign migration.

## Specification shape

Required fields: name, goal, homeworld, class, partials, attributes, background,
foci, psychic_skills, techniques, hobby, replacements, hp_die, equipment.

- class: expert, warrior, psychic or adventurer. Adventurer partials contains two
  different entries from expert/warrior/psychic; other classes use [].
- attributes: `{"method":"array","values":{"str":12,"dex":11,"con":14,
  "int":10,"wis":9,"cha":7}}`, or `{"method":"rolled","dice":[six triples],
  "replace":null}`; replace can name one attribute to set to 14.
- background: id, method (quick/choose/roll), free, choices, rolls. Quick/choose
  supplies two chosen skills and no rolls. Roll supplies no choices and up to
  three `{table,die,choice}` entries; table is growth/learning. Growth attribute
  results use an allocation object such as `{"int":1,"wis":1}`.
- foci: ordered grants: general, then Expert bonus if any, then Warrior bonus if
  any. Each is `{id,skill,background_approved}`. Set skill=null for a focus with no
  bonus skill. background_approved is the caller's explicit GM fit adjudication
  for restricted class grants, not an engine assertion about the story.
- psychic_skills: two grants for Psychic, one for Partial Psychic, otherwise [].
  techniques: one ID for each discipline reaching rank 1, in catalog discipline
  order (Biopsionics, Metapsionics, Precognition, Telekinesis, Telepathy,
  Teleportation). Hobby is mundane and must be below rank 1 before that grant.
- replacements: explicit mundane replacement skills, consumed in order when a
  mandatory grant would otherwise exceed starting rank 1; unused values fail.
- hp_die: integer 1–6. equipment: package ID with empty credit_dice/purchases, or
  package=null with two explicit credit dice and a list of purchases. Each
  inventory entry has item, quantity, location (readied/stowed) and bundled.

## Revisioned changes

Use `character CAMPAIGN --id COMMAND_ID --input request.json`. Required request:

```json
{
  "expected_revision": 0,
  "at": 1,
  "character": "pc",
  "operation": "update",
  "payload": {
    "type": "buy",
    "entry": {
      "item": "laser-pistol",
      "quantity": 1,
      "location": "stowed",
      "bundled": false
    }
  }
}
```

operation=create accepts a complete specification to add another character.
operation=update accepts these payloads:

| type | Other exact fields |
| --- | --- |
| xp | amount (nonnegative integer award) |
| buy | entry (supported catalog item and inventory fields) |
| move | index (zero based), location, bundled |
| advance | hp_dice (one d6 per new level), focus (grant object or null; optional redirect only for a newly granted rank-4 skill), techniques (new free choices) |
| skill | skill, technique (ID or null), training (explicit rationale) |
| attribute | attribute, training |
| technique | technique, training |

Advances are sequential and require XP. Skill/attribute improvements consume
eligible point pools and enforce rank/level limits. Cached focus skill credit is
applied before spending more points. Character receipt replay validates the
entire nested result on load. Retry the identical ID/request after an uncertain
write; it returns its original result without spending again. Changed payloads,
stale revisions, invalid purchases, excessive load and illegal choices fail
before activation. Supported updates write a derived characters/ID.md in the
same canonical transaction. The canonical structured record remains the source.

All Phase 1 checkpoint/recovery/ZIP operations cover schema-2 characters and
their derived files. A deliberate checkpoint rollback also rewinds receipts.
See [save/recovery instructions](swn-foundation.md).

## Coverage limits

All main classes, three partial pairs, twenty backgrounds, 23 named foci and ten
starter packages are supported. The catalog defines the actual equipment and
technique subset. GM-defined foci, Wild Psychic Talent, alien/VI origins,
Flawless Mastery, Impervious Pavis of Will, level 11+, custom markets/selling,
cybernetics, powered armor and arbitrary equipment are explicitly unsupported.
Conditional focus/technique execution and actual attack resolution are outside
Phase 2. A rank-4 focus skill grant requires an explicit eligible redirect.
These are coverage limits, not permission to invent a replacement rule.
