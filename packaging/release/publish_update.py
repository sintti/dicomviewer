#!/usr/bin/env python3
"""publish_update.py -- sign a release and publish it on the update channel.

The step between "check the installers" and "people can update to them"
(SRS-044, aidocs/UPDATER_PLAN.md). Run it on the developer's own Mac: the
signing key lives there and nowhere else, so that GitHub access alone cannot
ship an update.

    # once: make the signing key, then put the printed line in
    # dicomviewer/update/keys.py (PUBLIC_KEYS) and commit it
    publish_update.py --generate-key

    # per release: after the CI draft for the tag has been checked
    publish_update.py v1.3.0 --channel-repo OWNER/REPO            # pre-release
    publish_update.py v1.3.0 --channel-repo OWNER/REPO --publish  # latest

What a release run does:
  1. downloads the installers of the draft release for the tag (`gh`), or takes
     them from --from-dir;
  2. checks each against SHA256SUMS.txt, then hashes it again itself, so the
     manifest never repeats a number it was merely told;
  3. builds the manifest and signs it with the key;
  4. verifies the signature against the keys built into the application, which
     catches a key that does not match keys.py before anything ships;
  5. creates the release on the channel repository with the installers and
     update.json. Without --publish it is a pre-release, which the channel's
     "latest" URL does not see; --publish marks it latest. Never mark it by hand.

The key: --key, else $UPDATE_SIGNING_KEY, else
~/.config/dicomviewer/update-signing-key.pem (mode 600). Keep a backup in a
password manager. It is not a CI secret.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # noqa: E402
    Ed25519PrivateKey,
)

from dicomviewer.update import keys  # noqa: E402
from dicomviewer.update.manifest import (  # noqa: E402
    Asset, BadSignature, InvalidManifest, build_manifest, parse_envelope,
    public_key_text, sign_envelope,
)

KEY_ENV = "UPDATE_SIGNING_KEY"
DEFAULT_KEY = Path.home() / ".config" / "dicomviewer" / "update-signing-key.pem"
SUMS_NAME = "SHA256SUMS.txt"
MANIFEST_NAME = "update.json"

#: Manifest asset key -> the installer's file name for a version, as the
#: build-installers workflow names them.
INSTALLER_NAMES = {
    "windows-x64": "DICOMViewer-{version}-windows-x64-setup.exe",
    "macos-arm64": "DICOMViewer-{version}-macos-arm64.dmg",
    "macos-x86_64": "DICOMViewer-{version}-macos-x86_64.dmg",
}

_TAG = re.compile(r"v(\d+(?:\.\d+)+)", re.ASCII)


class PublishError(Exception):
    """Something to fix before this release can be published."""


# ── the key ──────────────────────────────────────────────────────────────────

def default_key_path() -> Path:
    return Path(os.environ.get(KEY_ENV) or DEFAULT_KEY)


def generate_key(path: Path) -> str:
    """Write a new private key to ``path`` (mode 600) and return its public line.

    Refuses to overwrite: replacing the key by accident would strand every
    installed copy that trusts the old one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM,
                            serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise PublishError(f"{path} already exists; not overwriting a signing key") from None
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(pem)
    return public_key_text(key)


def load_key(path: Path) -> Ed25519PrivateKey:
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except FileNotFoundError:
        raise PublishError(f"no signing key at {path} (make one with --generate-key)") from None
    except (ValueError, TypeError):
        raise PublishError(f"{path} is not an unencrypted PEM private key") from None
    if not isinstance(key, Ed25519PrivateKey):
        raise PublishError(f"{path} is not an Ed25519 key")
    return key


# ── the installers ───────────────────────────────────────────────────────────

def parse_sums(text: str) -> dict[str, str]:
    """``sha256sum`` output as ``{file name: lowercase hex digest}``."""
    sums = {}
    for line in text.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", line.rstrip("\r"))
        if match:
            sums[match.group(2)] = match.group(1).lower()
    return sums


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_assets(directory: Path, version: str, base_url: str) -> dict[str, Asset]:
    """The manifest's assets for the installers in ``directory``.

    Every installer must be present and agree with ``SHA256SUMS.txt``; the digest
    that goes into the manifest is the one computed here.
    """
    sums_path = directory / SUMS_NAME
    if not sums_path.is_file():
        raise PublishError(f"{SUMS_NAME} is missing from {directory}")
    sums = parse_sums(sums_path.read_text(encoding="utf-8"))

    assets = {}
    for key, pattern in INSTALLER_NAMES.items():
        name = pattern.format(version=version)
        path = directory / name
        if not path.is_file():
            raise PublishError(f"{name} is missing from {directory}")
        digest = sha256_file(path)
        if sums.get(name) != digest:
            raise PublishError(f"{name} does not match {SUMS_NAME}")
        assets[key] = Asset(url=f"{base_url}/{name}", size=path.stat().st_size,
                            sha256=digest)
    return assets


def version_of_tag(tag: str) -> str:
    match = _TAG.fullmatch(tag)
    if not match:
        raise PublishError(f"{tag!r} is not a release tag like v1.3.0")
    return match.group(1)


