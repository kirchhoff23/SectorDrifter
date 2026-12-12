# Experimental SWN Phase 1 foundation

This document describes the retained Phase 1/schema-1 foundation. For legal
schema-2 human characters and advancement, use [Phase 2](swn-characters.md).
For explicitly activated schema3 ground actions, see [ground play](swn-ground-play.md).

This checkout retains upstream Questforge 1.3.1 metadata and attribution. SWN
campaign manifests identify `swn-revised-free`; this is not a playable SWN
release or a rebranding/release approval. D&D setup and gameplay commands are
not SWN commands. Do not feed SWN campaigns through upstream quick_start.py,
game_state.py, check_resolution.py or storage migration to convert them.

Use `python scripts/swn_campaign.py --help`. The explicit operations are init,
inspect, command, checkpoint, restore, recover and check. Init requires --name,
--date YYYY-MM-DD and --input with the complete schema-1 state. API callers can
create an empty envelope with scripts.swn.state.new_state(campaign_id).
Phase 1 character records store only name, hp and credits; they do not certify
character legality. The only mutating command records an explicit expenditure;
its input fields are expected_revision, at (integer campaign time), character
(stable ID) and spend (nonnegative integer credits). Pass --id for its retry ID.
Never change a request when retrying the same ID. Restore requires --id and
--revision (the current mechanics revision). All accepted writes validate the
ruleset and nested values before activation. No automatic system conversion.

Check is a pure, deterministic ordinary skill resolver, sourced to Revised Free
Edition printed p.47 (PDF p.51). Input fields: command_id, dice (exactly two
integers 1–6), modifiers (required skill and attribute integers, optional
circumstance integer), target, at and exception. The sum of both dice and explicit
modifiers succeeds at or above the target; lower results remain mechanically
failure, even if the GM narrates progress with complications. Use skill=-1 for
an allowed untrained attempt; skill=0 means trained at level zero. The caller
must decide whether a technical untrained attempt is possible. Circumstances
are explicitly adjudicated; no silent cap, aid or peripheral adjustment is added.
Use exception=null only for an ordinary check. Any named exception returns
unsupported with no total/outcome: rerolls, alternate dice, opposed checks,
assistance and technical eligibility are outside this slice. No class/focus,
character creation or combat rules are claimed. Results include copied inputs,
time, ruleset versions, source/page reference and an empty state delta. Checks
are pure and spend nothing; repeated evaluation has no campaign side effects.
The original PDF is a private engineering reference and is not packaged.

## Save and recovery

Canonical state ownership is fixed: game-state.json owns structured characters,
world truth, NPC beliefs/provenance, relationships, time, events, GM continuity,
next decision and retry receipts. Player journal, session prose, GM preparation
and visual continuity retain separate canonical prose files. Character sheets
and campaign-state.md are derived. Markdown cannot override structured state.

Checkpoint IDs use 1–64 lowercase ASCII letters/digits/underscore/hyphen, starting
with a letter/digit. Checkpoints retain actual canonical bytes and hashes under
checkpoints/*.swn.json and are immutable. They exclude their own history to avoid
recursive growth. All upstream canonical paths are captured except checkpoints;
unknown paths, rules caches and optional media are excluded. Checkpoint stores
are retained across restore and included in portable SaveSet/ZIP exports.

Restore removes canonical files added after the checkpoint, restores prose and
structured content, advances mechanics revision, and intentionally rewinds retry
receipts. A retried command after deliberate rollback can run again. SaveSet
ancestry advances from the live manifest; session/scene metadata returns to the
checkpoint. Media remains a cache and may outlive restored references.

Critical writes stage and validate, read back, and commit questforge.json last.
An ordinary error rolls back. An interrupted process leaves a sibling
`.CAMPAIGN.swn-transaction` directory with a complete undo envelope. Supported
SWN loading and SaveSet saving refuse that campaign. Stop the interrupted writer
and any external editor/sync writer, then run:

```sh
python scripts/swn_campaign.py recover CAMPAIGN
python scripts/swn_campaign.py inspect CAMPAIGN
```

Recovery restores the previous canonical files and manifest; repeat recovery is
safe. Do not delete the transaction directory by hand. Corrupt undo contents
stop recovery before writes; preserve the directory for manual diagnosis.
The protocol supports one local writer. Concurrent manual edits/cloud filesystem
sync and guaranteed sudden-power-loss directory durability are not certified.
Unactivated initialization staging directories can be discarded after stopping
the writer; no destination campaign was exposed. Checkpoints are retained until
explicitly archived; there is no automatic garbage collection or retention cap.

SaveSet cloud receipts still require exact folder authorization, matching
ancestry/readback and final manifest verification. Network connectors are not
implemented or live-tested here. Portable canonical ZIP is the fallback.
Conversation-only use cannot claim executed mechanics or saved files.
