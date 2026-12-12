# SWN personal ground play

Engineering milestone, Revised Free Edition only. Use this adapter for schema3.
These ground commands also remain available after explicit story/space activation
into schema4/5. Resolve active ship turns before ground mutations; see the
[space contract](swn-space.md) for ship timing/resources and its separate limits.
The fantasy/SRD skills and analytics do not implement SWN. No source PDF,
internet service or third-party Python library is needed at runtime. Phase4
dialogue, knowledge filtering and sandbox intelligence remain outside this slice.

## Activation and commands

Start a legal schema2 campaign and add party members with `character` before
activation; see [characters](swn-characters.md). Then execute:

```sh
python scripts/swn_campaign.py ground CAMPAIGN --id enable --input enable.json
python scripts/swn_campaign.py inspect CAMPAIGN
```

Every ground request uses explicit current revision and clock:

```json
{
  "expected_revision": 0,
  "at": 0,
  "actor": "pc",
  "operation": "ground",
  "payload": {"type": "enable"}
}
```

`enable` explicitly changes mechanics schema2→3 for replay-valid characters with
positive HP. SaveSet storage stays schema2; ruleset stays `swn-revised-free`,
version `revised-free-2017`. There is no D&D conversion or silent upgrade.
Schemas1/2 retain their existing adapters. After activation use `ground`, including
its `character` action for out-of-combat progression/purchases.

Success is JSON: command_id, revision, status=applied, action, result,
rule_reference (edition, printed/PDF page and source hash). Present the explicit
dice, modifiers, target, result and consequent status from `inspect` to the
player. A failed check is a failure; the GM describes its consequence. Do not
invent advantage, critical hits, automatic partial success or an automatic plot.
No attack accepts an arbitrary caller-supplied damage amount.

Retry the **identical request and command ID**, including after resume. The old
receipt returns before revision/turn/resource checks. Changed inputs under an
existing ID fail. Rejections preserve canonical bytes. A new ID is a new intent,
subject to action/use limits. Only `wait`, full-round advancement and `rest`
advance clock. Exploration action time is explicitly advanced by the GM.
Repeated stabilization on the same target requires six elapsed seconds.

All fields below are required, plus `type`; unknown fields fail. IDs are portable
lowercase identifiers. Dice are explicit lists, unused lists are empty, flags are
JSON booleans, unused miss_die/save_die are null.

| type | Other fields |
| --- | --- |
| enable / finish / end_turn / defend / withdraw | none |
| scene | npcs, distances, engaged, initiative, tie_order, surprised |
| check | skill, attribute, target, purpose, dice, replacements, reroll, reroll_replacements |
| opposed | opponent, own, other, tie_winner; own/other are complete check payloads |
| aid | target, skill, method, check; method is GM-approved assistance, check is a full check payload |
| attack | target, weapon, die, damage_dice, burst, cover, prepared, luck, defender_luck, nonlethal, miss_die |
| reload / wield | weapon; wield selects Savage Fray's held weapon |
| move | meters, distances, engaged, terrain, second_move |
| gear | index, location, bundled |
| save | category (physical/evasion/mental), die, psychic |
| stabilize | target, tools (none/medkit/lazarus), dice, replacements, reroll, reroll_replacements |
| wait | seconds; outside combat |
| rest | actors, days, adequate, care, physical_dice, extra_weeks |
| power | ability, target, dice, options |
| character | action; Phase2 update action, outside combat while healthy |

Check purpose: general/negotiation/hacking/execution/healing; attribute:
str/dex/con/int/wis/cha. Actual record skills/attributes and entitlement select
the dice. Supported exceptions: Specialist1/2, Healer, Hacker, Sniper, Diplomat's
one-time replacement of original1s, full Expert's once-per-scene failed-check
reroll (better total). Partial Expert has no reroll. Compatible exceptions compose;
replacement precedes dropping low dice. Aid is at most +1 to one next check of
the named skill; multiple helpers do not stack. The GM must use the same task
difficulty for the helper. Opposed checks use NPC role skills, PC tie priority,
or explicit same-side tie adjudication. Optional Expert rerolls resolve actor,
then opponent, spending each entitlement once. This general opposed command does
not implement ambush-specific defender tie priority.

## Encounters and equipment

