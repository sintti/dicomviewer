"""SRS-044 — the signed release manifest (Unit).

Covers building, signing and believing ``update.json``: the signature rule
(AC-044-7), the field checks that follow it, forward compatibility, key
rotation, and the facts about the shipped ``keys.py`` the rest depends on.
The comparison and platform-selection cases (TC-UPD-06, TC-UPD-07) arrive with
Phase 2 of ``aidocs/UPDATER_PLAN.md``.

TC-UPD-01 .. TC-UPD-05, TC-UPD-08, TC-UPD-33 .. TC-UPD-35.
"""

from __future__ import annotations

import base64
import json
import subprocess
import sys

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from dicomviewer.update import keys
from dicomviewer.update.manifest import (
    ASSET_KEYS, Asset, BadSignature, InvalidManifest, Manifest, build_manifest,
    parse_envelope, public_key_text, sign_envelope,
)
from packaging_meta import REPO_ROOT, bundle_plist

SHA = "ab" * 32


def asset(name: str = "a.exe", size: int = 1234, sha: str = SHA) -> Asset:
    return Asset(url=f"https://example.org/dl/{name}", size=size, sha256=sha)


def all_assets() -> dict[str, Asset]:
    return {"windows-x64": asset("setup.exe"),
            "macos-arm64": asset("arm.dmg", 5678),
            "macos-x86_64": asset("intel.dmg", 9012)}


def fields(**overrides) -> dict:
    """A valid manifest as a dict, with ``overrides`` applied (None deletes)."""
    data = {
        "format": 1,
        "product": keys.PRODUCT_ID,
        "version": "1.3.0",
        "released": "2026-11-02",
        "notes_url": "https://example.org/releases/tag/v1.3.0",
        "assets": {"windows-x64": {"url": "https://example.org/dl/setup.exe",
                                   "size": 1234, "sha256": SHA}},
    }
    for name, value in overrides.items():
        if value is None:
            del data[name]
        else:
            data[name] = value
    return data


def signed(data: dict | bytes, key: Ed25519PrivateKey) -> bytes:
    """An envelope with a *valid* signature over ``data`` as written.

    Signing the raw bytes lets a test hand the parser a payload the real
    ``build_manifest`` would refuse to make.
    """
    payload = data if isinstance(data, bytes) else json.dumps(data).encode()
    return sign_envelope(payload, key)


def envelope_with(payload: bytes, signature: bytes) -> bytes:
    return json.dumps({"payload": base64.b64encode(payload).decode(),
                       "signature": base64.b64encode(signature).decode()}).encode()


@pytest.fixture
def key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


@pytest.fixture
def trusted(key) -> tuple[str, ...]:
    return (public_key_text(key),)


# ── TC-UPD-01 ────────────────────────────────────────────────────────────────

def test_TC_UPD_01_signed_manifest_parses(key, trusted):
    """AC-044-7 — a manifest built and signed by a trusted key is believed."""
    payload = build_manifest("1.3.0", "2026-11-02",
                             "https://example.org/releases/tag/v1.3.0", all_assets())
    manifest = parse_envelope(sign_envelope(payload, key), trusted)

    assert isinstance(manifest, Manifest)
    assert manifest.version == "1.3.0"
    assert manifest.version_info == (1, 3, 0)
    assert manifest.released == "2026-11-02"
    assert manifest.notes_url == "https://example.org/releases/tag/v1.3.0"
    assert manifest.assets == all_assets()
    assert set(manifest.assets) == set(ASSET_KEYS)


def test_TC_UPD_01_digest_is_normalised_to_lowercase(key, trusted):
    """AC-044-7 — an upper-case digest compares equal to a lower-case one."""
    data = fields(assets={"windows-x64": {"url": "https://example.org/x.exe",
                                          "size": 1, "sha256": "AB" * 32}})
    assert parse_envelope(signed(data, key), trusted).assets["windows-x64"].sha256 == SHA


def test_TC_UPD_01_no_assets_is_still_a_manifest(key, trusted):
    """AC-044-9 — a release without an asset for this machine still parses."""
    assert parse_envelope(signed(fields(assets={}), key), trusted).assets == {}


def test_TC_UPD_01_envelope_is_the_documented_contract(key):
    """AC-044-7 — two base64 members, and the payload is the manifest's JSON."""
    payload = build_manifest("1.3.0", "2026-11-02", "https://example.org/n", {})
    envelope = json.loads(sign_envelope(payload, key))

    assert set(envelope) == {"payload", "signature"}
    assert base64.b64decode(envelope["payload"]) == payload
    assert len(base64.b64decode(envelope["signature"])) == 64
    assert json.loads(payload)["format"] == 1
    assert json.loads(payload)["product"] == keys.PRODUCT_ID


