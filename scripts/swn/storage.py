"""Recoverable canonical transactions layered over upstream SaveSet."""

import base64
import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import date
from pathlib import Path, PurePosixPath

from .state import validate


def saves():
    # Lazy import avoids the SaveSet validator adapter's import cycle.
    from .. import campaign_save

    return campaign_save


def encode(value):
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode("utf-8")


def transaction_path(root):
    return root.parent / ("." + root.name + ".swn-transaction")


def available(root):
    if transaction_path(root).exists():
        raise ValueError(
            "Interrupted/active SWN transaction; stop writer and recover"
        )


def safe_path(root, name):
    if type(name) is not str:
        raise ValueError("Path must be a string")
    path = PurePosixPath(name)
    if (
        not name
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or ":" in name
        or path.as_posix() != name
        or any(part.endswith((".", " ")) for part in path.parts)
        or any(ord(char) < 32 or char in '<>"|?*' for char in name)
        or any(
            part.split(".")[0].upper()
            in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
            or re.fullmatch(r"(?:COM|LPT)[1-9¹²³]", part.split(".")[0], re.I)
            for part in path.parts
        )
    ):
        raise ValueError("Unsafe canonical path")
    target = root.joinpath(*path.parts)
    for ancestor in [target, *target.parents]:
        if ancestor.is_symlink() or ancestor.is_junction():
            raise ValueError("Symlink in campaign path")
    return target


def canonical(name):
    return name == "questforge.json" or (
        saves().classify_file(name) == "canonical"
        and not name.startswith("checkpoints/")
    )


def inventory(root):
    result = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if canonical(name):
            safe_path(root, name)
            if path.is_file():
                result[name] = path.read_bytes()
    return result


def envelope(files):
    return {
        name: {
            "content": base64.b64encode(data).decode("ascii"),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        for name, data in files.items()
    }


def decode(payload):
    if type(payload) is not dict:
        raise ValueError("Invalid content inventory")
    result = {}
    folded = set()
    for name, record in payload.items():
        safe_path(Path("."), name)
        if not canonical(name) or name.casefold() in folded:
            raise ValueError("Invalid/duplicate canonical path")
        folded.add(name.casefold())
        if type(record) is not dict or set(record) != {"content", "sha256"}:
            raise ValueError("Invalid content record")
        data = base64.b64decode(record["content"], validate=True)
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError("Checkpoint content hash mismatch")
        result[name] = data
    validate_files(result)
    return result


def validate_files(files):
    required = saves().REQUIRED_FILES | {"questforge.json"}
    if not required <= files.keys():
        raise ValueError("Incomplete canonical inventory")
    state = json.loads(files["game-state.json"])
    validate(state)
    manifest = json.loads(files["questforge.json"])
    if (
        type(manifest) is not dict
        or manifest.get("schemaVersion") != 2
        or manifest.get("system") != "swn-revised-free"
        or manifest.get("campaignId") != state["campaign_id"]
    ):
        raise ValueError("Manifest/mechanics identity mismatch")
    if not isinstance(manifest.get("storage"), dict):
        raise ValueError("Invalid SaveSet storage metadata")


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".swn-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if Path(temporary).read_bytes() != data:
            raise OSError("Critical staged readback failed")
        os.replace(temporary, path)
        if path.read_bytes() != data:
            raise OSError("Critical readback failed")
    finally:
        Path(temporary).unlink(missing_ok=True)


def materialize(root, files):
    for directory in saves().REQUIRED_DIRECTORIES:
        (root / directory).mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        atomic(safe_path(root, name), data)


def inspect(root):
    validate_files(inventory(root))
    inspection = saves().inspect_campaign(
        root, include_media_inventory=False, _allow_swn_transaction=True
    )
    if not inspection.ok:
        raise ValueError(f"Invalid staged SaveSet: {inspection.issues}")


def load(root):
    root = Path(root).absolute()
    available(root)
    inspect(root)
    return json.loads((root / "game-state.json").read_bytes())


def initialize(root, name, state, day):
    """All caller inputs validate before any directory is created."""
    from ..campaign_memory import create_manifest

    validate(state)
    if type(name) is not str or not name.strip():
        raise ValueError("Campaign name required")
    parsed_day = date.fromisoformat(day)
    root = Path(root).absolute()
    safe_path(root.parent, root.name)
    available(root)
    if root.exists():
        raise FileExistsError(root)
    manifest = json.loads(create_manifest(name, parsed_day))
    manifest.update(campaignId=state["campaign_id"], system="swn-revised-free")
    files = {name: b"# SWN continuity\n" for name in saves().REQUIRED_FILES}
    files["campaign-state.md"] = (
        b"# Derived summary; game-state.json is authoritative\n"
    )
    files["game-state.json"] = encode(state)
    files["questforge.json"] = encode(manifest)
    validate_files(files)
    root.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".swn-start-", dir=root.parent))
    try:
        materialize(stage, files)
        inspect(stage)
        saves().record_local_save(stage)
        inspect(stage)
        os.rename(stage, root)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return state


