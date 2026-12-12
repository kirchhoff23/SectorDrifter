# Open coverage and verification work

Updated 2026-12-13. Phase 4 approval followed an explicit discussion of these
earlier omissions. They remain open; passing a scoped test suite does not mean
complete Revised Free Edition coverage. This register does not authorize another
phase or silently move unfinished work into a completed status.

| ID | Owner | Open behavior / evidence |
| --- | --- | --- |
| CHAR-CATALOG | Phase 2 follow-up | Wild Psychic Talent, GM-defined Unique Gift/custom backgrounds, optional origins, two advanced technique selectors, wider personal gear/powered armor/cybernetics and selling/custom market support remain outside the implemented catalog. |
| GROUND-ACTIONS | Phase 3 follow-up | Prone, thrown, grappling, snap/execution/simultaneous attacks, clubbing, heavy/explosive/vehicle/mod combat, allied NPC factions/multiple attacks are not implemented. Some are ordinary play needs, not merely advanced extras. |
| POWER-EFFECTS | Phase 3 follow-up | Acquisition of 61 technique IDs does not execute all effects. Torching, group Pressure Field, TK multi-object/object damage, Armory rifle, teleport passengers, Facile alternatives, latent/cloaked detection, other technique effects, stims/drugs and Healer2 group first aid remain unsupported. |
| PARTY-ADD | Phase 2/3 integration follow-up | No revisioned character-creation command after activation into mechanics schema 3, 4 or 5. Create party members before activation; no silent manual conversion is offered. |
| SWN-ANALYTICS | Phase 3 integration follow-up | Existing session_analytics.py retains fantasy assumptions. SWN routing excludes it; an SWN replacement has not been implemented. |
| FREEFORM-MODEL | Phase 4/6 verification | Knowledge-bound contexts and constrained speech are tested and transcript-reviewed. Unrestricted language-model dialogue, autonomous GM quality and live natural-language-to-tool workflows remain NOT RUN. |
| SPACE-EXTENSIONS | Phase 5 follow-up | Priced construction is broader than executable fitting effects. Robot crew, precognitive navigation/psitech, bespoke manufacturing/transport/boarding effects, split-party locations across ships/systems, ship modifications, field/out-of-combat system repair and concurrent ground scenes inside ship rounds remain unsupported. Shared-party boarding/landing, shipyard hull repair and ordinary servicing/breakdown risks execute. See the exact [space contract](swn-space.md). |
| FACTION-EXTENSIONS | Phase 5 follow-up | Mergers, custom goals/tag awards, Gengineered Slaves' alternate Special Forces form, and rare special-on-special Cracked Comms combinations are not automated. Ordinary assets, strategic actions, sourced numeric conflicts and supported reactions execute; political permissions and adventure outcomes remain explicit GM decisions. |
| PLATFORM | Phase 6/7 follow-up | Local Windows CLI and an actual separate Codex chat passed Phase6. Phase7 adds real isolated Codex CLI installation/listing with installed-byte verification for SectorDrifter. Installed model skill selection/natural-language routing, cross-device/provider parity, native no-write hosts and physical power-loss remain NOT RUN. A separately orchestrated synthetic Drive round trip is bounded connector evidence, not an installed automatic cloud adapter. Process-exit/ZIP evidence is separate from physical failure. The detailed Phase6 matrix is retained in the development checkout. |
| RELEASE | Phase 7 | SectorDrifter 0.1.0-rc.1 is a release candidate with an explicit content inventory. Publisher: Sector Drifter; contact: sectordrifter.support@gmail.com. Selected channels: OpenAI Plugin Directory and a free GitHub beta; repository kirchhoff23/SectorDrifter was created on 2026-12-13. The engineering content assessment is documented; public policy URL verification, OpenAI portal access and packaged publication remain pending. See CONTENT_LICENSES.md and release-policy.json at the package root. Real play is deferred by the user until after publication. |

Phase4 narrative consequence schedules remain authored GM policy, separate from
schema5 faction assets/turns and spacecraft travel/economy. Full GM SaveSet archives contain private state; player-context exports
are explicitly non-mechanical and cannot resume authoritative mechanics.