# ── TC-UPD-02 ────────────────────────────────────────────────────────────────

def test_TC_UPD_02_unknown_key_is_rejected(trusted):
    """AC-044-7 — a valid signature by a key the app does not carry fails."""
    stranger = Ed25519PrivateKey.generate()
    with pytest.raises(BadSignature):
        parse_envelope(signed(fields(), stranger), trusted)


def test_TC_UPD_02_no_keys_means_nothing_is_believed(key):
    """AC-044-7 — with no built-in key, even a well-formed manifest fails closed."""
    with pytest.raises(BadSignature):
        parse_envelope(signed(fields(), key), ())


def test_TC_UPD_02_default_keys_are_the_built_in_ones(key, monkeypatch):
    """AC-044-7 — called without keys, the parser uses ``keys.PUBLIC_KEYS``."""
    envelope = signed(fields(), key)
    with pytest.raises(BadSignature):
        parse_envelope(envelope)
    monkeypatch.setattr(keys, "PUBLIC_KEYS", (public_key_text(key),))
    assert parse_envelope(envelope).version == "1.3.0"


# ── TC-UPD-03 ────────────────────────────────────────────────────────────────

def test_TC_UPD_03_changed_payload_byte_is_rejected(key, trusted):
    """AC-044-7 — the signature covers the payload bytes exactly as received."""
    payload = json.dumps(fields()).encode()
    signature = key.sign(payload)
    assert parse_envelope(envelope_with(payload, signature), trusted)

    # Same JSON meaning, one byte different: a trailing space.
    with pytest.raises(BadSignature):
        parse_envelope(envelope_with(payload + b" ", signature), trusted)
    # A different version number, which is what an attacker would change.
    with pytest.raises(BadSignature):
        parse_envelope(envelope_with(payload.replace(b"1.3.0", b"9.9.9"), signature),
                       trusted)


def test_TC_UPD_03_changed_signature_byte_is_rejected(key, trusted):
    """AC-044-7 — a damaged signature fails."""
    payload = json.dumps(fields()).encode()
    signature = bytearray(key.sign(payload))
    signature[10] ^= 0x01
    with pytest.raises(BadSignature):
        parse_envelope(envelope_with(payload, bytes(signature)), trusted)


def test_TC_UPD_03_a_signature_of_the_wrong_length_is_rejected(key, trusted):
    """AC-044-7 — a truncated or empty signature fails rather than crashing."""
    payload = json.dumps(fields()).encode()
    for signature in (b"", key.sign(payload)[:32], key.sign(payload) + b"\0"):
        with pytest.raises(BadSignature):
            parse_envelope(envelope_with(payload, signature), trusted)


def test_TC_UPD_03_payload_is_not_read_before_the_signature_is(key, trusted):
    """AC-044-7 — an unsigned payload fails as a signature problem, whatever it holds."""
    stranger = Ed25519PrivateKey.generate()
    for payload in (b"not json", b"\xff\xfe", json.dumps(fields(format=2)).encode()):
        with pytest.raises(BadSignature):
            parse_envelope(envelope_with(payload, stranger.sign(payload)), trusted)


@pytest.mark.parametrize("raw", [
    b"", b"not json", b"\xff\xfe\x00", b"[]", b"null", b'"text"', b"[" * 100_000,
    b"{}",
    b'{"payload": "AAAA"}',
    b'{"signature": "AAAA"}',
    b'{"payload": 5, "signature": "AAAA"}',
    b'{"payload": "AAAA", "signature": null}',
    b'{"payload": "not base64!", "signature": "AAAA"}',
    '{"payload": "AAAA", "signature": "éééé"}'.encode(),
], ids=lambda raw: repr(raw[:24]))
def test_TC_UPD_03_malformed_envelopes_are_invalid_not_crashes(raw, trusted):
    """AC-044-7 — whatever the host sends, the result is a clean refusal."""
    with pytest.raises(InvalidManifest):
        parse_envelope(raw, trusted)


# ── TC-UPD-04 ────────────────────────────────────────────────────────────────

def _asset_with(**overrides) -> dict:
    return {"assets": {"windows-x64": {
        "url": "https://example.org/x.exe", "size": 10, "sha256": SHA, **overrides}}}