def recover(root):
    """Only invoke after confirming that the interrupted writer has stopped."""
    root = Path(root).absolute()
    journal = transaction_path(root)
    safe_path(root.parent, journal.name)
    if not journal.exists():
        return {"status": "no-recovery-needed"}
    marker = journal / "undo.json"
    safe_path(journal, "undo.json")
    if marker.exists():
        old = decode(json.loads(marker.read_bytes()))
        # No writes precede validation of the complete undo envelope.
        _apply(root, old)
        inspect(root)
    shutil.rmtree(journal)
    return {"status": "recovered"}


def _apply(root, target, fault=lambda point: None):
    current = inventory(root)
    for name in sorted(set(current) | set(target)):
        if name == "questforge.json":
            continue
        path = safe_path(root, name)
        if name in target:
            atomic(path, target[name])
        else:
            path.unlink(missing_ok=True)
        fault("after-file:" + name)
    fault("before-manifest")
    atomic(safe_path(root, "questforge.json"), target["questforge.json"])
    fault("after-manifest")


def commit(root, target, expected_revision, fault=lambda point: None):
    root = Path(root).absolute()
    available(root)
    validate_files(target)
    journal = transaction_path(root)
    journal.mkdir()  # Exclusive writer lock; never steal an existing lock.
    try:
        current = inventory(root)
        validate_files(current)
        state = json.loads(current["game-state.json"])
        if state["revision"] != expected_revision:
            raise ValueError("Stale revision")
        if (
            json.loads(target["game-state.json"])["campaign_id"]
            != state["campaign_id"]
        ):
            raise ValueError("Wrong campaign checkpoint/state")
        # Target always derives lineage from the live manifest, including restore.
        target = dict(target)
        target_manifest = json.loads(target["questforge.json"])
        target_manifest["storage"] = json.loads(current["questforge.json"])[
            "storage"
        ]
        target["questforge.json"] = encode(target_manifest)
        stage = journal / "stage"
        materialize(stage, target)
        # Checkpoint stores are portable, immutable history, outside rollback.
        # Their real hashes must still be represented in the new SaveSet.
        for path in (root / "checkpoints").rglob("*"):
            name = path.relative_to(root).as_posix()
            safe_path(root, name)
            if path.is_file():
                atomic(safe_path(stage, name), path.read_bytes())
        inspect(stage)
        fault("restore-validation")
        saves().record_local_save(stage)
        inspect(stage)
        target = inventory(stage)
        atomic(journal / "undo.json", encode(envelope(current)))
        fault("before-commit")
        _apply(root, target, fault)
        inspect(root)
    except Exception:
        recover(root)
        raise
    else:
        shutil.rmtree(journal)


def save(root, state, expected_revision, fault=lambda point: None):
    validate(state)
    current = load(root)
    if state["revision"] != expected_revision + 1:
        raise ValueError("Save must advance revision exactly once")
    target = inventory(Path(root))
    target["game-state.json"] = encode(state)
    if current["revision"] != expected_revision:
        raise ValueError("Stale revision")
    commit(root, target, expected_revision, fault)


def execute(root, command_id, request, fault=lambda point: None):
    from .state import command

    state = load(root)
    updated, result = command(state, command_id, request)
    if updated != state:
        save(root, updated, state["revision"], fault)
    return result


def checkpoint(root, checkpoint_id):
    load(root)
    if type(checkpoint_id) is not str or not re.fullmatch(
        r"[a-z0-9][a-z0-9_-]{0,63}", checkpoint_id
    ):
        raise ValueError("Checkpoint ID must be portable lowercase ASCII")
    root = Path(root).absolute()
    journal = transaction_path(root)
    journal.mkdir()
    try:
        path = safe_path(root, f"checkpoints/{checkpoint_id}.swn.json")
        if any(
            p.name.casefold() == path.name.casefold()
            for p in path.parent.iterdir()
        ):
            raise FileExistsError("Immutable checkpoint already exists")
        payload = encode(envelope(inventory(root)))
        decode(json.loads(payload))
        atomic(path, payload)
    finally:
        shutil.rmtree(journal)
    return {"checkpoint_id": checkpoint_id, "status": "created"}


def restore(root, checkpoint_id, expected_revision, fault=lambda point: None):
    load(root)
    if type(checkpoint_id) is not str or not re.fullmatch(
        r"[a-z0-9][a-z0-9_-]{0,63}", checkpoint_id
    ):
        raise ValueError("Unsafe checkpoint ID")
    path = safe_path(Path(root), f"checkpoints/{checkpoint_id}.swn.json")
    target = decode(json.loads(path.read_bytes()))
    state = json.loads(target["game-state.json"])
    state["revision"] = expected_revision + 1
    target["game-state.json"] = encode(state)
    commit(root, target, expected_revision, fault)
    return {
        "checkpoint_id": checkpoint_id,
        "revision": state["revision"],
        "status": "restored",
    }
