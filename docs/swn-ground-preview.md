# Phase 3 calculation previews — read-only

These retained calculation helpers are separate from the actor-bound
[ground action adapter](swn-ground-play.md). Use that adapter for actual gameplay.
The preview's own limitations below still apply even when the action adapter
supports the corresponding rule.

Use `python scripts/swn_campaign.py ground-preview unused --input request.json`.
The campaign argument is syntactic; this operation never opens/writes a campaign.
Request fields are operation and payload. The operation must be check, attack,
initiative, save, stabilize, effort or strain. Exact payload fields are validated
by scripts/swn/ground.py. Result includes copied inputs, printed/PDF page reference,
status=preview, campaign_mutated=false and legality_validated=false.

Source: supplied Stars Without Number Revised Free Edition; PDF hash recorded
in each reference. Printed pp.5,17,21–22,31–32,47–50,53 were consulted. PDF page
numbers are printed page +4. The attack page was also rendered and inspected.
No source PDF, artwork or extracted chapter is distributed.

Check modes cover ordinary rolls, Specialist level 1/2, a failed-check Expert
reroll and explicit Diplomat replacement rolls. Inputs must identify the mode
and every die; the preview does not verify entitlement or scene limits. Combination
of exceptions and context-sensitive focus variants remain unsupported.

Attack computes a supplied d20/hit bonus against supplied effective AC and
explicit damage dice. Melee Shock sets a damage floor when eligible; supplied
protection flags can exclude it. These flags are caller adjudications, not armor
or equipment validation. No weapon, turn, range, ammunition, NPC or HP mutation
is performed. Initiative resolves d8+Dex, PC ties, then supplied same-side order.

Saving throws compare explicit d20+bonus against target. Stabilization uses
10/8/6 plus elapsed rounds for bare hands/medkit/Lazarus, rejects the six-round
deadline, and reports a patch cost even on failure. Cost is a preview, not spent
inventory. It does not certify target eligibility or injury transitions.

Effort previews one-point ongoing/scene/day commitments, voluntary release of
ongoing commitments, scene-end recovery of scene commitments and night recovery
of all commitments. Strain previews the Constitution ceiling and one-point
night recovery with adequate food/health. These do not activate any psychic power.

Phase 3 is incomplete. Do not narrate previews as applied damage, stabilization,
resource spending or power use. A validated canonical runtime/action adapter,
injury/fragility/death lifecycle, abilities, ammunition/turn legality, all supported
psionic activations and end-to-end retry/save tests are still required. Existing
Phase 1/2 runtime behavior remains available. Phase 4 is not authorized.
