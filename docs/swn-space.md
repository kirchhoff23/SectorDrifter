# SWN space and faction command contract

Experimental local schema-5 milestone, Revised Free Edition (2017). Read the
coverage limits below. A construction catalog is not a promise that every
psionic, boarding, manufacturing or narrative fitting effect executes. No source
PDF is needed at runtime. Use `space-options` to inspect sourced numeric rows and
the machine-readable coverage boundary. Upstream fantasy workflows remain
inapplicable to SWN saves.

## Activation, authority and persistence

Create the complete party before ground activation, then explicitly enable
ground schema3 and story schema4 using their existing guides. Enable space with:

```json
{"operation":"space","expected_revision":2,"at":0,"actor":"gm",
 "payload":{"type":"enable","seed":"synthetic-sector","count":24}}
```

The revision above is an example; read the actual revision and clock with
`inspect`. Run `python scripts/swn_campaign.py space <campaign> --id <unique-id>
--input <request.json>`. Retry with the identical ID and complete request. New
inputs require a new ID and current revision/clock. Matching retries precede
revision, spending and turn checks. Conflicting retries and unsupported operations
fail without committing. `ship-design` is read-only and takes a blueprint;
its success does not buy, construct, equip or fire a ship.

Schema5 owns `space`: ships, sector/world records, rutters, sensor locks, company
credits, consumable ledgers, ship combat and faction strategy. SaveSet remains
storage schema2. Character HP, wallets, skills and class/focus choices retain
their existing character/runtime owners. Company credits are not FacCreds.
Faction turns do not automatically advance the campaign clock; the GM separately
chooses elapsed time and advances it with explicit expense/risk inputs.

One recoverable transaction updates `game-state.json`, derived sheets and
views. Whole-campaign checkpoints, durable undo, readback, manifest-last SaveSet
activation, cloud lineage checks and portable ZIP remain the existing storage
path. Optional media is not a canonical success condition. After an interrupted
write/restore, use `recover` before retrying. Do not copy real campaigns into tests.

## Ships and ordinary credits

A blueprint has exact fields `hull`, `fittings` (ID→count), `weapons` (ordered ID
list), `defenses` (unique ID list), `magazines` (weapon/defense slot→extra mass),
`ammo` (slot→initial quantity), `tech_access` (4 or explicit GM-approved5).

```json
{"hull":"free-merchant","fittings":{"drive-2":1,"cargo-space":7,
 "atmospheric-configuration":1,"fuel-scoops":1,"fuel-bunkers":1,
 "ships-locker":1},"weapons":["fractal-impact-charge"],"defenses":[],
 "magazines":{},"ammo":{"w:0":8},"tech_access":4}
```

The primary tables price this example at949,000 credits, with9 power used,
15 mass used,140 tons cargo and8 ammunition capacity. Printed p107 prices its
locker at25k, whereas the p97 primary table gives20k on this hull. The primary
table wins; no hidden correction is made to other components. Weapon ammunition
capacity scales with hull class; extra magazine mass is unnecessary for those
eight frigate-mounted charges. Ammunition itself is purchased, not gifted.

`ship` payload fields: `id name blueprint owner world pcs npcs skill attack cp
purchase`. `owner` is `player` or `gm`. Player acquisitions require `purchase:true`
and spend the derived price. Default acquisition assumes an already available
ship approved by the GM; optional `construction:true` instead requires an
available shipyard and advances the derived25k-credit-per-day build time.
NPC ships use `purchase:false`, an explicit
GM roster and full initial fuel/stores. No company money is charged for GM fleets.
`pcs` are actual character IDs; anonymous crew are `npc-1` through `npc-N`.
NPC crew skill/base attack statistics and simplified4–7 CP are declared GM inputs; they do
not replace actual PC derivation. A PC cannot belong to two ships.

Schema5 keeps the existing shared-party model: all PCs board one player ship
together; split-party locations across ships/systems are unsupported. A ship/crew
operation assigning the PCs also boards them and changes their story place to the
ship's interior. Existing story places anchor to the first generated system on
activation. `enable` reports that `origin_world`; after saving, use the actual `locations`
association rather than interpreting object iteration order as geographical order.
A new story place defaults to the current system. GM command
`place-system {place,world,reason}` explicitly establishes another association.
Moving a crewed ship carries its story place between systems, so departure-port
NPCs cease being co-located. Plain story routes cannot cross systems or move a
boarded party ashore. `disembark {ship,place,available:true}` requires a world-port
transfer to a place in the ship's actual system and clears the PC crew slots;
`board {ship,available:true}` returns the shared party to a co-located ship.
Availability is an explicit GM transport adjudication; advance any separately
required transfer time explicitly. NPC story communication/knowledge remains
separate from these location changes.