def make_update_json(directory: Path, tag: str, channel_repo: str,
                     private_key: Ed25519PrivateKey,
                     released: str | None = None) -> bytes:
    """Build and sign ``update.json`` for the installers in ``directory``.

    Checks the result against the keys built into the application before
    returning it, so a key that is not in ``keys.PUBLIC_KEYS`` stops here.
    """
    version = version_of_tag(tag)
    release_url = f"https://github.com/{channel_repo}/releases"
    assets = collect_assets(directory, version, f"{release_url}/download/{tag}")
    try:
        payload = build_manifest(version, released or date.today().isoformat(),
                                 f"{release_url}/tag/{tag}", assets)
        envelope = sign_envelope(payload, private_key)
        parse_envelope(envelope, keys.PUBLIC_KEYS)
    except BadSignature:
        raise PublishError(
            "the signing key is not one of keys.PUBLIC_KEYS "
            f"(its public line is {public_key_text(private_key)})") from None
    except InvalidManifest as error:
        raise PublishError(f"the manifest is not valid: {error}") from None
    return envelope


# ── GitHub (the one part that depends on where the channel is hosted) ────────

def _gh(*args: str, capture: bool = False) -> str:
    try:
        result = subprocess.run(["gh", *args], check=True, text=True,
                                capture_output=capture)
    except FileNotFoundError:
        raise PublishError("the GitHub CLI (gh) is not installed") from None
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or "").strip()
        raise PublishError(f"gh {args[0]} {args[1]} failed" + (f": {detail}" if detail else "")) from None
    return result.stdout if capture else ""


def download_draft(tag: str, source_repo: str | None, directory: Path) -> None:
    repo = ["--repo", source_repo] if source_repo else []
    _gh("release", "download", tag, *repo, "--dir", str(directory))


def release_notes(tag: str, source_repo: str | None) -> str:
    repo = ["--repo", source_repo] if source_repo else []
    return _gh("release", "view", tag, *repo, "--json", "body", "--jq", ".body",
               capture=True)


def upload_release(tag: str, channel_repo: str, directory: Path, notes: str,
                   latest: bool) -> None:
    """Create ``tag`` on the channel with everything in ``directory``."""
    exists = subprocess.run(["gh", "release", "view", tag, "--repo", channel_repo],
                            capture_output=True).returncode == 0
    if exists:
        raise PublishError(f"{tag} already exists on {channel_repo}; delete it "
                           "there first to publish again")
    notes_file = directory / ".notes.md"
    notes_file.write_text(notes, encoding="utf-8")
    try:
        files = sorted(str(p) for p in directory.iterdir() if p != notes_file)
        _gh("release", "create", tag, *files, "--repo", channel_repo,
            "--title", f"DICOM Viewer {version_of_tag(tag)}",
            "--notes-file", str(notes_file),
            "--latest" if latest else "--prerelease")
    finally:
        notes_file.unlink(missing_ok=True)


# ── command line ─────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sign a release and publish it on the update channel.")
    parser.add_argument("tag", nargs="?", help="release tag, e.g. v1.3.0")
    parser.add_argument("--generate-key", action="store_true",
                        help="make the signing key and print its public line")
    parser.add_argument("--key", type=Path, default=None,
                        help=f"signing key (default: ${KEY_ENV}, else {DEFAULT_KEY})")
    parser.add_argument("--channel-repo", metavar="OWNER/REPO",
                        help="the repository the channel is served from")
    parser.add_argument("--source-repo", metavar="OWNER/REPO",
                        help="the repository holding the CI draft (default: this one)")
    parser.add_argument("--from-dir", type=Path,
                        help="use installers and SHA256SUMS.txt already in this folder")
    parser.add_argument("--publish", action="store_true",
                        help="mark the release latest (default: pre-release)")
    parser.add_argument("--dry-run", action="store_true",
                        help="build and check update.json, but publish nothing")
    args = parser.parse_args(argv)

    try:
        key_path = args.key or default_key_path()
        if args.generate_key:
            line = generate_key(key_path)
            print(f"Wrote {key_path}\nBack it up in a password manager.\n"
                  f"Add this line to PUBLIC_KEYS in dicomviewer/update/keys.py:\n\n"
                  f'    "{line}",')
            return 0

        if not args.tag or not args.channel_repo:
            parser.error("a tag and --channel-repo are required")
        version_of_tag(args.tag)
        private_key = load_key(key_path)

        work = Path(tempfile.mkdtemp(prefix="dicomviewer-publish-"))
        try:
            if args.from_dir:
                for item in args.from_dir.iterdir():
                    if item.is_file():
                        shutil.copy2(item, work / item.name)
            else:
                download_draft(args.tag, args.source_repo, work)
            envelope = make_update_json(work, args.tag, args.channel_repo, private_key)
            (work / MANIFEST_NAME).write_bytes(envelope)
            print(f"{MANIFEST_NAME} for {args.tag}: signed, and verified against keys.py")
            if args.dry_run:
                print(f"Dry run; nothing published. Files are in {work}")
                work = None
                return 0
            notes = ("" if args.from_dir else release_notes(args.tag, args.source_repo))
            upload_release(args.tag, args.channel_repo, work, notes, args.publish)
            print(f"{args.tag} is on {args.channel_repo} "
                  f"as {'the latest release' if args.publish else 'a pre-release'}")
        finally:
            if work is not None:
                shutil.rmtree(work, ignore_errors=True)
    except PublishError as error:
        print(f"publish_update: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
