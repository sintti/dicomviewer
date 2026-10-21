"""SRS-044 — the release script ``packaging/release/publish_update.py`` (Unit).

The script is where the signing key is used, so what it checks before it signs
is what stands between a wrong file and a signed manifest. Nothing here runs
``gh`` or touches the network: the GitHub steps are replaced by recorders.

TC-UPD-36 .. TC-UPD-44.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from dicomviewer.update import keys
from dicomviewer.update.manifest import parse_envelope, public_key_text
from packaging_meta import REPO_ROOT

SCRIPT = REPO_ROOT / "packaging" / "release" / "publish_update.py"
TAG = "v1.3.0"
CHANNEL = "example/channel"


@pytest.fixture(scope="module")
def publish():
    spec = importlib.util.spec_from_file_location("publish_update", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_release(directory, version="1.3.0", *, sums=True, skip=(), corrupt=()):
    """The files the CI draft holds: three installers, a zip, and checksums."""
    names = [pattern.format(version=version) for pattern in (
        "DICOMViewer-{version}-windows-x64-setup.exe",
        "DICOMViewer-{version}-macos-arm64.dmg",
        "DICOMViewer-{version}-macos-x86_64.dmg",
        "DICOMViewer-{version}-windows-x64-portable.zip")]
    lines = []
    for name in names:
        data = f"contents of {name}".encode()
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
        if name in skip:
            continue
        (directory / name).write_bytes(data + (b"!" if name in corrupt else b""))
    if sums:
        (directory / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8")
    return names


@pytest.fixture
def release(tmp_path):
    directory = tmp_path / "release"
    directory.mkdir()
    write_release(directory)
    return directory


@pytest.fixture
def key(monkeypatch):
    """A fresh signing key that the app 'carries', as after step 1a."""
    private = Ed25519PrivateKey.generate()
    monkeypatch.setattr(keys, "PUBLIC_KEYS", (public_key_text(private),))
    return private


# ── TC-UPD-36 ────────────────────────────────────────────────────────────────

def test_TC_UPD_36_generated_key_round_trips(publish, tmp_path):
    """AC-044-7 — the printed line is the public half of the key written."""
    path = tmp_path / "config" / "key.pem"
    line = publish.generate_key(path)
    loaded = publish.load_key(path)

    assert public_key_text(loaded) == line
    assert len(base64.b64decode(line, validate=True)) == 32
    assert b"PRIVATE KEY" in path.read_bytes()


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_TC_UPD_36_key_file_is_private(publish, tmp_path):
    """SRS-044 key custody — owner read/write only."""
    path = tmp_path / "key.pem"
    publish.generate_key(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_TC_UPD_36_existing_key_is_never_overwritten(publish, tmp_path):
    """SRS-044 key custody — a second run must not strand installed copies."""
    path = tmp_path / "key.pem"
    first = publish.generate_key(path)
    before = path.read_bytes()

    with pytest.raises(publish.PublishError, match="already exists"):
        publish.generate_key(path)
    assert path.read_bytes() == before
    assert public_key_text(publish.load_key(path)) == first


def test_TC_UPD_36_key_path_comes_from_the_environment(publish, monkeypatch, tmp_path):
    """SRS-044 key custody — ``UPDATE_SIGNING_KEY`` overrides the default."""
    monkeypatch.setenv(publish.KEY_ENV, str(tmp_path / "elsewhere.pem"))
    assert publish.default_key_path() == tmp_path / "elsewhere.pem"
    monkeypatch.delenv(publish.KEY_ENV)
    assert publish.default_key_path() == publish.DEFAULT_KEY


def test_TC_UPD_36_unusable_keys_are_reported(publish, tmp_path):
    """SRS-044 — a missing, garbled, encrypted or wrong-type key is a clear error."""
    with pytest.raises(publish.PublishError, match="no signing key"):
        publish.load_key(tmp_path / "missing.pem")

    garbage = tmp_path / "garbage.pem"
    garbage.write_text("not a key")
    with pytest.raises(publish.PublishError, match="not an unencrypted PEM"):
        publish.load_key(garbage)

    encrypted = tmp_path / "encrypted.pem"
    encrypted.write_bytes(Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(b"secret")))
    with pytest.raises(publish.PublishError, match="not an unencrypted PEM"):
        publish.load_key(encrypted)

    other = tmp_path / "rsa.pem"
    other.write_bytes(rsa.generate_private_key(65537, 2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    with pytest.raises(publish.PublishError, match="not an Ed25519"):
        publish.load_key(other)


# ── TC-UPD-37 ────────────────────────────────────────────────────────────────

def test_TC_UPD_37_checksums_parse_in_sha256sum_format(publish):
    """The CI job writes ``sha256sum`` output; both text and binary lines parse."""
    digest = "ab" * 32
    text = (f"{digest}  plain.exe\n{digest.upper()} *binary.dmg\r\n"
            f"{digest}  with space.zip\nnot a checksum line\n")
    assert publish.parse_sums(text) == {
        "plain.exe": digest, "binary.dmg": digest, "with space.zip": digest}


# ── TC-UPD-38 ────────────────────────────────────────────────────────────────

def test_TC_UPD_38_assets_are_hashed_from_the_files(publish, release):
    """AC-044-11 — the manifest carries the file's own size and digest."""
    base = "https://example.org/dl/v1.3.0"
    assets = publish.collect_assets(release, "1.3.0", base)

    assert set(assets) == {"windows-x64", "macos-arm64", "macos-x86_64"}
    name = "DICOMViewer-1.3.0-windows-x64-setup.exe"
    data = (release / name).read_bytes()
    assert assets["windows-x64"].url == f"{base}/{name}"
    assert assets["windows-x64"].size == len(data)
    assert assets["windows-x64"].sha256 == hashlib.sha256(data).hexdigest()