BAD_FIELDS = {
    "format 2": fields(format=2),
    "format as text": fields(format="1"),
    "format true": fields(format=True),
    "format missing": fields(format=None),
    "other product": fields(product="com.example.other"),
    "product missing": fields(product=None),
    "version one part": fields(version="1"),
    "version with suffix": fields(version="1.3.0-beta"),
    "version with letter": fields(version="1.x"),
    "version negative": fields(version="-1.3"),
    "version empty part": fields(version="1..3"),
    "version trailing dot": fields(version="1.3."),
    "version newline": fields(version="1.3.0\n"),
    "version non-ascii digits": fields(version="١.٢"),
    "version huge part": fields(version="1." + "9" * 40),
    "version a number": fields(version=1.3),
    "version missing": fields(version=None),
    "released not a date": fields(released="soon"),
    "released a number": fields(released=20261102),
    "released missing": fields(released=None),
    "notes plain http": fields(notes_url="http://example.org/n"),
    "notes missing": fields(notes_url=None),
    "assets a list": fields(assets=[]),
    "assets missing": fields(assets=None),
    "asset not an object": fields(assets={"windows-x64": "https://example.org/x"}),
    "asset url http": fields(**_asset_with(url="http://example.org/x.exe")),
    "asset url ftp": fields(**_asset_with(url="ftp://example.org/x.exe")),
    "asset url file": fields(**_asset_with(url="file:///etc/passwd")),
    "asset url javascript": fields(**_asset_with(url="javascript:alert(1)")),
    "asset url no scheme": fields(**_asset_with(url="example.org/x.exe")),
    "asset url no host": fields(**_asset_with(url="https:///x.exe")),
    "asset url credentials": fields(**_asset_with(url="https://user:pw@example.org/x")),
    "asset url bad port": fields(**_asset_with(url="https://example.org:99999999/x")),
    "asset url with space": fields(**_asset_with(url="https://example.org/a b")),
    "asset url newline": fields(**_asset_with(url="https://example.org/a\nb")),
    "asset url not text": fields(**_asset_with(url=5)),
    "asset url missing": fields(assets={"windows-x64": {"size": 10, "sha256": SHA}}),
    "size zero": fields(**_asset_with(size=0)),
    "size negative": fields(**_asset_with(size=-5)),
    "size as text": fields(**_asset_with(size="10")),
    "size a float": fields(**_asset_with(size=10.5)),
    "size true": fields(**_asset_with(size=True)),
    "size missing": fields(assets={"windows-x64": {"url": "https://example.org/x",
                                                   "sha256": SHA}}),
    "digest short": fields(**_asset_with(sha256="ab" * 31)),
    "digest long": fields(**_asset_with(sha256="ab" * 33)),
    "digest not hex": fields(**_asset_with(sha256="zz" * 32)),
    "digest not text": fields(**_asset_with(sha256=12345)),
    "digest newline": fields(**_asset_with(sha256=SHA[:-1] + "\n")),
    "digest missing": fields(assets={"windows-x64": {"url": "https://example.org/x",
                                                     "size": 10}}),
    "one good asset one bad": fields(assets={
        "windows-x64": {"url": "https://example.org/x", "size": 10, "sha256": SHA},
        "macos-arm64": {"url": "http://example.org/x", "size": 10, "sha256": SHA}}),
}


@pytest.mark.parametrize("data", BAD_FIELDS.values(), ids=BAD_FIELDS.keys())
def test_TC_UPD_04_malformed_field_is_rejected(data, key, trusted):
    """AC-044-7 — a correctly signed manifest with one bad field offers nothing."""
    with pytest.raises(InvalidManifest) as raised:
        parse_envelope(signed(data, key), trusted)
    assert not isinstance(raised.value, BadSignature)   # it failed on the field


@pytest.mark.parametrize("payload", [
    b"not json", b"\xff\xfe\x00", b"[]", b"null", b"5", b'"text"', b"[" * 100_000,
])
def test_TC_UPD_04_payload_that_is_not_a_manifest_object_is_rejected(payload, key, trusted):
    """AC-044-7 — a signed payload that is not a JSON object offers nothing."""
    with pytest.raises(InvalidManifest):
        parse_envelope(signed(payload, key), trusted)


def test_TC_UPD_04_the_valid_baseline_does_parse(key, trusted):
    """AC-044-7 — guards the cases above: the unmodified fixture is accepted."""
    assert parse_envelope(signed(fields(), key), trusted).version == "1.3.0"


# ── TC-UPD-05 ────────────────────────────────────────────────────────────────

def test_TC_UPD_05_unknown_fields_are_ignored(key, trusted):
    """AC-044-7 — a later format may add fields without breaking this one."""
    data = fields(future_field={"anything": [1, 2, 3]}, channel="beta")
    data["assets"]["windows-x64"]["signature_url"] = "https://example.org/x.sig"
    manifest = parse_envelope(signed(data, key), trusted)

    assert manifest.version == "1.3.0"
    assert manifest.assets["windows-x64"] == Asset(
        "https://example.org/dl/setup.exe", 1234, SHA)