Construction validates all12 hulls,43 priced fittings,9 defenses and18 combat
weapons, scaled costs/power/mass, hardpoints, TL, hull class, exclusivity and
magazines. Unpriced psionic anchorpoints/teleport pads and non-combat nuclear
bombardment are rejected. Drive upgrades form one engine damage authority.

`treasury {amount,reason}` records a deliberate GM award/adjustment.
`transfer {character,amount,direction}` deposits/withdraws between an actual
character wallet and company credits, using replayable character actions.
`crew {ship,pcs,npcs,skill,attack,cp}` explicitly changes a roster. GM hiring,
availability and physical boarding remain adjudications; there is no remote
recruitment or planetary market simulation implicit in these bookkeeping commands.

`stock {ship,days,loads,ammunition}` buys food at20 credits/person/day, fuel at500
per load and catalog-priced ammunition at a world port. Food is prepaid
person-seconds and consumed once. NPC wages accrue at100/day in integer credits
with an86400-denominator remainder, including surviving recovering crew. Every
canonical inhabited ship consumes supplies when the shared clock advances;
GM fleets must also have explicit supplies, though their bills are GM-managed.
Healthy/fragile PC crew and active NPCs count toward operating crew; incapacitated
people still consume supplies. Negative balances/capacity overflow fail atomically.

`service {ship}` requires a shipyard, pays5% of non-crew design price per unpaid
period (at least one), advances1/7/7/30 days by hull class, clears the accumulated
check/hit penalty and starts a fresh six-month interval. Backlogged jobs consume
one normal job duration per unpaid period; this is a declared conservative
calendar policy where the book specifies normal service time. At four missed
periods, subsequent monthly10% breakdown checks cannot be skipped by advancing
time. `breakdown-check {checks:{ship:explicit_d10}}` settles every ship at the
earliest pending deadline and advances to that deadline. A1 disables the ship
until backlogged servicing; other faces schedule the next month.

`repair-hull {ship,engineer,hp}` requires a shipyard and a real Fix1+ officer.
It costs1,000 per missing HP and takes ceil(HP/Fix) days. Field repairs, spare-parts
conversion, out-of-combat jury-rig/full system repairs and ship modifications are
not implemented. Combat damage control/emergency repairs execute separately.

`cargo {ship,id,name,kg,quote,direction,reason}` settles one complete lot at a world
port using an explicit GM total quote. Capacity and money are real. No automatic
commodity prices or supplement trade engine are inferred. `quote` is total
credits for the lot, not price per kilogram. Sell the exact recorded name/mass.

## Sectors, travel and information

Generation uses a recorded SHA256 counter/rejection sampler, an8×10 axial grid,
2d6 property rolls and two distinctd100 tags. Default count is20+d10. Representative
population counts,500k shipyard infrastructure, collision relocation and moving
isolated proposals to the nearest free cell within drive3 reach are declared
generation policies; they are not extra SWN formulas. The resulting graph is
connected. The original seed and rolls remain available to the GM. World property
tables are printed160/162/164/166/168; tags are132; placement is130–131.

`world {id,record,reason}` records an explicit GM world override, preserving the
original generation trace rather than claiming that overridden properties were
rolled. Coordinates and existing links must still validate. `chart {world,fields}`
sets the explicitly disclosed subset of name/coordinates/atmosphere/temperature/
biosphere/population/tech_level/tags. Nothing is disclosed automatically.

`travel {ship,pilot,region,point,trim,dice,reroll}` moves within a system:
6 hours in one region or48 hours between regions, divided by working drive.
Trim uses DC9 Pilot with Int/Dex; success uses one extra drive for time, failure
doubles normal time. Actual `dampers {ship,enabled}` state doubles system travel
and grants its sourced concealment bonus; it cannot be claimed only for a roll.
Regions are `world`, `rim`, `site`; `point` is a GM-established concrete location.