def test_TC_UPD_38_a_file_that_disagrees_with_the_checksums_stops_the_release(
        publish, tmp_path):
    """AC-044-11 — a corrupted download is never signed."""
    directory = tmp_path / "r"
    directory.mkdir()
    write_release(directory, corrupt=("DICOMViewer-1.3.0-macos-arm64.dmg",))
    with pytest.raises(publish.PublishError, match="macos-arm64.dmg does not match"):
        publish.collect_assets(directory, "1.3.0", "https://example.org")


def test_TC_UPD_38_a_missing_installer_or_checksum_file_stops_the_release(
        publish, tmp_path):
    """AC-044-9 — nothing is signed with an installer or its sum missing."""
    missing = tmp_path / "a"
    missing.mkdir()
    write_release(missing, skip=("DICOMViewer-1.3.0-macos-x86_64.dmg",))
    with pytest.raises(publish.PublishError, match="macos-x86_64.dmg is missing"):
        publish.collect_assets(missing, "1.3.0", "https://example.org")

    no_sums = tmp_path / "b"
    no_sums.mkdir()
    write_release(no_sums, sums=False)
    with pytest.raises(publish.PublishError, match="SHA256SUMS.txt is missing"):
        publish.collect_assets(no_sums, "1.3.0", "https://example.org")


def test_TC_UPD_38_an_installer_missing_from_the_sums_is_refused(publish, tmp_path):
    """AC-044-11 — a file the checksums do not list is not vouched for."""
    directory = tmp_path / "r"
    directory.mkdir()
    write_release(directory)
    sums = directory / "SHA256SUMS.txt"
    sums.write_text("".join(line for line in sums.read_text().splitlines(True)
                            if "windows-x64-setup" not in line))
    with pytest.raises(publish.PublishError, match="setup.exe does not match"):
        publish.collect_assets(directory, "1.3.0", "https://example.org")


def test_TC_UPD_38_installers_of_another_version_are_not_picked_up(publish, tmp_path):
    """AC-044-8 — the tag decides which files are meant."""
    directory = tmp_path / "r"
    directory.mkdir()
    write_release(directory, version="1.2.0")
    with pytest.raises(publish.PublishError, match="1.3.0-windows-x64-setup.exe is missing"):
        publish.collect_assets(directory, "1.3.0", "https://example.org")


# ── TC-UPD-39 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("tag, version", [("v1.3.0", "1.3.0"), ("v10.0.12", "10.0.12"),
                                          ("v2.0", "2.0")])
def test_TC_UPD_39_tag_gives_the_version(publish, tag, version):
    """AC-044-8 — the release tag names the version, as the CI workflow requires."""
    assert publish.version_of_tag(tag) == version


@pytest.mark.parametrize("tag", ["1.3.0", "v1", "v1.3.0-rc1", "V1.3.0", "vx.y", "",
                                 "v1.3.0\n", "main", "v1.3.0/../x"])
def test_TC_UPD_39_other_tags_are_refused(publish, tag):
    """The script only publishes version tags."""
    with pytest.raises(publish.PublishError, match="not a release tag"):
        publish.version_of_tag(tag)


# ── TC-UPD-40 ────────────────────────────────────────────────────────────────

def test_TC_UPD_40_update_json_is_signed_and_the_app_accepts_it(publish, release, key):
    """AC-044-7 — what the script emits, the application's parser believes."""
    envelope = publish.make_update_json(release, TAG, CHANNEL, key, released="2026-11-02")
    manifest = parse_envelope(envelope)                      # keys.PUBLIC_KEYS

    assert manifest.version == "1.3.0"
    assert manifest.released == "2026-11-02"
    assert manifest.notes_url == f"https://github.com/{CHANNEL}/releases/tag/v1.3.0"
    setup = manifest.assets["windows-x64"]
    assert setup.url == (f"https://github.com/{CHANNEL}/releases/download/v1.3.0/"
                         "DICOMViewer-1.3.0-windows-x64-setup.exe")
    assert setup.sha256 == hashlib.sha256(
        (release / "DICOMViewer-1.3.0-windows-x64-setup.exe").read_bytes()).hexdigest()


