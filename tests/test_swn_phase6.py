"""Synthetic transport, real process-death and Windows reliability cases."""

import copy
import json
import os
import stat
import subprocess
import sys
import zipfile
from pathlib import Path
from contextlib import nullcontext

import pytest

from scripts import campaign_save
from scripts.swn import portable, storage
from scripts.swn.state import new_state

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def campaign(tmp_path):
    root = tmp_path / "Kampanya İstanbul — 星"
    state = new_state("synthetic-reliability")
    state["characters"] = {"pc": dict(name="İpek 星", hp=6, credits=100)}
    state["next_decision"] = "Kapıyı aç mı, yörüngeye çık mı?"
    storage.initialize(root, "Synthetic Unicode", state, "2026-12-08")
    storage.checkpoint(root, "before")
    return root


def archive(campaign, tmp_path):
    output = tmp_path / "private-save.zip"
    portable.export_save(campaign, output)
    return output


def rewrite(source, destination, change):
    with zipfile.ZipFile(source) as z:
        entries = [(e, z.read(e)) for e in z.infolist()]
    with zipfile.ZipFile(destination, "w") as z:
        for info, data in change(entries):
            z.writestr(info, data)


def test_unicode_transport_exact_bytes_and_checkpoint(campaign, tmp_path):
    before = storage.inventory(campaign)
    source = archive(campaign, tmp_path)
    assert storage.inventory(campaign) == before
    destination = tmp_path / "Yeni sohbet 日本語"
    receipt = portable.import_save(source, destination)
    assert receipt["status"] == "imported" and receipt["private_gm_save"]
    assert storage.load(destination) == storage.load(campaign)
    for name, data in before.items():
        if name != "questforge.json":
            assert (destination / name).read_bytes() == data
    assert (destination / "checkpoints/before.swn.json").read_bytes() == (
        campaign / "checkpoints/before.swn.json"
    ).read_bytes()
    portable.verify(destination)
    result = storage.execute(
        destination,
        "continue",
        dict(expected_revision=0, at=10, character="pc", spend=5),
    )
    assert result["revision"] == 1
    assert storage.load(campaign)["revision"] == 0