`rutter {origin,destination,charted_at,known}` records a directed known course.
`drill {ship,pilot,destination,rutter,trim,rush,dice,reroll,mishap}` requires the rim,
interstellar drive, adequate crew/three shifts, range and one fuel load. A rutter
ID is `origin:destination`, or null for an uncharted course. The check is Int/Pilot,
base7, plus distance/age/trim/rush modifiers from110–111, with sourced navigation
computer/regulator and Starfarer exceptions. Activation takes30 minutes (15 rushed);
normal transit is six days per hex divided by effective drive. Starfarer2 doubles
Pilot for drill checks, adds one effective drive up to7 and halves transit time.
Automatic-safe/Starfarer/regulator checks require empty dice. Precognitive chamber
assistance and robot shift crews are not executable yet.

A failed check requires explicit `mishap` fields `dice choice systems scatter
emergence`:3d6, GM choice for an ambiguous16, affected systems (or a full slot→d6
map for the50% branch), catastrophe scatterd6 and GM-selected legal emergence.
For score16, choose `recheck` or `double-time`: the printed table overlaps there.
Pending drills retain destination/difficulty/time/pilot and do not spend a second
fuel load. Continue with `drill-recheck {ship,dice,reroll,mishap}`. Other ship
operations cannot pretend a pending drill has arrived. `scoop {ship}` needs working
scoops and four days; it fills existing bunkers. `advance {seconds,reason}` also
processes ground injuries, authored fronts/messages, wages, stores and due risks.

`scan` fields: `observer target operator defender passive hiding avoid_centers
dice defense reroll defense_reroll mode`. Mode is `acquire` or `break`; hiding
must match actual dampers. Acquisition requires the same system/region; ties/failure
wait24 hours. Larger observer sensors and smaller target concealment use the
separate p112 columns, confirmed by the worked p113 example. Passive/array/damper
modifiers derive from the actual ship. Leaving a tracked region marks mandatory
break checks; complete these before another mutation. Locks do not follow a ship
through an interstellar drill. Detailed planetary scan-question interrogation,
outpost/planet sensor networks and narrative identity-mask answers remain GM work.

`pursuit` fields: `pursuer target pilot defender dice defense reroll defense_reroll`.
It requires a lock and the same region; Int/Pilot+drive with a pursuer tie forces
combat range. A target win reports a head start, not a secretly advanced clock or
chosen destination. The source gives a drive1-vs2 example but no general arithmetic;
the recorded `drive-ratio-v1` head-start scaling is explicit GM timing policy.

## Ship combat

`engage {ships,pilots,initiative,heads}` supplies2+ co-located operating ships,
each actual pilot, a d8 and a five-department head map (`bridge gunnery engineering
comms captain`). Initiative adds pilot Int/Dex; PC ships win ties. It is not rerolled.
Ship rounds are900 seconds; a whole round advances the shared physical/story clock.

Use `ship-action {department,action,inputs}` for the active ship. PC ships start
at0 CP plus actual Star Captain bonuses; simplified NPC ships start at their declared
4–7 CP and cannot generate CP or take Captain-specific actions. Departments close
when another begins; `close {}` explicitly passes. A head can actually act for only
one department on a PC ship. `neglect {acting_department}` gives automatic Do Your
Duty+1 CP for another department sharing that head, reserving their actual role.
General and department actions cannot mix. General actions consume that head's turn.
Unspent CP is lost. `ship-turn {heads}` ends the current ship's turn and declares
the next operating ship's assignments. Dead/crippled ships are skipped.

| Actions | Inputs beyond the action name |
| --- | --- |
| `duty` | `reason`; repeat acts in consecutive rounds fail |
| `above`, `crisis` | `skill attribute dice reroll reason difficulty crisis`; above uses9/null; crisis uses8–12 and an actual crisis ID or null for declared scene activity |
| `evasive`, `ghost`, `boost`, `damage-control`, `emergency` | `dice reroll system`; system is a real slot for emergency, otherwise null |
| `escape`, `pursue`, `crash`, `defeat-ecm` | `target defender dice defense reroll defense_reroll`; actual officer-bound opposed checks |
| `support` | `department`; one2-CP reduction/round |
| `into-fire` | `crisis`; mandatory die3/Crew Lost, once/round, actual Lead+1 CP |
| `target-system` | `{}`; pays1 CP for one later targeted Fire One action |
| `fire-one`, `fire-all` | `shots targeted`;2/3 CP, targets every working gun for all-guns |

Crisis helpers optionally supply `aids` entries containing `department skill
attribute dice reroll reason`. Each real helper consumes a general action, checks
against the same DC and can contribute at most one total+1 bonus (p47).

