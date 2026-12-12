# Install and play SectorDrifter

Release candidate: 0.1.0-rc.1. Local Windows/Python is the verified engine surface.
The runtime uses Python 3.12+ and its standard library. No pip install, rulebook
upload, API key, network download, backend or campaign database is required.
Use an actual Python executable if a WindowsApps `python` alias cannot launch.

## Unpack and start

Extract the candidate ZIP into a new folder. It contains root `plugin.json`, a
matching `.codex-plugin/plugin.json` compatibility manifest, one
`skills/sectordrifter` skill, supported Python/data and these runtime documents.
It excludes upstream fantasy skills/primers, screenshots, music, dev dependencies,
private campaigns, tests and engineering logs.

From that folder, run:

```sh
python scripts/swn_campaign.py --help
python scripts/swn_campaign.py options unused
python scripts/swn_campaign.py draft unused
```

Copy/edit `templates/swn-start.json`: set a stable campaign ID, campaign name,
current ISO date, character ID and desired hero. The full editable specification
is documented in `swn-characters.md`; `draft` proposes legal quick choices.
The file is a character/bootstrap example, not a fixed story premise.

```sh
python scripts/swn_campaign.py start campaigns/first --input templates/swn-start.json
python scripts/swn_campaign.py inspect campaigns/first
python scripts/swn_campaign.py checkpoint campaigns/first --id before-play
```

`start` refuses an existing campaign folder. Choose a new path for a different
campaign. Inspection is private GM data; show a concise hero summary and fresh
player context rather than dumping it into the player's reply. The SectorDrifter
skill should create an original actionable situation in the player's language.

## Local plugin installation

The supported package layout and local-marketplace format were checked against
[OpenAI's packaging guide](https://developers.openai.com/plugins/build/plugins)
on 2026-12-09. Local catalog installation differs from a public directory upload.
Place the extracted package under `plugins/sectordrifter` inside a selected
local marketplace root, and create `.agents/plugins/marketplace.json` there:

```json
{
  "name": "sectordrifter-local",
  "plugins": [{
    "name": "sectordrifter",
    "source": {"source": "local", "path": "./plugins/sectordrifter"},
    "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
    "category": "Entertainment"
  }]
}
```

The source path is relative to that marketplace root. With a compatible Codex
CLI, inspect `codex plugin --help` first, then:

```sh
codex plugin marketplace add PATH-TO-LOCAL-MARKETPLACE
codex plugin add sectordrifter@sectordrifter-local
codex plugin list --marketplace sectordrifter-local --json
```

Use the local desktop Plugins surface where that is your installation route,
then begin a new chat for discovery. Ask: `Use $sectordrifter to create a quick
solo science-fiction hero and begin.` Files extracted beside a chat do not by
themselves prove installed skill discovery. Installation verification, actual
Python command execution and model routing must be reported separately.
No remote MCP server or authentication credentials are supplied by this plugin.

## Progress through supported systems

Character campaigns begin at mechanics schema2. Create all initial party
members first. Explicitly activate ground/schema3, story/schema4, then
space/schema5 when needed; no silent upgrade or D&D conversion is performed.
Use the exact request shapes in `swn-ground-play.md`,
`swn-campaign-intelligence.md` and `swn-space.md`. Read `OPEN_COVERAGE.md` before
selecting special options; an acquisition catalog is not effect execution.

Use the current revision/time and a stable new command ID for a new action.
Retry an uncertain command with the identical ID/request. Receipts determine
resource effects. Let the player leave hooks; derive NPC speech from its own
knowledge and player narration from a fresh `story-export`.

## Private saves and resume

```sh
python scripts/swn_campaign.py export-save campaigns/first --archive private-save.zip
python scripts/swn_campaign.py import-save campaigns/resumed --archive private-save.zip
python scripts/swn_campaign.py verify-save campaigns/resumed
python scripts/swn_campaign.py inspect campaigns/resumed
```

The ZIP output must be a new path outside the campaign. Import requires a new
folder and validates staged paths, sealed hashes, lineage, identity and
checkpoints before activation. In a new GM chat, compare the campaign/revision,
clock and next decision, then obtain a fresh player context and continue.
Full ZIPs contain GM secrets; a `story-export` is a filtered summary and cannot
resume authoritative mechanics. Keep `questforge.json` as the compatibility
storage filename. No real campaign migration occurs during installation.

If a transaction journal blocks play, first stop that writer, then use
`recover CAMPAIGN`; read `swn-reliability.md` for corrupt undo, conflicts and
private temporary-file cleanup. Preserve independent backups. Do not silently
pick a divergent branch. Optional media is separate from canonical success.
Cloud providers, native no-write hosts, other OSes and unrestricted narration
are not certified by the local engine tests. Without writable tools, report an
unsaved conversation ledger rather than created files or executed mechanics.
