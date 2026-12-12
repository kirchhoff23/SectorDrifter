"""Validated SWN SaveSet transport; archives are private GM state."""

import hashlib
import json
import os
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

from . import storage

MAX_FILES = 10000
MAX_BYTES = 256 * 1024 * 1024


def verify(root):
    """Verify a sealed transport, including prose and checkpoint hashes."""
    root = Path(root)
    state = storage.load(root)
    saves = storage.saves()
    manifest = saves.read_manifest(root)
    snapshot = manifest.get("storage", {}).get("snapshot")
    if not isinstance(snapshot, dict):
        raise ValueError("Missing sealed SaveSet snapshot")
    history = manifest["storage"].get("history")
    if (
        type(snapshot.get("revision")) is not int
        or snapshot["revision"] < 1
        or not isinstance(history, list)
        or not all(isinstance(entry, dict) for entry in history)
        or {"saveId": snapshot.get("saveId"), "revision": snapshot["revision"]}
        not in history
        or snapshot.get("session") != manifest.get("currentSession")
        or snapshot.get("scene") != manifest.get("currentScene")
    ):
        raise ValueError("Invalid SaveSet lineage metadata")
    profile = snapshot.get("profile")
    if profile not in saves.PROFILES:
        raise ValueError("Invalid SaveSet profile")
    records = saves.file_records(root, profile)
    if records != snapshot.get("files"):
        raise ValueError("SaveSet inventory/hash mismatch")
    seed = dict(
        campaignId=manifest["campaignId"],
        parentSaveId=snapshot.get("parentSaveId"),
        revision=snapshot.get("revision"),
        profile=profile,
        session=manifest.get("currentSession"),
        scene=manifest.get("currentScene"),
        files=records,
    )
    digest = hashlib.sha256(
        json.dumps(
            seed, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()
    if digest != snapshot.get("saveId"):
        raise ValueError("SaveSet lineage hash mismatch")
    for path in (root / "checkpoints").glob("*.swn.json"):
        checkpoint = storage.decode(json.loads(path.read_bytes()))
        saved = json.loads(checkpoint["game-state.json"])
        if saved["campaign_id"] != state["campaign_id"]:
            raise ValueError("Foreign campaign checkpoint")
    return dict(
        status="verified",
        campaign_id=state["campaign_id"],
        revision=state["revision"],
        save_id=digest,
        profile=profile,
        canonical_files=len(storage.inventory(root)),
        private_gm_save=True,
    )


def archive_entries(archive, stage):
    """Validate the entire namespace before extracting even one entry."""
    entries = archive.infolist()
    if (
        len(entries) > MAX_FILES
        or sum(e.file_size for e in entries) > MAX_BYTES
    ):
        raise ValueError("SaveSet exceeds transport limits")
    names = {}
    files = set()
    for entry in entries:
        name = entry.filename.rstrip("/") if entry.is_dir() else entry.filename
        storage.safe_path(stage, name)
        folded = name.casefold()
        if folded in names:
            raise ValueError("Duplicate/case-colliding archive path")
        names[folded] = name
        mode = entry.external_attr >> 16
        if stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise ValueError("Archive links/special files are forbidden")
        if entry.flag_bits & 1:
            raise ValueError("Encrypted SaveSet is unsupported")
        if not entry.is_dir():
            if storage.saves().classify_file(name) == "excluded":
                raise ValueError("Non-SaveSet archive file")
            files.add(folded)
    # Include implicit parent directories in collision checks (Windows too).
    parents = {}
    for name in names.values():
        for parent in Path(name).parents:
            if parent == Path("."):
                continue
            text = parent.as_posix()
            key = text.casefold()
            if key in files or (key in parents and parents[key] != text):
                raise ValueError("Archive file/directory or case collision")
            if key in names and names[key] != text:
                raise ValueError("Archive directory case collision")
            parents[key] = text
    for entry in entries:
        name = entry.filename.rstrip("/") if entry.is_dir() else entry.filename
        if entry.is_dir() and not any(
            f.startswith(name.casefold() + "/") for f in files
        ):
            if not (
                name in storage.saves().REQUIRED_DIRECTORIES
                or storage.saves().classify_file(name + "/empty.md")
                in ("canonical", "media")
            ):
                raise ValueError("Unexpected empty archive directory")
    return entries


def import_save(archive_path, destination):
    """Stage, validate/read back, then expose a new folder; never overwrite."""
    root = Path(destination).absolute()
    storage.safe_path(root.parent, root.name)
    storage.available(root)
    if root.exists():
        raise FileExistsError("Import requires a new campaign folder")
    root.parent.mkdir(parents=True, exist_ok=True)
    journal = storage.transaction_path(root)
    journal.mkdir()
    stage = journal / "stage"
    stage.mkdir()
    try:
        with zipfile.ZipFile(archive_path) as archive:
            entries = archive_entries(archive, stage)
            for entry in entries:
                name = entry.filename.rstrip("/")
                target = storage.safe_path(stage, name)
                if entry.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    storage.atomic(target, archive.read(entry))
        receipt = verify(stage)
        # A concurrent importer cannot share this lock. Never replace a folder.
        if root.exists():
            raise FileExistsError("Import destination appeared during staging")
        os.rename(stage, root)
    finally:
        shutil.rmtree(journal)
    return dict(receipt, status="imported")


def export_save(root, output):
    """Freeze canonical bytes under the writer lock; optional media is separate."""
    root, output = Path(root).absolute(), Path(output).absolute()
    storage.safe_path(output.parent, output.name)
    if output.is_relative_to(root) or output.exists():
        raise ValueError("Export requires a new path outside the campaign")
    storage.load(root)
    journal = storage.transaction_path(root)
    journal.mkdir()
    stage = journal / "stage"
    try:
        storage.materialize(stage, storage.inventory(root))
        for path in (root / "checkpoints").rglob("*"):
            if path.is_file():
                name = path.relative_to(root).as_posix()
                storage.safe_path(root, name)
                storage.atomic(
                    storage.safe_path(stage, name), path.read_bytes()
                )
        output.parent.mkdir(parents=True, exist_ok=True)
        # The upstream builder commits its manifest last in this private stage.
        with tempfile.TemporaryDirectory(dir=journal) as temporary:
            candidate = Path(temporary) / "save.zip"
            storage.saves().build_portable_archive(stage, candidate)
            verify(stage)
            # Publish exclusively on the destination volume. Windows rename
            # refuses existing files; POSIX needs link to avoid replacement.
            fd, name = tempfile.mkstemp(
                prefix=".swn-export-", dir=output.parent
            )
            os.close(fd)
            temporary = Path(name)
            try:
                expected = candidate.read_bytes()
                storage.atomic(temporary, expected)
                if os.name == "nt":
                    os.rename(temporary, output)
                else:
                    os.link(temporary, output)
                if output.read_bytes() != expected:
                    raise OSError("Export readback failed")
            finally:
                temporary.unlink(missing_ok=True)
        return dict(
            verify(stage),
            status="exported",
            sha256=storage.saves().sha256_file(output),
            media="not included; canonical save only",
        )
    finally:
        shutil.rmtree(journal)
