"""The signed release manifest: how it is built, signed and believed (SRS-044).

One module does both ends of the channel. ``packaging/release/publish_update.py``
builds and signs ``update.json`` with :func:`build_manifest` and
:func:`sign_envelope`; the application reads it with :func:`parse_envelope`.
Because the producer validates what it builds with the same rules the consumer
applies, the two cannot drift apart: a manifest the script emits is one the
application accepts, and the script refuses to emit any other.

The wire format is the "update channel contract" of
``aidocs/requirements/SRS-044-check-for-and-install-updates.md``: an envelope
holding the base64 of the manifest's UTF-8 JSON bytes and an Ed25519 signature
over exactly those bytes. Nothing is canonicalised, so no two parsers can
disagree about what was signed. The signature is checked before the payload is
looked at, so unauthenticated bytes are never interpreted.

Stdlib plus ``cryptography``; no Qt.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Mapping, Sequence
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey,
)

from dicomviewer.update import keys

#: The only manifest layout this code understands (AC-044-7).
FORMAT = 1

#: The asset keys this version can install from. Any other key in a manifest is
#: ignored unread, so a later format can add platforms without breaking the
#: versions already installed (the contract's forward-compatibility rule).
ASSET_KEYS = ("windows-x64", "macos-arm64", "macos-x86_64")

_VERSION = re.compile(r"\d{1,9}(?:\.\d{1,9})+", re.ASCII)
_SHA256 = re.compile(r"[0-9a-fA-F]{64}", re.ASCII)


class InvalidManifest(ValueError):
    """A channel response that must not be believed; the message says why."""


class BadSignature(InvalidManifest):
    """No built-in key signed the payload (AC-044-7)."""


@dataclass(frozen=True)
class Asset:
    """One installer the manifest pins: where it is, how big, and its digest."""

    url: str
    size: int
    sha256: str


@dataclass(frozen=True)
class Manifest:
    """A release as the channel announces it, after every check has passed."""

    version: str
    released: str
    notes_url: str
    assets: Mapping[str, Asset]

    @property
    def version_info(self) -> tuple[int, ...]:
        """``version`` split for comparison, like ``version.VERSION_INFO``."""
        return tuple(int(part) for part in self.version.split("."))


# ── validation ───────────────────────────────────────────────────────────────

def _https_url(value: object, what: str) -> str:
    """``value`` as an HTTPS URL with a host and no credentials, or raise."""
    if not isinstance(value, str) or any(ch <= " " or ch == "\x7f" for ch in value):
        raise InvalidManifest(f"{what} is not a URL")
    try:
        parts = urlsplit(value)
        host = parts.hostname
        parts.port                          # raises on a malformed port
    except ValueError:
        raise InvalidManifest(f"{what} is not a URL") from None
    if parts.scheme != "https":
        raise InvalidManifest(f"{what} is not an HTTPS URL")
    if not host or parts.username is not None or parts.password is not None:
        raise InvalidManifest(f"{what} is not a plain HTTPS URL")
    return value


def _asset(key: str, data: object) -> Asset:
    where = f"asset {key}"
    if not isinstance(data, dict):
        raise InvalidManifest(f"{where} is not an object")
    url = _https_url(data.get("url"), f"{where} url")
    size = data.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise InvalidManifest(f"{where} size is not a positive integer")
    digest = data.get("sha256")
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise InvalidManifest(f"{where} sha256 is not a SHA-256 digest")
    return Asset(url=url, size=size, sha256=digest.lower())


def _parse_payload(payload: bytes) -> Manifest:
    """The manifest in ``payload``, or raise :class:`InvalidManifest`."""
    try:
        data = json.loads(payload.decode("utf-8"))
    except (ValueError, RecursionError):
        raise InvalidManifest("the manifest is not JSON") from None
    if not isinstance(data, dict):
        raise InvalidManifest("the manifest is not an object")

    format_ = data.get("format")
    if format_ != FORMAT or isinstance(format_, bool):
        raise InvalidManifest("the manifest format is not supported")
    if data.get("product") != keys.PRODUCT_ID:
        raise InvalidManifest("the manifest is for another product")

    version = data.get("version")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise InvalidManifest("the version is not dotted-numeric")
    released = data.get("released")
    try:
        if not isinstance(released, str):
            raise ValueError
        date.fromisoformat(released)
    except ValueError:
        raise InvalidManifest("the release date is not a date") from None
    notes_url = _https_url(data.get("notes_url"), "notes_url")

    raw_assets = data.get("assets")
    if not isinstance(raw_assets, dict):
        raise InvalidManifest("assets is not an object")
    assets = {key: _asset(key, raw_assets[key])
              for key in ASSET_KEYS if key in raw_assets}
    return Manifest(version=version, released=released,
                    notes_url=notes_url, assets=assets)


# ── producing a manifest (the release script) ────────────────────────────────

def build_manifest(version: str, released: str, notes_url: str,
                   assets: Mapping[str, Asset]) -> bytes:
    """The payload bytes for a release, validated by the rules the app applies.

    Raises :class:`InvalidManifest` for anything the application would refuse,
    and for an asset key it would ignore: a manifest that silently lost an
    installer between here and the user is worse than no manifest.
    """
    payload = json.dumps({
        "format": FORMAT,
        "product": keys.PRODUCT_ID,
        "version": version,
        "released": released,
        "notes_url": notes_url,
        "assets": {key: {"url": asset.url, "size": asset.size,
                         "sha256": asset.sha256}
                   for key, asset in assets.items()},
    }, sort_keys=True).encode("utf-8")
    manifest = _parse_payload(payload)
    unknown = sorted(set(assets) - set(manifest.assets))
    if unknown:
        raise InvalidManifest(f"unknown asset key: {', '.join(unknown)}")
    return payload


def sign_envelope(payload: bytes, private_key: Ed25519PrivateKey) -> bytes:
    """The ``update.json`` bytes: ``payload`` and its signature, side by side."""
    return json.dumps({
        "payload": base64.b64encode(payload).decode("ascii"),
        "signature": base64.b64encode(private_key.sign(payload)).decode("ascii"),
    }, indent=2).encode("utf-8") + b"\n"


def public_key_text(private_key: Ed25519PrivateKey) -> str:
    """``private_key``'s public half in the form ``keys.PUBLIC_KEYS`` holds."""
    raw = private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode("ascii")