`scene.npcs` declares new human-like adversarial NPCs; existing IDs can be reused
in initiative without redeclaring them. NPC required fields: name, hp, max_hp,
ac, attack, skill, skills, weapon, armor, shield, saves, reloads, hit_dice,
constitution. ac is **unshielded** final AC (usual NPC Dex modifier0); attack is
the listed combined bonus; skills lists relevant mundane role skills, with0 for
other mundane skills. saves contains all three targets. armor is
primitive/modern/powered; shield is the catalog's primitive shield. All NPCs are
hostile to the PC party in this model; allied NPC factions/multiple attacks are
excluded. Runtime NPC HP is separate from narrative NPC knowledge, never duplicated.

initiative maps participants to one d8, two for Alert1 (best). tie_order enumerates
them exactly and resolves residual ties. PCs beat NPC ties; Alert2 acts first.
surprised is explicit GM adjudication; Alert prevents it. Second-round initiative
dice for surprised actors are declared up front, activated when surprise ends.
Each actor has Main+Move; second_move spends Main. On Turn requires one's turn;
true Instant Total Defense can occur outside it and spends Main. Full rounds
advance six seconds. `end_turn` also skips defeated actors. `finish` is a GM
scene boundary even outside combat; it refreshes scene uses/commitments only.
Entering a new encounter ends the exploration scene. Group initiative is excluded.

Scene distances maps sorted `a|b` pairs to nonnegative whole meters for every
participant pair; engaged lists actual melee-reach pairs. These are GM tactical
adjudications, not pathfinding. After moving, distances instead maps each other
participant ID to its new distance, and engaged lists reachable participant IDs.
Distance changes cannot exceed travel. Leaving engaged melee requires Withdrawal;
the free-attack alternative is not silently suppressed or auto-resolved. Set
engagements according to genuine melee threats. Terrain: normal/rough/climb/swim/
water-surface/ceiling. Load modifies speed once; rough/climb/swim halve it.
Kinetic Transversal permits vertical/overhead/liquid travel at normal loaded
speed. The GM checks obstacles, support and required Exert checks. Gear changes
recompute speed directly, so load penalties reverse without accumulating.

Weapon IDs: unarmed, small/medium/large-primitive, small/medium/large-advanced,
stun-baton, revolver, rifle, combat-rifle, laser-pistol, laser-rifle; an active
telekinetic-weapon is also supported. PC gear must be one matching Readied entry
of quantity1. Two-handed weapons cannot use shields; hostile melee binds rifles,
or penalizes pistols -4 unless Close Combatant applies. Range, cover0/2/4,
prepared+2 (GM attestation), supported-rifle burst3 rounds/+2 hit/damage and
ammunition are enforced. Magazines start empty. Reload consumes Readied cells or
ammo-20 packs and conserves loose rounds; NPC reload stock is explicit. Loaded
and loose rounds are resource counts, not a second encumbrance surcharge.

Primitive armor/shield bypass, powered immunity, Ironhide, focus/TL4 bypass,
first eligible shield Shock per round and Total Defense are enforced. Shock,
damage and full Warrior's one intervention per scene are atomic. Armsman,
Gunslinger, Unarmed Combatant, Close Combatant, Shocking Assault and Savage Fray
use actual foci. Armsman/Gunslinger ready/stow and Gunslinger reload use their
exceptions (Armsman draw/sheath is a true Instant). No automatic natural1/20 attack rule. nonlethal=true attests
a blunt/unarmed permitted form; guns have no such mode. Stun batons are nonlethal.

## Injury and recovery

Character HP has one authority: characters[id].hp. Conditions: healthy, dying,
stabilized, fragile, incapacitated, dead. Zero lethal HP starts a six-round
deadline; more injury to dying/stabilized/fragile kills. Die Hard applies to
supported non-heavy attacks. Nonlethal defeat recovers to HP1 after ten minutes.
Stabilization recovers to fragile HP1 after ten minutes. Advanced Succor or
medical recovery clears fragility; natural healing cannot bypass it. Patches are
spent even on failed rolls; medkits must be Readied. Healer stabilization is On
Turn, once per round. Saves use actual targets and passive Metapsionics bonuses.

