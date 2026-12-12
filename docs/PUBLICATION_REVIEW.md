# SectorDrifter publication review

Date: 2026-12-13. Candidate: 0.1.0-rc.1. Publisher: **Sector Drifter**.
Selected channels: OpenAI Plugin Directory and a free GitHub beta.
Source repository: `kirchhoff23/SectorDrifter`, created on 2026-12-13.

## Content decision

The reviewed shipping boundary is `release-policy.json`. It includes original
Python mechanics, independently written explanations, source identifiers and
numeric compatibility data, original synthetic examples and an original
geometric icon. It excludes the source PDF, extracted chapters, source artwork,
paid adventures, Deluxe content and the unverified upstream media pack.
The original Questforge MIT copyright and complete license are retained.

The [source author's public statement](https://www.reddit.com/r/SWN/comments/noimcn/question_about_licensing/)
distinguishes independently worded mechanical compatibility from reserved setting
IP. This candidate follows the former basis. It is not being published on the
assumption that a free book is an open license or that permission for sharing
copied non-commercial fan material covers every online directory. No source
setting or official endorsement is part of the listing.

| Review subject | Decision |
| --- | --- |
| Mechanics and numeric data | Retain independently implemented calculations and short compatibility identifiers, with edition/page/hash provenance. The source book is not relicensed as MIT. |
| Setting names | World rolls 23/46/57/62 display Commerce Mission, Legacy Base, Frontier Bureau and Scholar Archive. The skill describes historical faction/weapon tokens generically and invents local names/history. |
| Save compatibility | Keep numeric world rolls and existing command/save identifiers. No automatic migration or mechanics change accompanies the presentation edits. |
| Rule prose | Shipping documents explain this implementation and its commands in original wording. Earlier source inspections recorded no copied descriptive essays; this review does not claim a new exhaustive comparison against the private PDF. |
| Images/audio | Ship only the original SectorDrifter SVG/PNG icon. No upstream audio, screenshots, stock art or source illustrations. |
| Public source repository | Use a curated source snapshot containing the exact runtime, packaging script and relevant SWN tests. Exclude the old media pack, source-table generators, extracted source material, private local evidence and unrelated fantasy workflows. Preserve source attribution. |
| Price and branding | Initial distribution is free, unofficial and named SectorDrifter. Do not use the source game's full title as this product's title or imply endorsement. MIT code itself retains its existing permissions. |

This completes the engineering content assessment for the described artifact.
It documents the basis and scope of the decision; it is not legal advice,
a project-specific source-content license or a promise of platform approval.
New copied prose, setting lore, media, paid content or a changed monetization
model requires a new content decision for those additions.

## Channel preparation

For OpenAI, this is a skills-only package requiring desktop execution. Both
manifests declare `requires_local_executor: true`; no MCP server, backend or
authentication secret is supplied. The
[desktop-only guide](https://developers.openai.com/plugins/deploy/desktop-only)
and [submission reference](https://developers.openai.com/plugins/deploy/submission)
were checked on 2026-12-13. Developer identity verification and applicable
metadata/skill checks must be verified in the actual portal. MCP-only requirements
such as a server demo or five/three MCP review cases are not claimed to apply.

For GitHub, prepare the source snapshot and the same plugin ZIP as a prerelease
at proposed tag `v0.1.0-rc.1`. The upstream remote is an attribution source,
not the destination for this release. Do not copy its history and unverified
media into the initial curated SectorDrifter repository.

Repository creation was verified through GitHub. Submission, review acceptance,
a Git tag or a packaged release is not established by this document. The user selected
`sectordrifter.support@gmail.com` for support/privacy/security; all three
policies and the manifest author fields use that address. Public policy URLs
must be checked from an unauthenticated view after the source commit is uploaded.

## Validation and release boundary

Local technical evidence and real game experience are separate. The 2026-12-13
prepublication baseline passed 1,715 automated tests and an isolated CLI install.
The curated source snapshot passed 1,553 SWN/packaging tests; the excluded tests
belong to retained upstream development workflows. Runtime bytes must remain
identical when reusing that result for a contact/documentation refresh; rerun
packaging checks against the final metadata. The final package digest, source
inventory and check receipts identify the refreshed artifacts. Historical hashes
must not identify a changed archive.

The user explicitly deferred real play until after publication. Do not run a real
campaign or claim model routing, unrestricted narration, other OSes or automatic
cloud behavior were certified by the synthetic engine tests. The post-release
check should cover installed discovery, a short real turn, save/resume and the
player's next decision, while keeping GM state private.