def test_unicode_cli_under_legacy_windows_pipe_encoding(campaign):
    result = subprocess.run(
        [sys.executable, "scripts/swn_campaign.py", "inspect", str(campaign)],
        cwd=ROOT,
        capture_output=True,
        env=dict(os.environ, PYTHONIOENCODING="cp1254", PYTHONUTF8="0"),
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == storage.load(campaign)
    assert "İpek 星" == json.loads(result.stdout)["characters"]["pc"]["name"]


@pytest.mark.parametrize("name", sorted(campaign_save.REQUIRED_FILES))
def test_missing_canonical_blocks_load_and_import(campaign, tmp_path, name):
    source = archive(campaign, tmp_path)
    broken = tmp_path / "missing.zip"
    rewrite(
        source,
        broken,
        lambda entries: [e for e in entries if e[0].filename != name],
    )
    destination = tmp_path / "missing"
    with pytest.raises((ValueError, OSError)):
        portable.import_save(broken, destination)
    assert not destination.exists()
    (campaign / name).unlink()
    with pytest.raises((ValueError, OSError)):
        storage.load(campaign)


@pytest.mark.parametrize(
    "name",
    [
        "game-state.json",
        "questforge.json",
        "player-journal.md",
        "dm/adventure-spine.md",
        "checkpoints/before.swn.json",
    ],
)
def test_tampered_archives_never_activate(campaign, tmp_path, name):
    source = archive(campaign, tmp_path)
    broken = tmp_path / "tamper.zip"
    rewrite(
        source,
        broken,
        lambda entries: [
            (i, b"corrupt" if i.filename == name else d) for i, d in entries
        ],
    )
    with pytest.raises((ValueError, OSError)):
        portable.import_save(broken, tmp_path / "tampered")
    assert not (tmp_path / "tampered").exists()
    assert not storage.transaction_path(tmp_path / "tampered").exists()


@pytest.mark.parametrize(
    "name",
    [
        "../escape",
        "/absolute",
        "C:/escape",
        "dm/../escape",
        "dm\\escape",
        "dm/CON.txt",
        "dm/com1.md",
        "dm/LPT².txt",
        "dm/NUL",
        "dm/trailing.",
        "dm/trailing ",
        "dm/a:b",
        "dm/a?b",
        "dm/a*b",
        "dm/a|b",
        "dm/a<b",
        "dm/a\x01b",
        "dm//a",
        "dm/./a",
    ],
)
def test_windows_names_rejected_before_extraction(campaign, tmp_path, name):
    source = archive(campaign, tmp_path)
    broken = tmp_path / "unsafe.zip"
    rewrite(
        source,
        broken,
        lambda entries: [*entries, (zipfile.ZipInfo(name), b"bad")],
    )
    with pytest.raises(ValueError):
        portable.import_save(broken, tmp_path / "unsafe")
    assert not (tmp_path / "unsafe").exists()


@pytest.mark.parametrize(
    "names",
    [
        ("game-state.json",),
        ("GAME-state.json",),
        ("dm/Foo/a.md", "dm/foo/b.md"),
        ("dm/extra", "dm/extra/a.md"),
        ("DM/extra.md",),
        ("unrelated/payload.py",),
    ],
)
def test_collisions_and_unknown_files_rejected(campaign, tmp_path, names):
    source = archive(campaign, tmp_path)
    broken = tmp_path / "collision.zip"
    with (
        pytest.warns(UserWarning)
        if names == ("game-state.json",)
        else nullcontext()
    ):
        rewrite(
            source,
            broken,
            lambda entries: [
                *entries,
                *[(zipfile.ZipInfo(n), b"bad") for n in names],
            ],
        )
    with pytest.raises(ValueError):
        portable.import_save(broken, tmp_path / "collided")
    assert not (tmp_path / "collided").exists()


def test_archive_link_and_limits(campaign, tmp_path, monkeypatch):
    source = archive(campaign, tmp_path)
    link = zipfile.ZipInfo("dm/link")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    bad = tmp_path / "link.zip"
    rewrite(source, bad, lambda entries: [*entries, (link, b"../outside")])
    with pytest.raises(ValueError, match="links"):
        portable.import_save(bad, tmp_path / "link")
    monkeypatch.setattr(portable, "MAX_BYTES", 1)
    with pytest.raises(ValueError, match="limits"):
        portable.import_save(source, tmp_path / "huge")


def test_existing_destination_and_writer_preserved(campaign, tmp_path):
    source = archive(campaign, tmp_path)
    before = storage.inventory(campaign)
    with pytest.raises(FileExistsError):
        portable.import_save(source, campaign)
    lock = storage.transaction_path(campaign)
    lock.mkdir()
    marker = lock / "writer.txt"
    marker.write_text("live writer", encoding="utf-8")
    for operation in (
        lambda: portable.export_save(campaign, tmp_path / "other.zip"),
        lambda: portable.import_save(source, campaign),
    ):
        with pytest.raises(ValueError, match="transaction"):
            operation()
    assert marker.read_text() == "live writer"
    marker.unlink()
    lock.rmdir()
    assert storage.inventory(campaign) == before


POINTS = [
    "restore-validation",
    "before-commit",
    "after-file:game-state.json",
    "after-file:player-journal.md",
    "before-manifest",
    "after-manifest",
]


@pytest.mark.parametrize("operation", ["save", "restore"])
@pytest.mark.parametrize("point", POINTS)
def test_real_process_exit_recovery(campaign, operation, point):
    storage.execute(
        campaign,
        "first",
        dict(expected_revision=0, at=1, character="pc", spend=5),
    )
    before = storage.inventory(campaign)
    code = """
import os, sys
from pathlib import Path
from scripts.swn import storage
root = Path(sys.argv[1])
def fault(point):
    if point == sys.argv[3]:
        os._exit(73)
if sys.argv[2] == 'restore':
    storage.restore(root, 'before', 1, fault)
else:
    state = storage.load(root)
    state.update(revision=2, clock=2)
    storage.save(root, state, 1, fault)
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(campaign), operation, point],
        cwd=ROOT,
        capture_output=True,
    )
    assert result.returncode == 73, result.stderr
    with pytest.raises(ValueError, match="transaction"):
        storage.load(campaign)
    recovered = subprocess.run(
        [sys.executable, "scripts/swn_campaign.py", "recover", str(campaign)],
        cwd=ROOT,
        capture_output=True,
    )
    assert recovered.returncode == 0, recovered.stderr
    assert storage.inventory(campaign) == before
    assert storage.recover(campaign)["status"] == "no-recovery-needed"


def test_import_readback_failure_has_no_destination(
    campaign, tmp_path, monkeypatch
):
    source = archive(campaign, tmp_path)
    original = storage.atomic

    def failed(path, data):
        original(path, data)
        if path.name == "game-state.json":
            raise OSError("readback fault")

    monkeypatch.setattr(storage, "atomic", failed)
    with pytest.raises(OSError, match="readback"):
        portable.import_save(source, tmp_path / "failed")
    assert not (tmp_path / "failed").exists()


def test_divergent_clones_and_stale_writer_preserve_both(campaign, tmp_path):
    source = archive(campaign, tmp_path)
    clone = tmp_path / "clone"
    portable.import_save(source, clone)
    campaign_save.record_local_save(campaign)
    base = campaign_save.read_manifest(campaign)
    for root, spend in [(campaign, 5), (clone, 10)]:
        storage.execute(
            root,
            "branch",
            dict(expected_revision=0, at=1, character="pc", spend=spend),
        )
    before = [storage.inventory(r) for r in (campaign, clone)]
    local = campaign_save.read_manifest(campaign)
    remote = campaign_save.read_manifest(clone)
    campaign_save.validate_remote_before(
        local, dict(base["storage"]["snapshot"], campaignId=base["campaignId"])
    )
    with pytest.raises(ValueError, match="conflict|ancestor|diverged"):
        campaign_save.validate_remote_before(
            local,
            dict(
                remote["storage"]["snapshot"], campaignId=remote["campaignId"]
            ),
        )
    stale = copy.deepcopy(storage.load(campaign))
    stale.update(revision=1)
    with pytest.raises(ValueError, match="Stale"):
        storage.save(campaign, stale, 0)
    assert [storage.inventory(r) for r in (campaign, clone)] == before


def test_manifest_written_last_and_post_replace_readback(
    campaign, monkeypatch
):
    order = []
    original = storage.atomic

    def track(path, data):
        if path.is_relative_to(campaign):
            order.append(path.relative_to(campaign).as_posix())
        return original(path, data)

    monkeypatch.setattr(storage, "atomic", track)
    storage.execute(
        campaign,
        "write",
        dict(expected_revision=0, at=1, character="pc", spend=1),
    )
    assert order[-1] == "questforge.json"
    original_read = Path.read_bytes
    manifest = campaign / "questforge.json"

    def corrupt_read(path):
        if path == manifest:
            return b"readback corruption"
        return original_read(path)

    monkeypatch.setattr(Path, "read_bytes", corrupt_read)
    with pytest.raises(OSError, match="readback"):
        campaign_save.atomic_write_json(manifest, {"synthetic": True})


def test_media_failure_is_separate_from_canonical(campaign, tmp_path):
    (campaign / "images/assets").mkdir()
    (campaign / "images/assets/broken.png").write_bytes(b"not an image")
    source = archive(campaign, tmp_path)
    with zipfile.ZipFile(source) as z:
        assert "images/assets/broken.png" not in z.namelist()
    portable.import_save(source, tmp_path / "no-media")
    assert portable.verify(tmp_path / "no-media")["status"] == "verified"


@pytest.mark.parametrize("value", [[], None, {"storage": []}])
def test_bad_manifest_shape_is_clean_rejection(campaign, tmp_path, value):
    source = archive(campaign, tmp_path)
    broken = tmp_path / "manifest-shape.zip"

    def change(entries):
        for info, data in entries:
            if info.filename == "questforge.json":
                if isinstance(value, dict):
                    manifest = json.loads(data)
                    manifest.update(value)
                    data = storage.encode(manifest)
                else:
                    data = storage.encode(value)
            yield info, data

    rewrite(source, broken, change)
    with pytest.raises(ValueError):
        portable.import_save(broken, tmp_path / "bad-manifest")
    assert not (tmp_path / "bad-manifest").exists()


@pytest.mark.parametrize(
    "field,value", [("history", "invalid"), ("snapshot", None)]
)
def test_bad_lineage_is_clean_rejection(campaign, tmp_path, field, value):
    source = archive(campaign, tmp_path)
    broken = tmp_path / "lineage.zip"

    def change(entries):
        for info, data in entries:
            if info.filename == "questforge.json":
                manifest = json.loads(data)
                manifest["storage"][field] = value
                data = storage.encode(manifest)
            yield info, data

    rewrite(source, broken, change)
    with pytest.raises(ValueError):
        portable.import_save(broken, tmp_path / "bad-lineage")


def test_racing_export_destination_is_never_overwritten(
    campaign, tmp_path, monkeypatch
):
    output = tmp_path / "racing.zip"
    original_rename, original_link = portable.os.rename, portable.os.link

    def race(original):
        def publish(source, destination):
            if Path(destination) == output:
                output.write_bytes(b"competing export")
            return original(source, destination)

        return publish

    monkeypatch.setattr(portable.os, "rename", race(original_rename))
    monkeypatch.setattr(portable.os, "link", race(original_link))
    with pytest.raises(FileExistsError):
        portable.export_save(campaign, output)
    assert output.read_bytes() == b"competing export"
    assert storage.load(campaign)["revision"] == 0


def test_live_competing_process_cannot_write(campaign):
    # Keep one real writer alive while a second process tries the same root.
    code = """
import sys
from pathlib import Path
from scripts.swn import storage
lock = storage.transaction_path(Path(sys.argv[1]))
lock.mkdir()
print('locked', flush=True)
sys.stdin.readline()
lock.rmdir()
"""
    writer = subprocess.Popen(
        [sys.executable, "-c", code, str(campaign)],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert writer.stdout.readline().strip() == "locked"
        blocked = subprocess.run(
            [
                sys.executable,
                "scripts/swn_campaign.py",
                "checkpoint",
                str(campaign),
                "--id",
                "competing",
            ],
            cwd=ROOT,
            capture_output=True,
        )
        assert blocked.returncode == 2 and b"transaction" in blocked.stderr
        assert not (campaign / "checkpoints/competing.swn.json").exists()
    finally:
        writer.communicate("stop\n", timeout=10)
    assert writer.returncode == 0
    assert storage.load(campaign)["revision"] == 0


@pytest.mark.parametrize("operation", ["import", "export"])
@pytest.mark.parametrize(
    "point", ["staged-file", "before-activation", "after-activation"]
)
def test_real_transport_process_exit(campaign, tmp_path, operation, point):
    source = archive(campaign, tmp_path)
    destination = tmp_path / "interrupted-import"
    output = tmp_path / "interrupted-export.zip"
    before = storage.inventory(campaign)
    code = """
import os, sys
from pathlib import Path
from scripts.swn import portable, storage
campaign, source, destination, output = map(Path, sys.argv[1:5])
operation, point = sys.argv[5:7]
atomic, rename, link = storage.atomic, os.rename, os.link
def write(path, data):
    atomic(path, data)
    if point == 'staged-file' and path.name == 'game-state.json':
        os._exit(74)
def publish(original):
    def wrapped(src, dst):
        activation = Path(dst) == (destination if operation == 'import' else output)
        if activation and point == 'before-activation':
            os._exit(74)
        result = original(src, dst)
        if activation and point == 'after-activation':
            os._exit(74)
        return result
    return wrapped
storage.atomic = write
os.rename, os.link = publish(rename), publish(link)
if operation == 'import':
    portable.import_save(source, destination)
else:
    portable.export_save(campaign, output)
"""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            code,
            str(campaign),
            str(source),
            str(destination),
            str(output),
            operation,
            point,
        ],
        cwd=ROOT,
        capture_output=True,
    )
    assert result.returncode == 74, result.stderr
    locked_root = destination if operation == "import" else campaign
    assert storage.transaction_path(locked_root).exists()
    storage.recover(locked_root)
    assert storage.inventory(campaign) == before
    assert storage.recover(locked_root)["status"] == "no-recovery-needed"
    if operation == "import":
        assert destination.exists() == (point == "after-activation")
        if destination.exists():
            portable.verify(destination)
            assert storage.load(destination) == storage.load(campaign)
    elif output.exists():
        portable.import_save(output, tmp_path / "export-recovered")
        assert storage.load(tmp_path / "export-recovered") == storage.load(
            campaign
        )
