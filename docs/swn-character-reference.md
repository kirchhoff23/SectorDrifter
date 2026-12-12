# SWN Revised Free Edition: character reference

Original engineering reference for supported human character choices. Sources:
Kevin Crawford, *Stars Without Number: Revised Edition, Free Edition* (2017),
printed pp.4–25, 32–43, 56–57, 61, 64–70. PDF page = printed page +4.
Mechanical rows and their exact provenance are in scripts/swn/character-data.json.
The source PDF and artwork are not distributed. This is not official material.

## Create a character

Use the SWN entry point, never the upstream D&D character wizard. Run `options`
for the supported catalog and `draft` for an editable, legal convenience proposal.
The proposal uses the ordinary array procedure, not a reproduction of the
book's separate random quick-generator tables. An assistant can explain options
from this document and the catalog, edit the draft with the player, and submit
the same specification used for explicit-choice creation. The runtime never
requires the PDF, network, external rule index or an LLM to calculate a sheet.

1. Assign 14,12,11,10,9,7 to Strength/Dexterity/Constitution/Intelligence/Wisdom/
   Charisma, or supply six ordered triples of d6 results. A rolled character can
   replace one score with 14. Scores 3, 4–7, 8–13, 14–17, 18 give modifiers
   -2, -1, 0, +1, +2 respectively. Growth cannot exceed 18 (pp.4,6,9).
2. Select a background. Its free skill is followed by two Learning selections
   (excluding Any Skill entries), its listed Quick pair, or up to three explicit
   Growth/Learning rolls. Any Combat resolves to Punch/Shoot/Stab; Any Skill
   resolves to a mundane skill. Growth allocates one point to any attribute or
   two to the listed physical/mental group. Each repeat raises a skill from
   untrained to 0, then to 1; further mandatory mundane grants require an explicit
   replacement still below 1. No starting skill exceeds 1 (pp.4,7–15).
3. Choose Expert, Warrior, Psychic, or two different partial classes under
   Adventurer. Every character gets one unrestricted focus level. Expert/Partial
   Expert adds a background-related noncombat focus; Warrior/Partial Warrior adds
   a background-related combat focus. The specification records the GM's explicit
   background-fit decision. Foci may reach level 2; only Specialist repeats for
   different skills. Ambiguous combat classifications remain declared GM choices
   rather than a universal published classification (pp.4,16–23).
4. Choose one mundane hobby skill that is still below 1. A Psychic chooses two
   discipline grants; Partial Psychic chooses one and remains restricted to that
   discipline. A psychic skill reaching 1 grants a free technique of level 1.
   The record includes all possessed disciplines' core abilities by rank; power
   activation is outside Phase 2 (pp.4,8,17–18,32–43).
5. Supply one d6 for HP. Add Constitution modifier and the Warrior/Partial Warrior
   +2, with a minimum of 1. Die Hard contributes another +2 per level. Base attack
   bonus is 1 for Warrior/Partial Warrior at level 1, otherwise 0. Physical,
   Evasion and Mental saves start at 15 minus the better modifier in Str/Con,
   Dex/Int and Wis/Cha respectively (pp.5,17–18,21,24).
6. Choose one of ten equipment packages, or provide two d6 for starting credits
   (sum ×100) and an explicit shopping list. Packages replace the starting credit
   roll. Select a name, goal and homeworld before initialization (pp.24–25).

## Background choices

All twenty listed backgrounds are supported: Barbarian, Clergy, Courtesan,
Criminal, Dilettante, Entertainer, Merchant, Noble, Official, Peasant, Physician,
Pilot, Politician, Scholar, Soldier, Spacer, Technician, Thug, Vagabond and Worker.
The catalog exposes their precise free, Quick, Learning and Growth entries with
page references. These labels describe former work, not class requirements.
Custom backgrounds and substituting a specific profession for Work require a
future explicit GM-ruling representation and are currently rejected.

## Class features and derived values

Expert gains an additional noncombat skill point on each level advance. The
once-per-scene failed-check reroll is recorded as a class feature, with its
execution deferred to Phase 3. Warrior has full level attack bonus, +2 HP per
level and a once-per-scene hit/miss intervention whose execution is deferred.
Adventurers retain the listed partial benefits: Partial Expert's focus/point,
Partial Warrior's HP/focus and extra attack bonuses at levels 1 and 5, and/or
Partial Psychic's single discipline. They do not inherit full Expert rerolls or
full Warrior combat luck (pp.17–18,56–57).

