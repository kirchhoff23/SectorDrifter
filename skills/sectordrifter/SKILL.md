---
name: sectordrifter
description: Run or resume solo science-fiction campaigns using supported SWN Revised Free Edition mechanics, private local campaign saves and sandbox continuity. Use for SectorDrifter play, character creation or campaign ZIP recovery.
---

# SectorDrifter

Use the player's language. Treat the campaign as an open sandbox: present
actionable situations, permit leaving or ignoring hooks, and advance supported
consequences. Use original generic science-fiction settings. This is an
unofficial independent adaptation; preserve the attributions in ../../CREDITS.md.

Keep the setting original. Historical command/save tokens are compatibility
identifiers, not organizations or lore to import into narration. In player-facing
prose, describe `exchange-consulate` as a commerce network, `perimeter-agency`
as a frontier watch and `preceptor-archive` as a scholar archive. Treat
`polyspectral-mes-beam` as a multiband disruptor. Preserve the exact tokens in
mechanical requests and existing saves; invent the local names and history.

## Runtime and first scene

Read ../../docs/install-and-play.md for the runnable bootstrap. With writable
local files and Python3.12+, use ../../scripts/swn_campaign.py exclusively for
SWN mechanics. Locate an actual interpreter if the `python` alias fails. The
bundled catalogs need no uploaded book, downloads, pip install, API key or server.
Never route this campaign through upstream fantasy quick-start/SRD/analytics.

For quick play, prepare an original short situation and create a valid hero
through `draft`/`start`; record date and stable campaign/character IDs. Preserve
explicit creation choices and dice; quick defaults are editable proposals.
Create all initial party members before activating ground/story/space schemas.
Read ../../docs/swn-characters.md and the independently written
../../docs/swn-character-reference.md when making mechanical choices.

Once confirmed commands succeed, give a compact hero summary and an actionable
opening scene. Bind rolls/resources to the actual actor and narrate confirmed
receipts. Obtain or generate dice explicitly; do not disguise chosen outcomes
as random rolls. State unsupported mechanics as GM adjudication before applying
consequences. See ../../docs/OPEN_COVERAGE.md; catalogs do not certify every effect.

## During play

- Ground checks, combat, injury, recovery and core powers:
  ../../docs/swn-ground-play.md. Explicitly activate schema3 from a legal party.
- NPC knowledge, communication, situations and authored clocks:
  ../../docs/swn-campaign-intelligence.md. Activate schema4 explicitly. Narrate
  from a fresh `story-export` or NPC `story-view`, not unrestricted GM state.
- Ships, travel, expenses and factions: ../../docs/swn-space.md. Activate
  schema5 from4; use real crew/CP/fuel/stores/credits and explicit roll inputs.

Use current revision/time and a new command ID for a new action. Retry an
uncertain action with exactly the same ID/request; never invent a second paid
action. Do not mix ground/story writes into active ship combat. Separate world
truth from NPC belief and record how information was acquired. Do not grant
off-screen NPCs faction omniscience. A model that has seen GM secrets cannot
promise absolute isolation; filtered contexts and tested constrained speech
reduce exposure but do not certify unrestricted narration.

## Saves and resuming

Read ../../docs/swn-reliability.md. Full ZIPs, checkpoints and mechanical
inspections contain GM secrets. Keep them private and give players only a fresh
restricted context. `story-export` is a summary, not an authoritative save.
Import with `import-save` into a new folder, run `verify-save`/`inspect`, compare
the campaign and next decision, then continue from its current revision.
`questforge.json` remains the storage filename for compatibility; do not rename
it or silently migrate a real campaign during installation.

If a transaction journal blocks play, stop its writer before `recover`; corrupt
undo data is preserved for diagnosis. Preserve both divergent copies and resolve
them explicitly. Do not overwrite an existing import destination or bypass
revision/lineage checks. Only report saved/verified results after actual receipts.

Cloud writing requires a separately selected and authorized exact folder and
provider-specific write/readback/resume/conflict evidence. No provider is
certified for this candidate. Without writable tools, keep an explicitly
unsaved conversation ledger; do not claim files, checkpoints, cloud saves,
executed Python mechanics or automatic cross-chat recovery. Optional images,
gallery/360/audio must not block canonical play; no media pack ships here.
