# SRS-044 — Check for and install updates

| Field | Value |
|---|---|
| **ID** | SRS-044 |
| **Category** | Application behaviour |
| **Verification method** | Test; demonstration on real machines for AC-044-12 … AC-044-14 |
| **Source** | *Planned:* `dicomviewer/update/` (`keys.py`, `manifest.py`, `channel.py`, `install.py`), `dicomviewer/app/updates.py`, `dicomviewer/ui/update_dialog.py`, `dicomviewer/diagnostics.py`, `packaging/windows/dicomviewer.iss`, `packaging/release/publish_update.py` |
| **Status** | Specified |

## Requirement

The system shall check a signed release channel for a newer release when the
user asks, or automatically once the user has turned that on. It shall install
a newer release only at the user's request, only from a file whose authenticity
and integrity it has verified, and only after the unsaved-edit guard has let the
application exit. It shall replace the installed copy in place where the copy's
layout allows, and otherwise direct the user to the release page. It shall
report the outcome at the next start.

## Rationale

**Why now.** Releases are no longer handed out by hand: a version tag produces
signed installers and a draft release in CI. The tool also has users other than
its author now. Without an updater, a fixed bug stays unfixed for anyone who
doesn't hear about the fix.

**An updater is a way to run code on someone else's machine, by design.** So
the thing it trusts is decided first, and it is neither the network nor the
host. HTTPS shows the file came from the host. It does not show the host was
serving what the author released. Platform code signing is not the same on both
platforms: Windows signing is optional in this pipeline, and unsigned builds are
supported. The root of trust is therefore an **Ed25519 signature over the
release manifest, made with a key that never leaves the developer's machine**.
The manifest pins each installer's size and SHA-256 digest. Someone who takes
over the GitHub account, or the host, cannot ship an update. The person who
publishes the release is the person who signs it. That is the same human step
the release process already has ("check the installers, then publish the
draft").

**It asks before it acts, and it is off until switched on.** For a tool that
handles patient data, the question "does it phone home?" must have a one-sentence
answer: *only when you check, it downloads one small file from the release site,
and it sends nothing about you or your files.* A manual check is always
available. The automatic check is the user's choice, and so is every
installation.

**Each platform's own installer, where it has one.** On Windows the Inno Setup
installer already handles everything an upgrade needs: it keeps the folder, the
per-user or all-users scope and the chosen tasks, closes running copies, and
asks for elevation when the scope needs it. The updater runs that installer and
re-implements none of it. A drag-installed macOS app has no installer, so the
updater replaces the bundle itself. It keeps that to two renames and a rollback,
done by a short script that starts once the application has exited.

**Fall back rather than get clever.** A portable copy, a copy running from a
disk image or a translocated location, and a copy in a folder the user cannot
write can't be updated in place without elevated helpers or a second install
mechanism. Those copies get *Open Release Page* and one sentence explaining why.

**Newer only.** A bad release is replaced by a newer, fixed release, never by
going back to an older one. Allowing installs of older versions would let anyone
who replays an old, validly signed manifest push a known-bad version to users.

**Why not Sparkle and WinSparkle.** They are the standard updaters, and they
were weighed. Here they would mean two native frameworks bridged into Python
(PyObjC and ctypes), and an update UI outside Qt. They would also bring their
own quit path, which bypasses the unsaved-edit guard (SRS-009, SRS-037). On
macOS they add nested XPC helpers that have to be signed and notarized inside a
py2app bundle, and getting that right took a whole commit for this bundle as it
is. For one product with one installer per platform, integrating them would
cost more than the code they save.

**Deliberately excluded:** delta or patch updates, installing in the background
without asking, release channels (beta and so on), downgrades, Linux, updating
the Windows portable zip in place, a minimum-version policy that forces updates,
and any telemetry. A check reports nothing back (feature idea 13 stays separate).

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-044-1 | *Help → Check for Updates…* exists in every session, whatever the editing mode or packaging kind. On macOS it sits in the application menu, where Mac users look for it. It reports exactly one of three results: a newer version is available, naming it and the running version; the running version is the latest; or the check failed, with the reason in one sentence (no connection, the release site could not be reached, or its answer was not valid). |
| AC-044-2 | *Help → Check for Updates Automatically* is a checkable command. It is off unless the user has turned it on, and the choice is remembered between sessions. While it is on, one check runs per session, no sooner than 10 seconds after the window is shown, and only if 24 hours have passed since the last completed check. |
| AC-044-3 | An automatic check that finds a newer version shows a notice in the status bar, which opens the update dialog when clicked. It does not open a dialog or take focus by itself. An automatic check that finds nothing, or fails for lack of a connection, shows nothing and is recorded in the log only. |
| AC-044-4 | With automatic checks off, the application makes no network request until the user chooses *Check for Updates…*. |
| AC-044-5 | Requests go only to the channel URL built into the application, and to asset URLs named in a manifest that passed AC-044-7. They carry no query string, no cookies, no identifiers and nothing about open files. The User-Agent names the product and its version, and nothing else. |
| AC-044-6 | Every request and every redirect uses HTTPS, with certificates validated against the operating system's trust store. A redirect to any other scheme fails the check. The one exception: a channel URL overridden by `DICOMVIEWER_UPDATE_URL` to a loopback address may use HTTP. |
| AC-044-7 | A channel response is believed only if its signature is a valid Ed25519 signature, by one of the public keys built into the application, over the payload bytes exactly as received. The payload must also be format 1, name this product, carry a dotted-numeric version, and give every asset an HTTPS URL, a positive size and a SHA-256 digest. Any other response fails the check as not valid, is recorded as a problem per SRS-042, and offers nothing. |
| AC-044-8 | A version is offered only when it is greater than the running version, compared component by component as integers per AC-039-1. An equal or lower version is reported as the latest. No path installs an older version. |
| AC-044-9 | The asset installed is `windows-x64` on Windows; `macos-arm64` on Apple silicon, including when the running build is the Intel one under Rosetta; and `macos-x86_64` on an Intel Mac. A newer version with no asset for this computer is reported as available but not installable here, and the release page is offered. |
| AC-044-10 | The dialog for an available version offers *Install and Restart* only where an in-place installation is possible (AC-044-12, AC-044-13). Otherwise it says why in one sentence — a portable copy; a copy running from a disk image or a translocated location; a location this user cannot write; or a source checkout — and offers *Open Release Page* instead. Either way it links the release notes. |
| AC-044-11 | Downloading starts only when the user chooses *Install and Restart*. It runs without blocking the window, shows progress, and can be cancelled. The file goes to a temporary location, and a download that exceeds the declared size is stopped. When the download ends, its size and SHA-256 digest must equal the manifest's. Otherwise the file is deleted, nothing is installed, and the failure is reported and recorded as a problem. |
| AC-044-12 | On Windows, for a copy installed by the setup program, the verified setup program is started in silent mode. It upgrades the existing installation in place, keeping its folder, its per-user or all-users scope, and the user's earlier choices of shortcuts and file association, and starts the new version when it finishes. When the installation folder is not writable by the user, the dialog says beforehand that Windows will ask for administrator permission. |
| AC-044-13 | On macOS, for a bundle in a location the user can write, the new bundle is copied out of the verified disk image into a staging folder beside the installed bundle. Before the application exits, the copy is checked: its bundle identifier must equal the running one's and its version the manifest's. When the running bundle has a Developer ID signature, the new one must also have a valid signature from the same Team ID. A failed check removes the staging folder and leaves the installed bundle untouched. |
| AC-044-14 | On macOS the installed bundle is replaced only after the application process has exited: the old bundle is moved aside and the new one moved into its place. If the second move fails, the old bundle is moved back. Either way the application is started again, and no outcome leaves the location without a bundle. |
| AC-044-15 | Before the application exits to install, it runs the same unsaved-edit guard as *Quit* (SRS-009, SRS-037). *Cancel* at the guard cancels the installation: the download and any staging folder are removed, and the session continues unchanged. |
| AC-044-16 | The next start reports the outcome of the installation it was handed. If the running version is the new one, the log says "Updated from A to B". Otherwise a problem is recorded per SRS-042, naming the version that was not installed and where the installer's log is. That start also removes downloads and staging folders left by an interrupted installation. |
| AC-044-17 | The diagnostics report of SRS-042 and the start-up log state whether automatic checks are on, when the last check completed, and what it found. |

## Update channel contract

The application reads one file from one fixed URL. Each release publishes it
beside the installers, and the URL always resolves to the newest published
release's copy. The release process must produce exactly this:

```json
{
  "payload": "<base64 of the manifest's UTF-8 JSON bytes>",
  "signature": "<base64 of the Ed25519 signature over those bytes>"
}
```

The manifest, once decoded:

```json
{
  "format": 1,
  "product": "com.dicomviewer.app",
  "version": "1.3.0",
  "released": "2026-11-02",
  "notes_url": "https://…/releases/tag/v1.3.0",
  "assets": {
    "windows-x64":  {"url": "https://…/DICOMViewer-1.3.0-windows-x64-setup.exe", "size": 48123456, "sha256": "…64 hex…"},
    "macos-arm64":  {"url": "https://…/DICOMViewer-1.3.0-macos-arm64.dmg",       "size": 61234567, "sha256": "…"},
    "macos-x86_64": {"url": "https://…/DICOMViewer-1.3.0-macos-x86_64.dmg",      "size": 63456789, "sha256": "…"}
  }
}
```

- The signature covers the decoded payload bytes exactly as received. Nothing
  is canonicalised, so no two parsers can disagree about what was signed.
- One file rather than a manifest plus a detached signature, so no reader can
  get one release's manifest together with the next release's signature while a
  release is being published.
- `format` and `product` are inside the signed bytes, so neither can be swapped
  out from under the signature.
- Unknown fields and unknown asset keys are ignored. A later format adds fields
  without breaking the versions already installed.
- The Windows portable zip is not listed: it is not updated in place (AC-044-10).

## Traceability

- To be verified by `tests/test_update_manifest.py`, `tests/test_update_channel.py`,
  `tests/test_update_install.py` and `tests/test_update_ui.py`, cases
  `TC-UPD-01` onwards, each citing the criterion it covers.
  [`../UPDATER_PLAN.md`](../UPDATER_PLAN.md) maps the cases to criteria. As
  with SRS-039 … SRS-043, the IDs live with the tests rather than in
  [`../TEST_CASES.md`](../TEST_CASES.md).
- AC-044-12 … AC-044-14 also need a release rehearsal on real machines, because
  CI cannot exercise UAC, Gatekeeper or a relaunch. The rehearsal matrix is in
  the plan.
- TC-E2E-09 gains one line: the frozen build verifies an RFC 8032 Ed25519 test
  vector and builds its TLS context, so a bundle missing the updater's
  dependencies fails before it ships.
- Reports through SRS-042: invalid responses, failed digests and failed
  installations are problems; everything else is log lines.
- Builds on SRS-039: the running version is `dicomviewer.version.VERSION_INFO`,
  and the product identifier is the bundle identifier `setup.py` declares.

## Notes

**Settings.** The automatic-check choice, the time and result of the last
check, and the pending installation that AC-044-16 reports on are kept in the
window's `QSettings` under `update/`, next to the editing choice. They move to
feature idea 1's settings store with the rest.

**`DICOMVIEWER_UPDATE_URL`** overrides the channel URL, for rehearsing a
release before it is marked latest. It cannot override the keys: whatever it
points at must still be signed by a key built into the application. It joins
`DICOMVIEWER_EDITING` and the `DICOMVIEWER_LOG_*` variables.

**The first updater is installed by hand.** No copy in use today has an
updater, so every user installs the first version that carries one manually.
That is the argument for shipping the check (AC-044-1 … AC-044-10) as early as
possible, ahead of in-place installation.

**Key custody and rotation.** The application carries a list of public keys,
not one. Rotating keys takes two releases: one signed with the old key that
adds the new key, then one signed with the new key that drops the old one. If
the private key is lost, every copy in use has to be updated by hand once. The
plan says where the key is kept and how it is backed up.

This requirement is feature idea 5 from
[`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md).