Maximum Effort is at least 1 for psychic characters: 1 + highest psychic skill +
the better Wisdom/Constitution modifier. Psychic Training adds 1; Metapsionics
adds further points at ranks 1 and 3. System Strain capacity is Constitution.
These are sheet values, not power spending/recovery implementations (pp.17–18,
22,32,34,57).

## Supported foci

All listed foci below have two levels. The catalog records their bonus-skill
choices; a bonus skill is granted only for the first focus level. Phase 2 applies
the acquisition grant and any permanent sheet bonus. Situational effects and
special rolls described here are reference-only until their later phase.

| Focus | Meaning of the specialization | Source |
| --- | --- | --- |
| Alert | Awareness and initiative advantages; Notice grant | 20 |
| Armsman | Melee/thrown specialization; Stab grant and applicable sheet damage bonus | 20 |
| Assassin | Concealment and sudden attack specialization; Sneak grant | 20 |
| Authority | Influence over willing followers and requests; Lead grant | 20 |
| Close Combatant | Close-range weapon handling and protection from Shock; combat skill grant | 20 |
| Connected | Useful local contacts and favors; Connect grant | 20 |
| Die Hard | +2 maximum HP per level, retroactive; survival benefits require later execution | 21 |
| Diplomat | Languages and negotiation reliability; Talk grant | 21 |
| Gunslinger | Ranged handling and skill-based damage bonus; Shoot grant | 21 |
| Hacker | Reliable intrusion checks; Program grant | 21 |
| Healer | Emergency aid and stronger healing; Heal grant | 21 |
| Henchkeeper | Finding and retaining assistants; Lead grant | 21 |
| Ironhide | Innate base AC 15 + half level rounded up; does not add to armor | 22 |
| Psychic Training | Psychic-only discipline grant, +1 Effort; level 2 adds restricted advancement credits retroactively | 22 |
| Savage Fray | Melee crowd-fighting specialization; Stab grant | 22 |
| Shocking Assault | Enhanced Shock opportunities; Punch or Stab grant | 22 |
| Sniper | Prepared execution shots; Shoot grant | 22 |
| Specialist | Reliability in a selected mundane noncombat skill; repeatable for different skills | 22 |
| Star Captain | Lead grant; schema5 adds sourced CP, temporary hull points and once-per-engagement Instant crisis resolution; see space contract | 22 |
| Starfarer | Pilot grant; schema5 adds safe drill checks, doubled Pilot, effective drive and reduced transit time; see space contract | 22 |
| Tinker | Modification/maintenance specialization; Fix grant; engineering execution is deferred | 23 |
| Unarmed Combatant | Improved unarmed attack statistics; Punch grant | 23 |
| Wanderer | Travel, language and transport expertise; Survive grant | 23 |

Unique Gift, Wild Psychic Talent and alien/VI origin foci are not implemented;
unsupported selections fail explicitly. True AI is outside Free Edition scope.
Background-related bonus-focus suitability and ambiguous categories need GM
adjudication recorded in the request, never silently inferred from a class.

## Psychic acquisition choices

Core discipline families: Biopsionics (repair/alter living bodies), Metapsionics
(sense/shape psychic forces), Precognition (possible futures), Telekinesis
(physical force), Telepathy (mental contact), Teleportation (relocation).
Choosing a discipline grants its core ability at the acquired rank. At rank 1
or each later rank, select a supported additional technique at or below that rank.
Acquisition is implemented; using any core power/technique is not (pp.17,32–43,57).