def test_TC_UPD_40_released_defaults_to_today(publish, release, key):
    """The date is the publishing day unless a test pins it."""
    manifest = parse_envelope(publish.make_update_json(release, TAG, CHANNEL, key))
    assert manifest.released == date.today().isoformat()


def test_TC_UPD_40_key_that_the_app_does_not_carry_stops_the_release(
        publish, release, monkeypatch):
    """AC-044-7 — a key mismatch is caught here, before anything ships."""
    rogue = Ed25519PrivateKey.generate()
    monkeypatch.setattr(keys, "PUBLIC_KEYS", (public_key_text(Ed25519PrivateKey.generate()),))

    with pytest.raises(publish.PublishError, match="not one of keys.PUBLIC_KEYS") as raised:
        publish.make_update_json(release, TAG, CHANNEL, rogue)
    assert public_key_text(rogue) in str(raised.value)       # says which key it was


def test_TC_UPD_40_no_built_in_keys_stops_the_release(publish, release, monkeypatch):
    """The state of the repository before step 1a: nothing can be published."""
    monkeypatch.setattr(keys, "PUBLIC_KEYS", ())
    with pytest.raises(publish.PublishError, match="keys.PUBLIC_KEYS"):
        publish.make_update_json(release, TAG, CHANNEL, Ed25519PrivateKey.generate())


def test_TC_UPD_40_an_unacceptable_manifest_is_reported_not_signed(publish, release, key):
    """AC-044-7 — e.g. a channel repository name that makes a non-URL."""
    with pytest.raises(publish.PublishError, match="manifest is not valid"):
        publish.make_update_json(release, TAG, "bad repo name", key)


# ── TC-UPD-41 ────────────────────────────────────────────────────────────────

def test_TC_UPD_41_dry_run_publishes_nothing(publish, release, key, tmp_path,
                                             monkeypatch, capsys):
    """The dry run builds and verifies update.json but runs no ``gh``."""
    key_path = tmp_path / "k.pem"
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                           serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    monkeypatch.setattr(publish.subprocess, "run",
                        lambda *a, **k: pytest.fail("ran an external command"))

    code = publish.main([TAG, "--channel-repo", CHANNEL, "--key", str(key_path),
                         "--from-dir", str(release), "--dry-run"])

    out = capsys.readouterr().out
    assert code == 0
    assert "signed, and verified" in out
    work = out.split("Files are in ")[1].strip()
    try:
        parse_envelope((Path(work) / "update.json").read_bytes())
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ── TC-UPD-42 ────────────────────────────────────────────────────────────────

class GhRecorder:
    """Stands in for ``gh`` and ``subprocess.run``'s existence probe."""

    def __init__(self, exists=False):
        self.exists = exists
        self.calls = []
        self.uploaded = {}

    def gh(self, *args, capture=False):
        self.calls.append(args)
        if args[:2] == ("release", "create"):
            files = args[3:args.index("--repo")]          # after "release create TAG"
            self.uploaded = {os.path.basename(f): Path(f).read_bytes() for f in files}
        return ""

    def run(self, command, **kwargs):
        class Result:
            returncode = 0 if self.exists else 1
        return Result()


def key_file(key, tmp_path):
    path = tmp_path / "k.pem"
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                       serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    return path


@pytest.mark.parametrize("flag, expected", [(["--publish"], "--latest"), ([], "--prerelease")])
def test_TC_UPD_42_release_is_created_on_the_channel(publish, release, key, tmp_path,
                                                     monkeypatch, flag, expected):
    """Phase 1c — installers and update.json go up; --publish decides ``latest``."""
    recorder = GhRecorder()
    monkeypatch.setattr(publish, "_gh", recorder.gh)
    monkeypatch.setattr(publish.subprocess, "run", recorder.run)

    code = publish.main([TAG, "--channel-repo", CHANNEL, "--key", str(key_file(key, tmp_path)),
                         "--from-dir", str(release), *flag])

    assert code == 0
    (call,) = recorder.calls
    assert call[:2] == ("release", "create") and call[2] == TAG
    assert call[call.index("--repo") + 1] == CHANNEL
    assert expected in call
    assert ("--latest" if expected == "--prerelease" else "--prerelease") not in call
    assert set(recorder.uploaded) == {
        "update.json", "SHA256SUMS.txt",
        "DICOMViewer-1.3.0-windows-x64-setup.exe",
        "DICOMViewer-1.3.0-windows-x64-portable.zip",
        "DICOMViewer-1.3.0-macos-arm64.dmg",
        "DICOMViewer-1.3.0-macos-x86_64.dmg"}
    assert parse_envelope(recorder.uploaded["update.json"]).version == "1.3.0"


