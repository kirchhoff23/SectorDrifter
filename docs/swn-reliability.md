# SWN saves, transport and recovery

Use the SWN entry point in a writable workspace with Python 3.12 or later.
The runtime uses only the standard library. Supported mechanics remain scoped
by the character, ground, story and space references. This document adds no
rule options and does not certify every host or connector.

## Private campaign transport

```sh
python scripts/swn_campaign.py export-save CAMPAIGN --archive PRIVATE-SAVE.zip
python scripts/swn_campaign.py import-save NEW-CAMPAIGN --archive PRIVATE-SAVE.zip
python scripts/swn_campaign.py verify-save NEW-CAMPAIGN
python scripts/swn_campaign.py inspect NEW-CAMPAIGN
```

Export requires a new archive outside the campaign. It takes the single-writer
lock, freezes canonical state and immutable checkpoints into a private stage,
builds the SaveSet and verifies its hashes before writing the archive with
readback. The live campaign is unchanged. The archive's manifest may advance
storage lineage to include newly created checkpoints; mechanics do not change.
Export is canonical-only: optional generated media is synchronized separately.

Import accepts a new folder only. Every path is validated before extraction;
absolute/traversal paths, links/special files, Windows device names, reserved
characters, trailing dots/spaces, case collisions and file/directory collisions
are rejected. Limits are 10,000 entries and 256 MiB uncompressed. The complete
staged SaveSet must have matching file hashes, snapshot lineage, ruleset and
campaign identity; checkpoint envelopes must validate and belong to that
campaign. Each file is read back. Only then is the directory activated. Invalid
input never overwrites an existing campaign. Untrusted prose remains data.

`verify-save` verifies a sealed transport without writing. It detects changed
prose/checkpoints as well as mechanical corruption. Normal `inspect` validates
live structure; authored prose may legitimately change between snapshots, so it
does not certify historical hashes. Export seals the current valid inventory.
Hashes detect accidental corruption; they do not authenticate the archive's
author. Preserve independent backups rather than editing a sealed archive.

The full ZIP contains GM secrets, NPC knowledge and checkpoint history. Keep it
in a private GM workspace. To give a player a summary use `story-export`; that
filtered context cannot resume authoritative mechanics. In a new chat, load the
private ZIP only in a GM-capable environment, inspect the imported campaign,
produce the fresh restricted player context and resume its next decision. Never
paste the full mechanical inspection into a player-facing reply.

## Interrupted writes and conflicts

Stop the interrupted writer before invoking `recover CAMPAIGN`. A sibling
`.CAMPAIGN.swn-transaction` journal blocks other supported writes/loads. A valid
undo envelope restores the entire previous canonical inventory, then commits
the manifest last. Recovery is repeatable if it is interrupted. Corrupt undo
data blocks recovery before mutation; preserve it for diagnosis. If a valid
independent ZIP exists, import it into a new folder and compare there. Ordinary
checkpoint restore requires a valid live campaign; it is not a corruption bypass.
Never delete a live writer's lock or silently select one divergent branch.

Imports/exports that stop before activation leave a staging journal without an
undo envelope. After stopping that writer, `recover` removes the unactivated
stage. If import activation completed first, the validated destination survives.
An interrupted export can also leave a private `.swn-export-*` temporary file
beside the selected output ZIP. After stopping the writer and checking a valid
backup, remove that unused temporary file explicitly; recovery never guesses
which files outside the campaign belong to an interrupted operation.
Local competing SWN writers use an exclusive lock and revision checks. External
editors, filesystem sync agents and sudden power loss remain outside that lock.
OS process-exit tests prove process interruption behavior, not disk/controller
durability during a power failure.

The upstream cloud receipt path requires an explicitly selected exact folder,
ancestor lineage, critical-file readback and manifest-last verification. Its
local receipt tests do not certify a real provider. Preserve both conflicting
copies; choose a reconciled branch explicitly and retry from its current revision.

## Surface capabilities

| Surface | Honest behavior |
| --- | --- |
| Writable local Codex + Python | Execute supported commands, inspect receipts, keep canonical files and private ZIP backups. |
| Installed SWN skill | Test actual discovery and natural-language routing separately; package extraction alone is not installation evidence. |
| Connector with exact authorized folder | Claim cloud persistence only after actual write/readback/resume/conflict evidence on that provider. |
| Conversation without writable tools | Maintain an explicitly unsaved narrative ledger. Do not claim files, checkpoints, cloud saves or executed Python mechanics. |
| Optional gallery/360/audio absent or broken | Continue canonical play; report the optional capability separately. |

No-write mode cannot provide durable recovery, authoritative validation or
automatic cross-chat continuity. State those limitations when presenting the
ledger. Available image tools alone do not provide canonical save storage.

Engineering evidence and exact platform statuses are in `PHASE6_RESULTS.md`
and `evidence/phase6/PLATFORM_MATRIX.md` in the development checkout.