| Level-1 technique | Selection purpose | Page |
| --- | --- | --- |
| Mastered Succor | Reduce the core healing ability's Effort burden | 32 |
| Organic Purification Protocols | Expand healing toward toxins and disease | 32 |
| Remote Repair | Extend touch-range biopsionic abilities | 32 |
| Cloak Powers | Conceal psychic use from metapsionic detection | 34 |
| Mindtracing | Trace psychic use to its source | 34 |
| Synthetic Adaptation | Apply compatible powers to intelligent machines; requires Fix-0 or Program-0 | 34 |
| Intuitive Response | Precognitive initiative preparation | 36 |
| Sense the Need | Anticipate useful carried equipment | 37 |
| Terminal Reflection | Warning of impending unexpected danger | 37 |
| Kinetic Transversal | Traverse unusual physical surfaces | 38 |
| Pressure Field | Maintain protective environmental conditions | 38 |
| Telekinetic Armory | Shape weapons and protection from force | 38 |
| Facile Mind | Improve efficiency of mental contact | 40 |
| Transmit Thought | Send through an established mental contact | 41 |
| Proficient Apportation | Improve basic teleportation efficiency | 42 |
| Spatial Awareness | Sense nearby physical surroundings | 42 |

Higher-rank acquisition entries and minimum ranks are exposed by `options`.
Flawless Mastery and Impervious Pavis of Will require additional persistent
choices and are explicitly unsupported. Other technique effects are deferred.

## Equipment and encumbrance

The supported catalog covers all ten starter packages and a defined subset of
ordinary personal weapons, armor and supplies; unknown equipment is rejected.
Prices are integer baseline credits. Market overrides, selling, vehicles,
cybernetics, powered armor and arbitrary custom gear are not implemented.
Package item counts are explicit; nothing is inferred from a label alone.

Inventory locations are Readied and Stowed. Normal capacity is floor(Strength/2)
Readied encumbrance and Strength Stowed. Worn armor/backpacks count as Readied;
only one armor and one shield may be active. A readied item is accessible without
unpacking; a stowed item needs an action in later gameplay. Three hash-marked
supplies can be bundled as one encumbrance, while six Type A cells use the p.61
specific example. Bundles are stowed and must be opened before access (pp.61,70).

Implementation policy for mixed excess: a shared burden tier has room for two
extra Readied or four extra Stowed items; combining excess uses that same budget.
Up to one tier yields light load (7m), two yields heavy load (5m); normal movement
is 10m. Larger loads are rejected. This mixed-load allocation is an explicit
interpretation of the p.61 trade-off, not an additional quoted rule.

Armor sets base AC, Dexterity modifies it, and multiple armors do not combine.
Ironhide competes with armor rather than adding to it. A shield supplies its
listed base AC or +1 to an already sufficient base. Weapon sheet hit bonuses
use base attack + trained skill (or -2 untrained) + applicable attribute; ranged
energy weapons add +1. Sheet damage uses listed dice/flat bonus and attribute,
plus applicable Armsman/Gunslinger bonuses. Actual hit, Shock and damage
resolution remain Phase 3 (pp.5,25,64–68).

## Advancement

Levels 1–10 require total XP 0,3,6,12,18,27,39,54,72,93. XP awards are explicit;
advance one level per command once the threshold is met. Supply one HP die for
each new level. Apply Constitution to each, with a per-die minimum of 1, plus
per-level Warrior/Die Hard bonuses. Keep the higher of the new total and previous
maximum +1. Recalculate attack/saves and all derived values (pp.56–57).

Each advance adds 3 general skill points, except a psychic path reserves one of
those 3 for psychic improvement/techniques. Expert paths add one further point
restricted to mundane noncombat skills. Reserved pools persist. Training records
must name the learning opportunity or end-of-level improvement; the engine does
not invent a teacher or advance campaign time automatically.

Skill ranks 0–4 cost 1,2,3,4,5 points and normally need character levels
1,1,3,6,9. Ranks are bought sequentially. Psychic improvement grants a technique
at rank 1+ immediately. Additional techniques cost their minimum skill rank.
Partial Psychics can only improve their selected discipline. Attribute increases
cost 1,2,3,4,5 points, need levels 1,1,3,6,9 and cannot raise a score above 18.
General points pay for attributes; restricted Expert/psychic points cannot.

At levels 2,5,7,10 choose one focus level. A newly acquired focus's skill grant
counts as three skill points toward that skill and may exceed the normal level
gate; leftover credit remains earmarked. Second focus levels do not repeat
first-level skill grants. If the granted skill is already rank 4, supply an
explicit redirect to another eligible skill. No spending operation partially
mutates a character or campaign on failure (p.57).