def test_TC_UPD_05_unknown_asset_keys_are_ignored_whatever_they_hold(key, trusted):
    """AC-044-9 — a platform this version has never heard of is not an error."""
    data = fields()
    data["assets"]["linux-x64"] = {"url": "http://elsewhere/ignored", "size": 0}
    data["assets"]["windows-arm64"] = "a shape this version does not know"
    manifest = parse_envelope(signed(data, key), trusted)

    assert set(manifest.assets) == {"windows-x64"}


# ── TC-UPD-08 ────────────────────────────────────────────────────────────────

def test_TC_UPD_08_either_key_in_the_list_verifies(trusted):
    """AC-044-7 — rotation: a manifest signed by the old or the new key parses."""
    old, new = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    both = (public_key_text(old), public_key_text(new))

    assert parse_envelope(signed(fields(), old), both).version == "1.3.0"
    assert parse_envelope(signed(fields(), new), both).version == "1.3.0"
    # Once the old key is dropped (the second release of the rotation), it stops
    # being believed.
    with pytest.raises(BadSignature):
        parse_envelope(signed(fields(), old), both[1:])


def test_TC_UPD_08_a_malformed_key_in_the_list_does_not_hide_a_good_one(key):
    """AC-044-7 — a typo in one key fails closed for it, not for the others."""
    good = public_key_text(key)
    listed = ("", "not base64!", "AAAA", base64.b64encode(b"x" * 33).decode(), good)

    assert parse_envelope(signed(fields(), key), listed).version == "1.3.0"
    with pytest.raises(BadSignature):
        parse_envelope(signed(fields(), key), listed[:-1])


# ── building ─────────────────────────────────────────────────────────────────

# ── TC-UPD-33 ────────────────────────────────────────────────────────────────

def test_TC_UPD_33_build_refuses_what_the_app_would_refuse():
    """AC-044-7 — the producer applies the consumer's rules, so they cannot drift."""
    good = dict(version="1.3.0", released="2026-11-02",
                notes_url="https://example.org/n", assets=all_assets())
    build_manifest(**good)

    for override in (
        {"version": "1"},
        {"version": "v1.3.0"},
        {"released": "tomorrow"},
        {"notes_url": "http://example.org/n"},
        {"assets": {"windows-x64": Asset("http://example.org/x", 1, SHA)}},
        {"assets": {"windows-x64": asset(size=0)}},
        {"assets": {"windows-x64": asset(sha="short")}},
    ):
        with pytest.raises(InvalidManifest):
            build_manifest(**{**good, **override})


def test_TC_UPD_33_build_refuses_an_asset_key_the_app_would_drop():
    """AC-044-9 — an installer must not silently vanish between here and a user."""
    with pytest.raises(InvalidManifest, match="linux-x64"):
        build_manifest("1.3.0", "2026-11-02", "https://example.org/n",
                       {"windows-x64": asset(), "linux-x64": asset()})


# ── TC-UPD-34 ────────────────────────────────────────────────────────────────

def test_TC_UPD_34_public_key_text_is_the_raw_key_in_base64(key):
    """AC-044-7 — the line ``--generate-key`` prints is what ``keys.py`` holds."""
    text = public_key_text(key)
    assert len(base64.b64decode(text, validate=True)) == 32
    assert text == public_key_text(key)                      # stable
    assert text != public_key_text(Ed25519PrivateKey.generate())


# ── the shipped keys.py ──────────────────────────────────────────────────────

# ── TC-UPD-35 ────────────────────────────────────────────────────────────────

def test_TC_UPD_35_shipped_keys_are_well_formed():
    """AC-044-7 — every built-in key is 32 raw bytes in base64 (a typo would
    otherwise just make that key silently useless)."""
    assert isinstance(keys.PUBLIC_KEYS, tuple)
    for text in keys.PUBLIC_KEYS:
        assert len(base64.b64decode(text, validate=True)) == 32
    assert len(set(keys.PUBLIC_KEYS)) == len(keys.PUBLIC_KEYS)


def test_TC_UPD_35_channel_url_is_empty_or_https():
    """AC-044-6 — the one URL the app reads is HTTPS once it is set."""
    assert keys.CHANNEL_URL == "" or keys.CHANNEL_URL.startswith("https://")
    assert "?" not in keys.CHANNEL_URL                        # AC-044-5: no query


def test_TC_UPD_35_product_id_is_the_bundle_identifier(monkeypatch):
    """AC-044-7 — a manifest names the product ``setup.py`` declares."""
    assert keys.PRODUCT_ID == bundle_plist(monkeypatch)["CFBundleIdentifier"]


def test_TC_UPD_35_the_manifest_module_loads_without_qt():
    """The release script imports it on a machine with no GUI stack."""
    code = ("import sys; import dicomviewer.update.manifest; "
            "sys.exit(any(m.split('.')[0] in ('PySide6', 'PyQt6') for m in sys.modules))")
    result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