# ── believing a manifest (the application) ───────────────────────────────────

def _decode(value: object, what: str) -> bytes:
    try:
        if not isinstance(value, str):
            raise ValueError
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise InvalidManifest(f"the {what} is not base64") from None


def _verifies(key_text: str, signature: bytes, payload: bytes) -> bool:
    """Whether ``key_text`` signed ``payload``; a malformed key signs nothing."""
    try:
        public_key = Ed25519PublicKey.from_public_bytes(
            base64.b64decode(key_text, validate=True))
        public_key.verify(signature, payload)
    except (InvalidSignature, ValueError):
        return False
    return True


def parse_envelope(raw: bytes, public_keys: Sequence[str] | None = None) -> Manifest:
    """The manifest in a channel response, if one built-in key signed it.

    ``public_keys`` defaults to ``keys.PUBLIC_KEYS``, read at call time. Any
    failure -- not JSON, a bad signature, an unknown key, a malformed field --
    raises :class:`InvalidManifest`; there is no partial result.
    """
    if public_keys is None:
        public_keys = keys.PUBLIC_KEYS
    try:
        envelope = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise InvalidManifest("the response is not JSON") from None
    if not isinstance(envelope, dict):
        raise InvalidManifest("the response is not an object")

    payload = _decode(envelope.get("payload"), "payload")
    signature = _decode(envelope.get("signature"), "signature")
    if not any(_verifies(key, signature, payload) for key in public_keys):
        raise BadSignature("the signature is not valid")
    return _parse_payload(payload)