Rest takes days1–365, unique actors, adequate nutrition/rest and care tech0/2/3/4.
A day models one recovery night plus elapsed time. Adequate resting actors refresh
Effort, end its effects and lose one Strain per night. Healthy actors heal level/HD.
Fragile actors need seven TL4 care days or thirty TL3 days before healing on the
next night. Changing nonterminal care tier resets continuous progress. A campaign
month is explicitly thirty days. TL2 at day30 needs physical_dice and extra_weeks
maps keyed by patient: actual d20 plus caretaker Heal vs save, then d4 weeks.
Success clears fragility at that deadline; failure schedules death at its end,
an explicit GM timing choice within the source interval. Advanced healing cancels
the terminal timer. TL0/1 care, disease and deprivation are not automated.

## Psionic execution coverage

Ownership is replay-validated. Unknown activations fail before commit; no guessed
fallback. Each Effort commitment is one point with ongoing/scene/day duration.
Ending an effect never refunds scene/day Effort. `release` recovers ongoing only;
`end-effect` removes an active effect. Adequate rest refreshes all Effort; scene
boundaries refresh scene only.

| ability | options and supported effect | RFE printed pages |
| --- | --- | --- |
| psychic-succor | remote boolean; rank0 stabilization/rank1–4 healing, Strain ceiling, day commitment once per scene; remote=true attests visible target within100m and requires Remote Repair/extra scene Effort; touch otherwise | 32 |
| personal-apportation | meters, visible, visited, safe, planetary, distances, engaged; self only, range/action/Effort; unsafe abort still costs action/Effort; Proficient/Effortless modifiers | 42–43 |
| telekinetic-manipulation | object, visible, touched, mobile_living, held, strength_sufficient, kilograms; one inert object/rank-specific lift/scene cost, Expertise removes cost | 38–39 |
| psychic-refinement | visible_actors; reports stored psychic effects when source and target visible; passive save/Effort bonuses also apply | 34 |
| oracle | topic, changed, horizon_seconds, vision; GM-provided vision, time limits, week repeat guard/day Effort; three months=90 days, year=365 | 36 |
| telepathic-contact | visible, biological, depth, information, save_die; depth0–4, GM information, day/Facile scene cost, deeper saves plus scene immunity | 40 |
| kinetic-transversal / spatial-awareness | empty options; self ongoing Effort; traversal feeds actual movement | 38 / 42 |
| pressure-field | empty options; self skin only, no invented self Effort charge; no group shielding/hazard simulation | 38 |
| telekinetic-armory | weapon = small/medium/large-advanced; ongoing actual AC/melee weapon, Telekinesis and allowed attribute choices derived | 38 |
| release / end-effect | effect = owned commitment/effect tag | 31 |

Visibility, biology, willingness to receive healing, safe arrival, previous visits,
strength, gravity reference and information/vision are explicit GM adjudications.
They are not inferred by a narrative model. Core TK currently moves one inert
object even at higher ranks; object damage/multiple objects are excluded.
Teleportation does not transport passengers or discard inventory. Facile's free
practiced-ally/Instant alternative and Armory rifle form are not exposed.
Refinement does not detect latent psychics or resolve cloak contests. Other IDs
in the61-entry **acquisition** catalog do not imply executable effects.

Also excluded: torching, hostile biopsionic touch, healing stims/drugs, Healer2
group first aid, prone/thrown/execution/snap/simultaneous attacks, clubbing,
grappling, heavy/explosive weapons, vehicles, mods and arbitrary stunts. Narrative
focus benefits need GM adjudication. Unknown actions are rejected; unsupported
variants are not exposed. No ship/faction/NPC knowledge automation is claimed.

## Persistence

An applied command commits the full canonical inventory, runtime, character replay
ledger, derived sheets and receipt in the existing staged transaction. Checkpoint,
restore/recover use the foundation protocol, including removal of canonical files
created after a checkpoint. Exceptions restore the prior usable campaign; writer
death blocks load until recovery. Stop the interrupted writer before `recover`;
it reinstates the complete undo inventory and manifest. SaveSet ancestry, exact
folder cloud conflicts, readback, manifest-last and ZIP fallback remain intact.
Optional media is outside canonical success. Live connector/simultaneous-writer
and physical power-loss guarantees are not proved by local fault injection.

The Phase3 acceptance report is retained in the development checkout; it is
not part of the installation archive. The public source snapshot includes
the relevant synthetic ground-mechanics regressions.