def test_TC_UPD_42_nothing_is_uploaded_when_the_checks_fail(publish, tmp_path, key,
                                                            monkeypatch, capsys):
    """AC-044-11 — a corrupted installer ends the run before any upload."""
    directory = tmp_path / "r"
    directory.mkdir()
    write_release(directory, corrupt=("DICOMViewer-1.3.0-windows-x64-setup.exe",))
    recorder = GhRecorder()
    monkeypatch.setattr(publish, "_gh", recorder.gh)
    monkeypatch.setattr(publish.subprocess, "run", recorder.run)

    code = publish.main([TAG, "--channel-repo", CHANNEL, "--key", str(key_file(key, tmp_path)),
                         "--from-dir", str(directory)])

    assert code == 1
    assert "does not match" in capsys.readouterr().err
    assert recorder.calls == []


def test_TC_UPD_42_an_existing_channel_release_is_not_replaced(publish, release, key,
                                                               tmp_path, monkeypatch, capsys):
    """Phase 1c — publishing twice must be a decision, not an accident."""
    recorder = GhRecorder(exists=True)
    monkeypatch.setattr(publish, "_gh", recorder.gh)
    monkeypatch.setattr(publish.subprocess, "run", recorder.run)

    code = publish.main([TAG, "--channel-repo", CHANNEL, "--key", str(key_file(key, tmp_path)),
                         "--from-dir", str(release)])

    assert code == 1
    assert "already exists" in capsys.readouterr().err
    assert recorder.calls == []


def test_TC_UPD_42_the_draft_is_downloaded_and_its_notes_reused(publish, key, tmp_path,
                                                                monkeypatch):
    """Phase 1c — without --from-dir the installers come from the CI draft."""
    recorder = GhRecorder()
    notes = {}

    def fake_gh(*args, capture=False):
        if args[:2] == ("release", "download"):
            recorder.calls.append(args)
            write_release(Path(args[args.index("--dir") + 1]))
        elif args[:2] == ("release", "view"):
            recorder.calls.append(args)
            return "Notes from the draft\n"
        elif args[:2] == ("release", "create"):
            notes["text"] = Path(args[args.index("--notes-file") + 1]).read_text()
            recorder.gh(*args)
        return ""

    monkeypatch.setattr(publish, "_gh", fake_gh)
    monkeypatch.setattr(publish.subprocess, "run", recorder.run)

    code = publish.main([TAG, "--channel-repo", CHANNEL, "--source-repo", "example/source",
                         "--key", str(key_file(key, tmp_path))])

    assert code == 0
    download, view = recorder.calls[0], recorder.calls[1]
    assert download[2] == TAG and download[download.index("--repo") + 1] == "example/source"
    assert view[:3] == ("release", "view", TAG)
    assert notes["text"] == "Notes from the draft\n"
    assert "update.json" in recorder.uploaded


# ── TC-UPD-43 ────────────────────────────────────────────────────────────────

def test_TC_UPD_43_command_line_errors_are_reported_not_raised(publish, tmp_path, capsys):
    """A missing key or a bad tag is a message and exit status 1."""
    assert publish.main(["v1.3.0", "--channel-repo", CHANNEL,
                         "--key", str(tmp_path / "none.pem")]) == 1
    assert "no signing key" in capsys.readouterr().err

    assert publish.main(["1.3.0", "--channel-repo", CHANNEL,
                         "--key", str(tmp_path / "none.pem")]) == 1
    assert "not a release tag" in capsys.readouterr().err

    with pytest.raises(SystemExit):
        publish.main([TAG])                                  # no --channel-repo


def test_TC_UPD_43_generate_key_prints_the_line_for_keys_py(publish, tmp_path, capsys):
    """Phase 1a — the output is something to paste into ``PUBLIC_KEYS``."""
    path = tmp_path / "new.pem"
    assert publish.main(["--generate-key", "--key", str(path)]) == 0
    out = capsys.readouterr().out

    line = public_key_text(publish.load_key(path))
    assert f'"{line}",' in out
    assert "PUBLIC_KEYS" in out and "password manager" in out
    assert publish.main(["--generate-key", "--key", str(path)]) == 1


# ── TC-UPD-44 ────────────────────────────────────────────────────────────────

def test_TC_UPD_44_script_runs_from_any_directory(tmp_path):
    """It is run by hand from a checkout: imports must not depend on the cwd."""
    result = subprocess.run([sys.executable, str(SCRIPT), "--help"], cwd=tmp_path,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "--generate-key" in result.stdout