Each shot has `weapon gunner target skill hit damage flak_hit flak_damage warrior
system response`. Weapon slots are `w:0`, etc. A gunner can man only one gun per
round, but that gun can fire repeatedly when CP permits. `auto-1`, etc., bind actual
auto-targeting fittings and use the fixed+2 attack. Fighter gunners may use Pilot;
others use Shoot. PC attributes/attack/skills are derived; Gunslinger does not apply.
Untrained PC gunnery uses the ordinary -2 hit penalty (p49), not the -1 skill-check
penalty. Flak rolls two hit/damage sets; Clumsy penalizes fighter attacks; Cloud must cover
every eligible fighter that attacked this ship in the last round. Armor/AP,
hardened overlay, point defense, temporary Star Captain hull points and system
targeting before armor execute. A paid volley completes when an earlier shot
disables its target: later assigned shots spend their resources and report
`overkill:true` with no second damage/death/crisis effect. Full Warrior/Expert
uses are once per engagement. Opposed Expert checks bind failure to the actual
modified opposing total; actor rerolls resolve before defender rerolls. Negative
Speed applies once on Pilot checks, including when a maneuver also adds Speed.

`response` has `burst gravity crisis mortal`, optionally booleans `captain foxer`.
Burst ECM is once/engagement; gravity uses a sourced d6; Foxer spends real drone
ammo and lasts until the next ship turn. A voluntary crisis negates a hit once/round
(NPCs once/engagement). `captain:true` instead invokes Keep It Together with the
actual eligible captain and a separate once/round guard.

A crisis has input `die system cargo_die breach victim mortal`; unused values are
null/empty. The d10 selects the actual table. Immediate system damage uses an
explicit GM-selected slot. Cargo loss usesd10; hull breach has class-scaledd10s.
A victim supplies `victim save npc_heal`, with an actual PC and physical d20.
Anonymous crew casualties use the base hull's maximum crew; recovering survivors
return after a week and continue consuming supplies/wages. Fractional people,
cargo kilograms and temporary HP round up; these finite-unit policies are explicit.

Acute crises use p118's end-of-next-round deadline; p116 says next ship turn.
The implementation chooses the dedicated table policy, consistent with the p119
worked example. VIP/PC crew wounds retain their separate end-of-ship-turn deadline,
never the ordinary36-second personal timer. Crisis resolution stabilizes them;
unresolved victims die at the end of their ship turn. Fighters at0 HP are destroyed;
larger hulls use explicit2d6 minutes and chief Int/Fix DC10 inputs (`minutes engineer
dice reroll`) for hulk versus inevitable explosion. After an engagement ends, crises
resolve as specified on118. `disengage {reason}` is an explicit GM end-of-engagement
ruling, not an automatic escape success. `captain-crisis {ship,crisis,reason}` uses
actual Star Captain2 Instant resolve once/engagement.

The adapter does not simulate boarding encounters concurrently with ship rounds,
robot crew, anonymous important-NPC personal HP or bespoke psitech. Resolve such
scenes with an explicit GM ruling or a later supported adapter; never invent their
mechanical execution from a catalog entry.

## Factions

`faction {id,name,ratings,homeworld,tags,governments,faccreds}` creates an explicit
GM faction. Ratings are Force/Cunning/Wealth1–8; maximum HP uses their sourced peak
values. Governments are world IDs and separate from the normal one/two faction tags.
`asset {owner,id,asset_type,world,permission,reason}` installs a synthetic/GM initial
roster, not a free player purchase. Subsequent purchases occur only inside turns.

`faction-turn {roster,die_sides,initiative,plans}` executes one complete strategic
round atomically. Roster enumerates every living faction. Initiative is an explicit
die sequence: reroll unused faces above roster length. Plans are keyed by faction;
each has `action operations upkeep_order upgrades goal abandon`. `upkeep_order`
is an explicit priority list; include all owned units. Units destroyed earlier in
the round may remain listed. Upgrades spend stored XP at the beginning of a turn.
Income is ceil(Wealth/2)+floor((Force+Cunning)/4), plus actual passive assets;
mandatory maintenance/over-capacity costs cannot be voluntarily skipped. One unpaid
turn disables a unit; the second loses it. Purchases/refits/bases become useful
only at the beginning of their owner's next turn, not at a global-round rollover.

Actions: `wait`, `attack`, `buy`, `sell`, `repair`, `refit`, `expand`, `homeworld`,
`seize`, `use`, `stealth` (the one purchased Stealth quality), or scholar-archive `teach`.
Every turn uses only one type; multiple unit operations of that type are allowed
except a single purchase. `use` processes all units of one asset type before another
type. Transit Web's optional `transit_before`/`transit_after` plan lists are free
abilities; each entry has `web assets destination permission`.

