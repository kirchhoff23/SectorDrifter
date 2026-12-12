"""Explicit SWN entry point; upstream D&D quick-start is not a SWN adapter."""

import argparse
import json
import zipfile
from pathlib import Path

if __package__:
    from .swn import storage
    from .swn.checks import skill_check
else:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.swn import storage
    from scripts.swn.checks import skill_check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation",
        choices=(
            "init",
            "inspect",
            "checkpoint",
            "restore",
            "recover",
            "command",
            "check",
            "start",
            "draft",
            "options",
            "character",
            "sheet",
            "ground-preview",
            "ground",
            "story",
            "story-view",
            "story-export",
            "story-resume",
            "space",
            "ship-design",
            "space-options",
            "export-save",
            "import-save",
            "verify-save",
        ),
    )
    parser.add_argument("campaign", type=Path)
    parser.add_argument("--input", type=Path, help="JSON state or request")
    parser.add_argument("--name")
    parser.add_argument("--date", help="Explicit ISO initialization date")
    parser.add_argument("--id")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--archive", type=Path, help="Private GM SaveSet ZIP")
    args = parser.parse_args()
    try:
        payload = json.loads(args.input.read_bytes()) if args.input else None
        if args.operation in ("export-save", "import-save", "verify-save"):
            from scripts.swn import portable

            if args.operation == "verify-save":
                result = portable.verify(args.campaign)
            elif args.archive is None:
                raise ValueError("--archive is required")
            elif args.operation == "export-save":
                result = portable.export_save(args.campaign, args.archive)
            else:
                result = portable.import_save(args.archive, args.campaign)
        elif args.operation in ("space", "ship-design", "space-options"):
            if __package__:
                from .swn import space, ships
            else:
                from scripts.swn import space, ships
            if args.operation == "space":
                result = space.execute(args.campaign, args.id, payload)
            elif args.operation == "ship-design":
                result = ships.design(payload)
            else:
                result = ships.options()
        elif args.operation in (
            "story",
            "story-view",
            "story-export",
            "story-resume",
        ):
            if __package__:
                from .swn import story, views
            else:
                from scripts.swn import story, views
            if args.operation == "story":
                result = story.execute(args.campaign, args.id, payload)
            elif args.operation == "story-resume":
                result = views.resume_packet(payload)
            elif args.operation == "story-export":
                if payload is not None:
                    raise ValueError(
                        "Player export takes no input; full SaveSet is GM-only"
                    )
                result = views.packet(storage.load(args.campaign))
            else:
                from scripts.swn.state import fields

                fields(payload, "audience npc")
                result = views.context(
                    storage.load(args.campaign),
                    payload["audience"],
                    payload["npc"],
                )
        elif args.operation == "ground":
            if __package__:
                from .swn.play import execute
            else:
                from scripts.swn.play import execute
            result = execute(args.campaign, args.id, payload)
        elif args.operation == "ground-preview":
            if __package__:
                from .swn.ground import preview
            else:
                from scripts.swn.ground import preview
            result = preview(payload)
        elif args.operation in (
            "start",
            "draft",
            "options",
            "character",
            "sheet",
        ):
            if __package__:
                from .swn import character_commands, characters
            else:
                from scripts.swn import character_commands, characters
            if args.operation == "start":
                result = character_commands.start(args.campaign, payload)
            elif args.operation == "draft":
                result = (
                    characters.quick_spec(**payload)
                    if payload
                    else characters.quick_spec()
                )
            elif args.operation == "options":
                result = characters.options()
            elif args.operation == "character":
                result = character_commands.execute(
                    args.campaign, args.id, payload
                )
            else:
                result = character_commands.sheet(
                    storage.load(args.campaign)["characters"][
                        payload["character"]
                    ]
                )
        elif args.operation == "init":
            result = storage.initialize(
                args.campaign, args.name, payload, args.date
            )
        elif args.operation == "inspect":
            result = storage.load(args.campaign)
        elif args.operation == "checkpoint":
            result = storage.checkpoint(args.campaign, args.id)
        elif args.operation == "restore":
            result = storage.restore(args.campaign, args.id, args.revision)
        elif args.operation == "recover":
            result = storage.recover(args.campaign)
        elif args.operation == "command":
            result = storage.execute(args.campaign, args.id, payload)
        else:
            result = skill_check(payload)
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        zipfile.BadZipFile,
    ) as error:
        parser.exit(2, f"SWN rejected: {error}\n")
    # JSON escapes preserve Unicode under Windows legacy redirected codepages.
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
