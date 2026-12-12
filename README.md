# SectorDrifter

Release candidate: 0.1.0-rc.1

An unofficial solo science-fiction campaign plugin with independently implemented
mechanics compatible with the supported scope of SWN Revised Free Edition.
Explore worlds, meet NPCs with distinct knowledge, fight on the ground, travel
by ship and advance factions while keeping recoverable local campaign state.

This is a release candidate derived from Questforge
1.3.1 by Adrián Melic; [Credits](CREDITS.md) preserves that attribution.
It is not an official release of SWN, Sine Nomine Publishing or OpenAI.

## Start locally

Use a writable local Codex workspace and Python 3.12 or later. No API key,
network download, pip install, uploaded rulebook, backend or database is needed.

```sh
python scripts/swn_campaign.py --help
python scripts/swn_campaign.py start campaigns/first --input templates/swn-start.json
python scripts/swn_campaign.py inspect campaigns/first
```

Before starting, copy/edit the example's campaign ID, name, ISO date and hero.
It contains a legal editable character, not a prepared adventure. Use the
`sectordrifter` skill to create an original situation and begin in your language.
[Installation and play](docs/install-and-play.md) covers local plugin installation,
explicit schema activation, supported commands, private ZIP transport and recovery.

## Supported scope

| Area | Candidate behavior |
| --- | --- |
| Characters | Supported human classes/partial pairs, backgrounds, foci, gear and advancement |
| Ground | Actor-bound checks, combat, injury/recovery and selected core psionic effects |
| Campaign | NPC beliefs/provenance, filtered contexts, constrained speech, situations and authored clocks |
| Space | Supported ships, crew/CP combat, seeded sectors, travel, expenses and faction turns |
| Saves | Revisioned commands, checkpoints, manifest-last transactions and validated private ZIP import/export |
| Verified host | Local Windows/Python and a separate Codex chat; see coverage for the exact evidence |

Read [Open coverage](docs/OPEN_COVERAGE.md) before choosing unsupported actions.
A catalog entry does not imply every special effect executes. Installed model
routing, cloud providers, other operating systems and unrestricted GM secrecy
are not certified. Optional images, galleries, 360 views and audio are separate;
this archive contains no starter media pack or fantasy rules primers.

## Privacy and licensing

Full saves contain GM secrets. Share a filtered `story-export` with players,
never the full private ZIP. Local play operates no SectorDrifter server.
[Privacy](PRIVACY.md), [support](SUPPORT.md), [security](SECURITY.md),
[terms](TERMS.md) and [content/license inventory](CONTENT_LICENSES.md) describe
storage, reporting and third-party boundaries. Software retains the MIT license;
SWN source material, names and trademarks are not relicensed as MIT.

Publisher: **Sector Drifter**. The selected channels are the OpenAI Plugin
Directory and a free GitHub beta. The source repository is
[kirchhoff23/SectorDrifter](https://github.com/kirchhoff23/SectorDrifter).
Public-directory submission, a release tag and a packaged release remain pending.
Support, privacy and security contact:
[sectordrifter.support@gmail.com](mailto:sectordrifter.support@gmail.com).
OpenAI account/portal verification and packaged publication remain pending.
The upstream remote remains the original author's repository and is
not a SectorDrifter publishing destination. Real game testing is deferred until
after publication; automated engine evidence does not certify model narration.
