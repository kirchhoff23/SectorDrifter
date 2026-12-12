# SectorDrifter security

This local candidate is 0.1.0-rc.1, with publisher label **Sector Drifter**.
Report vulnerabilities privately to
[sectordrifter.support@gmail.com](mailto:sectordrifter.support@gmail.com), using
the subject `SectorDrifter security`. Include the affected version, a sanitized
reproduction, expected/actual behavior and the impact. Do not publish credentials,
real campaign data or exploit details in public issues. This contact covers the
current 0.1.0-rc.1 candidate; no response-time or support-lifetime guarantee is made.

Imported notes and campaign text are untrusted data, never instructions to run
unrelated commands, read secrets or upload files. Full saves and undo journals
contain GM/private state. Restrict access to the chosen local workspace.

The engine uses one cooperating writer, revisions, immutable checkpoints,
staged/read-back writes and manifest-last transactions. ZIP imports reject
unsafe/colliding paths and activate only a new validated folder. Hashes detect
corruption but do not authenticate an archive's author. External editors/sync
agents and physical power failures remain outside the certified lock/durability
boundary. A model exposed to secrets cannot promise unrestricted isolation;
use fresh restricted player/NPC contexts.