An attack operation has `attacker defender_faction defender bypass attack defense
attack_tags defense_tags damage counter side_effect rescue`. Defender is its
actual chosen local asset, `base`, or null for Informers/Transport Lockdown.
Attack/defense rolls contain `dice ones`, optionally `rerolls`; tags are explicit
owned/applicable choices. A tie hits and counters, except Fanatical. Each attacker
acts once, defenders can repeat. Stealthed unknown/remote targets fail. Base damage
also damages faction HP, capped at the base's remaining HP. Ordinary damage dice
are lists, or `{dice,ones}` for explicit Fanatical rerolls. No arbitrary damage
bonus replaces the catalog. Optional defender rescue choices bind actual False
Front/Boltholes/Medical Center resources. Special attacks, capture, counterattacks,
asset immunity/type restrictions and disabled ability effects remain separate.

Use abilities include `transport`, `mercenary-move`, `income`, `broker`, `monopoly`,
`sedition`, `pretech-purchase`, `marketers`. Transport derives each provider's radius,
quantity/type/cost/permission restrictions. Surveyors/Covert Shipping/Transit/Extended
Theater/Deep Strike radius rules are checked against actual origin and destination.
Examples of operation fields are exercised in the public Phase5 synthetic tests.
Repair blocks cost1+2+3… and use actual ruling rating. Faction healing is a single
block, with explicit `rounding:up|down` because the source leaves average rounding
unspecified. Refits retain existing damage, at least1 HP, as declared GM policy.

Optional top-level `reactions` maps exact reaction keys to injected inputs.
Missing mandatory detection rolls fail the whole command; optional Lobbyists are
declined when omitted. Keys: `tripwire:<cells>:<arriving-asset>`,
`panopticon:<matrix>:<hidden-asset>`, `lobby:<lobbyists>:<faction>:<world>`,
`lockdown:<moving-asset>` (d4 fee), `settle:<disabled-asset>` (true),
`exchange:<faction>` (d6). Tests use `attack defense attack_tags defense_tags`.
Frontier-watch detection can require a second `:extra` d10. Book/Academy `rerolls` entries
are `{source,owner,index,value}` and bind an actual local Book or owned tag with
once-per-turn guards. Permission withdrawals persist until the affected faction's
next turn. A Transport Lockdown restriction is tied to its surviving local asset;
one fee and one-turn transit delay apply, not repeated stacked fees. This duration/
stacking interpretation is explicit GM policy where the source is terse.

All11 listed goals track fractional XP in sixths (`xp6`), avoiding discarded halves
or thirds. Destroy/kill/damage goals use actual effects. Planetary seizure requires
continuing actions, no visible opposing assets and three full uncontested turn
intervals with a visible own asset. Expansion contests include every resident rival.
Wealth of Worlds spends real FacCreds and cannot repeat before Wealth rises.
Inside Enemy Territory excludes only already qualifying hidden units. Abandoning
a goal loses income and the whole action. `faction-adventure {reason,changes}`
records explicit PC-caused asset destruction (`asset,destroyed:true`) overriding
strategic dice. GM narrative restoration/new assets use explicit roster commands.

Faction mergers, bespoke goals/new tags, political government permission/bribery
decisions and the alternate Special-Forces form of Gengineered Slaves remain
outside this command adapter. The ordinary military form is catalogued. Some
rare combinations, such as Cracked Comms inducing another special attack, fail
explicitly for GM adjudication instead of substituting damage.

## Player/NPC views and capability limits

`inspect`, GM context, receipts and full ZIP contain private strategy, seeds,
hidden worlds and NPC ships. Never pass them to a player or NPC model. `story-export`
emits a version2 player context for schema5: the existing allowlisted story view
plus company funds, owned ship status/resources and explicitly charted world fields.
Faction strategy and GM ships are absent. NPC contexts remain version1 and contain
only their actual story beliefs/relationships; a strategic faction record does not
teach an NPC a fact. Publish selected news with explicit story fact/learn commands.

`story-resume` checks a player packet's hash/shape; it is not a mechanical save.
Use full private SaveSet/ZIP for authoritative continuation and a freshly restricted
context for narration. Prior character, ground and psionic exclusions still apply.
This phase proves local CLI/storage behavior; installed-plugin natural-language
play, unrestricted model quality and live connectors remain unverified Phase6 work.
