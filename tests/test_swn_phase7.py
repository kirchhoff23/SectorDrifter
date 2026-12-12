"""Release-boundary regressions; synthetic development copies only."""

import json
import shutil
from pathlib import Path

import pytest

from scripts.package_plugin import release_files, validate_release_files

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def checkout(tmp_path):
    for path in release_files(ROOT):
        dest = tmp_path / path.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    dest = tmp_path / "submission/test-cases.md"
    dest.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "submission/test-cases.md", dest)
    return tmp_path


def change(root, name, mutate):
    path = root / name
    value = json.loads(path.read_bytes())
    mutate(value)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_unreviewed_runtime_file_blocks_package(checkout):
    (checkout / "scripts/swn/unreviewed.py").write_text(
        "# Unreviewed", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="inventory"):
        validate_release_files(checkout, release_files(checkout))


def test_unverified_media_cannot_enter_candidate(checkout):
    media = checkout / "assets/audio/unknown.mp3"
    media.parent.mkdir(parents=True)
    media.write_bytes(b"not licensed audio")
    assert media not in release_files(checkout)
    validate_release_files(checkout, release_files(checkout))


@pytest.mark.parametrize(
    "name", ["plugin.json", ".codex-plugin/plugin.json", "release-policy.json"]
)
def test_version_mismatch_blocks_package(checkout, name):
    change(checkout, name, lambda v: v.update(version="9.9.9"))
    with pytest.raises(ValueError, match="mismatch"):
        validate_release_files(checkout, release_files(checkout))


def test_missing_rights_basis_blocks_package(checkout):
    change(
        checkout,
        "release-policy.json",
        lambda v: v["content"][0].update(rights_basis=""),
    )
    with pytest.raises(ValueError, match="content review"):
        validate_release_files(checkout, release_files(checkout))


def test_duplicate_inventory_entry_blocks_package(checkout):
    change(
        checkout,
        "release-policy.json",
        lambda v: v["files"].append(v["files"][0]),
    )
    with pytest.raises(ValueError, match="content review"):
        validate_release_files(checkout, release_files(checkout))


def test_private_extra_file_is_rejected(checkout):
    secret = checkout / "campaigns/private.md"
    secret.parent.mkdir()
    secret.write_text("Synthetic private fixture", encoding="utf-8")
    with pytest.raises(ValueError):
        validate_release_files(checkout, [*release_files(checkout), secret])


def test_generic_world_labels_preserve_source_roll_ids():
    from scripts.swn.ships import DATA

    tags = DATA["world_tags"]
    assert [row["roll"] for row in tags] == list(range(1, 101))
    assert tags[45]["name"] == "Legacy Base"
    assert tags[56]["name"] == "Frontier Bureau"
    assert "generic display alias" in tags[45]["source"]["treatment"]
