# Updater — implementation plan

Implements [SRS-044](requirements/SRS-044-check-for-and-install-updates.md)
(feature idea 5). The plan is ordered so that something useful ships early. The
first version with an updater has to be installed by hand on every machine, so
the check goes out on its own before in-place installation is built.

## The shape of it

```
 release (developer Mac)                         application
 ───────────────────────                         ───────────
 tag v1.3.0 ─► CI: installers + draft release
 check the installers (as today)
 publish_update.py v1.3.0
   ├─ fetch the draft's installers
   ├─ write the manifest (version, URLs, sizes, SHA-256)
   ├─ sign it (Ed25519, key never leaves this Mac)
   └─ publish installers + update.json ─────────►  GET <channel>/update.json
                                                    verify signature, newer?
                                                    ─► "1.3.0 is available"
                                                    Install and Restart
                                                    ├─ download, check size + SHA-256
                                                    ├─ Windows: run setup /SILENT
                                                    │  macOS:   stage bundle, check it
                                                    ├─ unsaved-edit guard
                                                    └─ quit ─► setup / swap script
                                                               ─► new version starts
                                                    next start: "Updated from 1.2.0 to 1.3.0"
```

Four small Qt-free modules do the work, and two Qt modules present it:

| Module | Qt | Responsibility |
|---|---|---|
| `dicomviewer/update/keys.py` | no | `CHANNEL_URL`, `PUBLIC_KEYS`, `PRODUCT_ID`, and nothing else, so a key change is a one-file diff anyone can review. |
| `dicomviewer/update/manifest.py` | no | Builds the manifest (for the publish script) and parses it (for the app), in one place so the two cannot drift apart. Signature check, `is_newer`, `asset_key()` (with Rosetta detection). Frozen dataclasses `Manifest` and `Asset`. |
| `dicomviewer/update/channel.py` | no | HTTPS only: `fetch_manifest()` and `download()`. Uses a `truststore` SSL context and a redirect handler that refuses anything but HTTPS. Errors: `NoConnection`, `Unreachable`, `InvalidResponse`, `DigestMismatch`, `Cancelled`. |
| `dicomviewer/update/install.py` | no | `install_plan()` returns either a way to install or the one-sentence reason there isn't one. `prepare()` stages the new bundle on macOS; `start()` spawns the setup program or the swap script; `clean_leftovers()`. |
| `dicomviewer/app/updates.py` | yes | `UpdatesMixin`, beside `RecentFilesMixin`: the two Help commands, the `update/*` settings, the deferred automatic check, the status-bar notice, the worker thread, and the guard-then-start step. |
| `dicomviewer/ui/update_dialog.py` | yes | One dialog with five states: checking, latest, available, failed, installing (with progress). |

New runtime dependencies: `cryptography`, for Ed25519 verification, and
`truststore`, so certificates are checked against the OS trust store. Corporate
TLS inspection roots live in that store, and a frozen Python's bundled OpenSSL
cannot see them. Networking stays on `urllib` in a worker thread rather than
`QtNetwork`, because `QtNetwork` would mean bundling Qt's TLS plugins through
two freezers.

## What the user sees

- **Help → Check for Updates…** (on macOS, in the application menu).
  The result is "DICOM Viewer 1.3.0 is available — you have 1.2.0", or "You
  have the latest version", or the reason the check failed.
- **Available** shows *Release Notes*, *Install and Restart* and *Later*. Where
  in-place installation is impossible it shows *Open Release Page* and one line
  saying why (for example, "This copy is running from the disk image. Move it to
  Applications to update it here.").
- **Install and Restart** shows download progress with *Cancel*, then the usual
  *Unsaved Changes* prompt if there are any. Then the app quits. On Windows a
  small installer progress window appears; on macOS nothing appears. The new
  version opens by itself.
- **Help → Check for Updates Automatically** is off by default. When it is on,
  the only sign of a check is a status-bar link, "Update available: 1.3.0",
  when there is one.

## Decisions to make before starting

| # | Decision | Recommendation |
|---|---|---|
| D1 | **Where the channel lives.** The repository is private, so the app can't read its releases without a token. The channel needs an HTTPS URL that anyone can read and that always serves the newest `update.json`. | **(a) A public companion repository** holding only release assets (for example `sintti/dicomviewer-releases`). It needs no server, and `…/releases/latest/download/update.json` always means "newest published release". The alternatives: **(b)** make this repository public, which uses the same URL scheme and lets the script upload to the existing draft; or **(c)** an internal HTTPS host. **Check first:** the binaries contain the Topcon private-tag handling, so whether they may be public at all is a question for your employer, not a technical one. If they may not, use (c). The app doesn't care which you pick: only `CHANNEL_URL` and the script's upload step change. |
| D2 | **Where the signing key lives.** | On the developer Mac, outside the repository: `~/.config/dicomviewer/update-signing-key.pem`, mode 600, overridable by `UPDATE_SIGNING_KEY`. Keep a backup in a password manager. **Not** a CI secret: if it were, anyone with access to the GitHub account could ship an update, and keeping that from happening is the whole point of the key. |
| D3 | **Ship the check before in-place installation.** | Yes: Phase 2 ships as 1.1.0. Every copy installed by hand before that is a copy that has to be updated by hand once. |

## Phase 0 — Spikes (S)

Four yes/no questions, each answered with a throwaway build, before any
production code is written. Each one decides a fallback.

| # | Question | If the answer is no |
|---|---|---|
| S1 | **macOS App Management (13+).** Can a `/bin/sh` script spawned by the notarized app, running after the app has exited, rename `/Applications/DICOM Viewer.app` and move a new bundle into its place, without a privacy prompt? Try macOS 14 and 15, with a signed build and an unsigned one. | Switch AC-044-14 to opening the verified disk image in Finder after quitting, and let the user drag the app across. Finder then handles replacing it and any permissions. |
| S2 | **Inno Setup silent upgrade.** Run `setup.exe /SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /RELAUNCH=1` over an existing installation. Over a per-user install, does it keep the folder and tasks and relaunch? Over an all-users install started from a non-elevated app, does it ask UAC and then relaunch as the original user (`runasoriginaluser`)? What happens with a second running copy that has unsaved edits? | Adjust the flags. If the second-copy case can lose edits, have the app refuse to install while another copy is running. |
| S3 | **Frozen dependencies.** Do `cryptography` and `truststore` freeze under py2app (both architectures) and PyInstaller, still pass notarization, and how many MB do they add? | Vendor a verify-only Ed25519 implementation (the RFC 8032 reference code, about 100 lines, public inputs only) instead of `cryptography`. |
| S4 | **The work network.** Does a `truststore` HTTPS GET to the D1 host succeed through the office proxy and TLS inspection? | Proxy auto-config (PAC) is the likely gap, since `urllib` reads only static proxy settings. Document it, and fall back to `QNetworkAccessManager` for the GET only. |

## Phase 1 — Release channel (S)

No user-visible change. The goal is that a release can carry a signed
`update.json` before any app can read one.

| Step | Change |
|---|---|
| 1a | `publish_update.py --generate-key` writes the private key (D2) and prints the public key line for `dicomviewer/update/keys.py`. Commit `keys.py` with that key and `CHANNEL_URL` (D1). |
| 1b | `manifest.py`: `build_manifest(version, released, notes_url, assets)` and `sign_envelope(payload, private_key)`, plus `parse_envelope()`, which Phase 2 uses. |
| 1c | `packaging/release/publish_update.py v1.3.0 [--publish]`: download the draft's installers with `gh release download`. Check them against `SHA256SUMS.txt`. Hash them itself to fill in the manifest. Sign it, then verify the signature against `keys.PUBLIC_KEYS`, which catches a key mismatch before anything ships. Create the release on the channel with the installers and `update.json`. With `--publish`, mark it latest; without, leave it as a pre-release for the Phase 5 rehearsal. |
| 1d | README → *Cutting a release*: step 4 becomes "check the installers, then run `publish_update.py`". |

**Tests:** TC-UPD-01 and TC-UPD-08 round-trip a manifest built and signed with a
key generated inside the test.

**Status.** Steps 1b, 1c and 1d are done, with the script's own tests
(TC-UPD-33 … TC-UPD-44) and the manifest cases that do not need Phase 2
(TC-UPD-01 … 05, 08). Step 1a is half done: `--generate-key` exists, but
`keys.py` still holds an empty `PUBLIC_KEYS` and `CHANNEL_URL`, because the key
has to be made on the developer's Mac (D2) and the URL waits on D1. The state
is safe: with no built-in key nothing verifies, so the application would refuse
every response, and `publish_update.py` refuses to sign until the key it holds
is listed. Choices the plan left open:

- `publish_update.py` takes `--channel-repo` rather than assuming a host, so the
  decision D1 only changes what is typed and `CHANNEL_URL`.
- Unknown asset keys are dropped before they are looked at, so a later format
  can add a platform in any shape. Known keys are validated in full.
- `build_manifest()` refuses an asset key the application would drop, and
  validates with the parser's own rules, so a manifest the script emits is one
  the application accepts.

## Phase 2 — Check and notify, released as 1.1.0 (M)

Covers AC-044-1 … AC-044-10 and AC-044-17. *Install and Restart* does not exist
yet: an available version offers *Open Release Page* only.

| Step | Change | ACs |
|---|---|---|
| 2a | `manifest.py`: `parse_envelope(raw, keys)` tries each key and rejects anything AC-044-7 rejects. `is_newer()` compares against `VERSION_INFO`. `asset_key()`: Windows → `windows-x64`; macOS → `macos-arm64` when `platform.machine()` is `arm64` or `sysctl.proc_translated` is 1, otherwise `macos-x86_64`. | 7, 8, 9 |
| 2b | `channel.py`: `fetch_manifest(url)` with a 15-second timeout, a 64 KiB response cap, no cookies, and User-Agent `DICOM-Viewer/<version>`. A loopback `http://` URL is accepted only when it came from `DICOMVIEWER_UPDATE_URL`. | 1, 5, 6 |
| 2c | `app/updates.py`: *Check for Updates…* (`MenuRole.ApplicationSpecificRole`, so macOS moves it to the app menu) and *Check for Updates Automatically* (checkable, `update/automatic`, default off). The automatic check is a `QTimer.singleShot(10_000)` after `show()`, skipped if `update/last_check` is under 24 hours old. The worker is a `QThread`. A found update becomes a clickable permanent widget in the status bar. | 1, 2, 3, 4 |
| 2d | `ui/update_dialog.py`: the checking, latest, available and failed states, with the reasons from AC-044-1 and AC-044-10. | 1, 10 |
| 2e | Logging: invalid responses are `WARNING` (and so problems); connection failures are `INFO`. The start-up log gets one line, `Updates: automatic|manual only; last check …`, and `diagnostics_report()` gets the same fields. | 3, 7, 17 |
| 2f | Freezing: add `cryptography` and `truststore` to `requirements.txt` and to py2app's `packages`; confirm PyInstaller picks them up. Under `DICOMVIEWER_SELFTEST`, the self-test also verifies RFC 8032 test vector 1 and builds the TLS context, then emits `UPDATER=ok`, which TC-E2E-09 asserts. | — |

**Done when** 1.1.0 is published through `publish_update.py`, installed by hand
on each user's machine, and its check reports "latest".

## Phase 3 — Download, verify, install on Windows (M)

Covers AC-044-11, AC-044-12, AC-044-15 and AC-044-16.

| Step | Change | ACs |
|---|---|---|
| 3a | `channel.download(asset, dest, progress, cancelled)`: streams to a `tempfile.mkdtemp(prefix="dicomviewer-update-")` folder, stops past `asset.size`, and checks size and SHA-256 at the end. On any failure or cancel it deletes what it wrote. | 11 |
| 3b | `install.py`, Windows: the copy counts as installed when an `unins*.exe` sits beside `sys.executable`, and as portable otherwise. A source checkout gets its own reason. A folder the user can't write sets the "Windows will ask for administrator permission" notice. | 10, 12 |
| 3c | `start()` on Windows: `Popen([setup, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/RELAUNCH=1", f"/LOG={log_dir}\\update-install.log"], creationflags=DETACHED_PROCESS \| CREATE_NEW_PROCESS_GROUP)`. | 12 |
| 3d | `dicomviewer.iss`: a `[Run]` entry `Filename: "{app}\{#AppExeName}"; Flags: nowait runasoriginaluser; Check: RelaunchRequested`, and a `[Code]` function that returns `ExpandConstant('{param:RELAUNCH\|0}') = '1'`. An interactive install is unchanged. | 12 |
| 3e | The guard-then-start step: run `_confirm_discard_if_modified()`, save the layout, write `update/pending` = {from, to, log path}, call `start()`, then `QApplication.quit()`. If the guard is cancelled, delete the download. | 15 |
| 3f | At start-up, before the window: read and clear `update/pending`. If the running version equals `to`, log `INFO` "Updated from A to B"; otherwise log a `WARNING` naming B and the log path. Delete `dicomviewer-update-*` temp folders. | 16 |
| 3g | CI, Windows job: after the existing silent install, run the same installer again as an upgrade, without `/DIR`. Assert the same folder, that the association survived, and that TC-E2E-09 passes against the result. This is TC-E2E-10. | 12 |

## Phase 4 — Install on macOS (M–L)

Covers AC-044-13 and AC-044-14, using the S1 design or its fallback.

| Step | Change | ACs |
|---|---|---|
| 4a | `install.py`, macOS: walk up from `sys.executable` to the `.app`. Return no install plan when the path contains `/AppTranslocation/` or is under `/Volumes/` on a read-only mount, when the parent folder isn't writable, or when running from source. | 10 |
| 4b | `prepare()`: `hdiutil attach -nobrowse -readonly -noautoopen -mountpoint <tmp>`, then `ditto` the `.app` into `<parent>/.DICOM Viewer.update/` (same volume, so the later move is a rename). Check `CFBundleIdentifier` and `CFBundleShortVersionString` with `plistlib`. If `codesign -dv` on the running bundle shows a `TeamIdentifier`, require `codesign --verify --deep --strict` and the same Team ID on the copy. Detach in `finally`. | 13 |
| 4c | `start()` on macOS writes the swap script below to the temp folder and runs it with `start_new_session=True`. Then comes the same guard-then-start step as 3e. `clean_leftovers()` (3f) also removes `<parent>/.DICOM Viewer.update/`: it only runs inside a running app, so the installed bundle is always there by then. | 14, 15, 16 |
| 4d | Tests on the macOS CI runner: build a small disk image with `hdiutil create`, holding a fake bundle; stage it, and test the mismatch cases. Run the swap script on fake bundles, both for success and for rollback (staged bundle missing). | 13, 14 |

The swap script. It is the only code that runs after the app has gone, so it is
kept short enough to read in one look:

```sh
#!/bin/sh
# swap <pid> <installed.app> <staged.app> <staging-dir> <log>
pid=$1 app=$2 new=$3 stage=$4
exec >>"$5" 2>&1
n=0
while kill -0 "$pid" 2>/dev/null; do          # wait for the app to exit
  n=$((n + 1)); [ "$n" -gt 600 ] && { echo "app did not exit"; rm -rf "$stage"; exit 1; }
  sleep 0.1
done
if mv "$app" "$stage/previous.app"; then
  if mv "$new" "$app"; then rm -rf "$stage"; echo "installed"
  else mv "$stage/previous.app" "$app"; echo "rolled back"; fi
fi
open "$app"
```

## Phase 5 — Release rehearsal and documentation (S)

Publish 1.2.0 to the channel as a pre-release (not latest). Rehearse with
`DICOMVIEWER_UPDATE_URL` pointing at its `update.json`. Once the rehearsal
passes, mark it latest: the rehearsal *is* the release.

| Machine and starting state | Expect |
|---|---|
| Windows 11, per-user install of 1.1.0 | Same folder; the association is kept; relaunches; log says "Updated from 1.1.0 to 1.2.0". |
| Windows 11, all-users install | UAC prompt. Accept: updated. Decline: app closed, still 1.1.0, and the next start records the problem. |
| Windows, portable zip | *Open Release Page*, with the reason. |
| macOS arm64, `/Applications`, admin user | Swapped and relaunched. |
| macOS Intel build on Apple silicon | The arm64 build is installed. |
| macOS, app run from the disk image | *Open Release Page* ("running from the disk image"). |
| macOS, standard user, app owned by an admin | *Open Release Page* ("can't write to Applications"). |
| Payload edited after signing | "Not valid", problem recorded, nothing offered. |
| Installer bytes altered on the host | Digest mismatch, file deleted, nothing installed. |
| Offline | Manual: "No connection". Automatic: nothing shown. |
| Unsaved edits, then *Cancel* at the guard | Nothing installed, session unchanged. |
| Office network (proxy, TLS inspection) | The check works (S4). |

**Documentation:** a README section *Updates* for users, saying what it
contacts and what it sends, in the one sentence SRS-044 promises. The
maintainer's *Cutting a release* section is updated too. SRS-044 becomes
*Implemented*, and feature idea 5 becomes *Done*.

## Test cases

| Case | Covers | Where |
|---|---|---|
| TC-UPD-01 | A manifest signed by a built-in key parses | `test_update_manifest.py` |
| TC-UPD-02 | Signed by an unknown key: rejected | 〃 |
| TC-UPD-03 | One payload byte changed: rejected | 〃 |
| TC-UPD-04 | Each malformed field (format, product, version, URL scheme, size, digest): rejected | 〃 |
| TC-UPD-05 | Unknown fields and asset keys are ignored | 〃 |
| TC-UPD-06 | Newer only; `1.10.0 > 1.9.0`; equal and lower are "latest" | 〃 |
| TC-UPD-07 | Asset key per platform, including Rosetta | 〃 |
| TC-UPD-08 | The second key in `PUBLIC_KEYS` verifies (rotation) | 〃 |
| TC-UPD-09 | Fetch from a loopback server; no query, cookie or identifiers; User-Agent | `test_update_channel.py` |
| TC-UPD-10 | Redirect to `http:` refused; non-loopback `http:` refused | 〃 |
| TC-UPD-11 | Connection refused, timeout, 404 and oversized response each map to their reason | 〃 |
| TC-UPD-12 | Digest mismatch: file deleted | 〃 |
| TC-UPD-13 | Longer than declared: stopped and deleted | 〃 |
| TC-UPD-14 | Cancel: partial file deleted | 〃 |
| TC-UPD-15 | The TLS context is the OS trust store | 〃 |
| TC-UPD-16 | Source checkout: no install plan, with its reason | `test_update_install.py` |
| TC-UPD-17 | Windows: installed / portable / not writable | 〃 |
| TC-UPD-18 | Windows: setup command line and detached start | 〃 |
| TC-UPD-19 | macOS: translocated, disk image, not writable | 〃 |
| TC-UPD-20 | macOS: staging from a real disk image; identifier or version mismatch removes it (macOS only) | 〃 |
| TC-UPD-21 | macOS: swap succeeds (macOS only) | 〃 |
| TC-UPD-22 | macOS: swap rolls back (macOS only) | 〃 |
| TC-UPD-23 | Next start: "Updated" or problem; leftovers removed | 〃 |
| TC-UPD-24 | Both commands exist in both modes; macOS menu role | `test_update_ui.py` |
| TC-UPD-25 | Off by default; no request at start-up (fetch spy) | 〃 |
| TC-UPD-26 | Automatic: deferred, at most once in 24 hours | 〃 |
| TC-UPD-27 | Automatic: notice, no dialog; a failure shows nothing | 〃 |
| TC-UPD-28 | Dialog text for latest, available, failed and not-installable-here | 〃 |
| TC-UPD-29 | Install runs the guard; *Cancel* installs nothing | 〃 |
| TC-UPD-30 | The window keeps processing events during a download | 〃 |
| TC-UPD-31 | Diagnostics report and start-up log lines | 〃 |
| TC-UPD-32 | An invalid response is recorded as a problem | 〃 |
| TC-UPD-33 | `build_manifest` refuses what the app would refuse, and any asset key it would drop | `test_update_manifest.py` |
| TC-UPD-34 | `public_key_text` is the raw key in base64 | 〃 |
| TC-UPD-35 | The shipped `keys.py` is well formed; `PRODUCT_ID` equals the bundle identifier; the manifest module loads without Qt | 〃 |
| TC-UPD-36 | Key generation: round trip, mode 600, never overwrites, unusable keys reported | `test_update_publish.py` |
| TC-UPD-37 | Checksum file parsing | 〃 |
| TC-UPD-38 | Assets hashed from the files; a mismatch, a missing file or checksum, or another version stops the release | 〃 |
| TC-UPD-39 | Only version tags | 〃 |
| TC-UPD-40 | `update.json` is signed, verified against `keys.PUBLIC_KEYS`, and parsed by the app; a key the app does not carry stops the release | 〃 |
| TC-UPD-41 | `--dry-run` runs no external command | 〃 |
| TC-UPD-42 | Release created on the channel: pre-release or latest, all files; nothing uploaded on a failed check or an existing release; the draft's notes reused | 〃 |
| TC-UPD-43 | Command-line errors are messages, not tracebacks; `--generate-key` output | 〃 |
| TC-UPD-44 | The script runs from any directory | 〃 |
| TC-E2E-09 | Frozen build emits `UPDATER=ok` | `test_e2e.py` |
| TC-E2E-10 | The setup program upgrades an existing install in place | CI, Windows job |

The network tests run against `http.server` on `127.0.0.1`, through the
loopback exception. No test touches the internet.

## Risks

| Risk | Mitigation |
|---|---|
| macOS blocks the bundle swap (App Management) | Spike S1 first; the Finder fallback is designed in advance. |
| Proxy auto-config networks | Spike S4. The failure is a clear "could not reach" message plus the release page, never a hang. |
| UAC declined on an all-users install leaves the app closed and not updated | Warned beforehand (AC-044-12); the next start reports it (AC-044-16). |
| A second running copy on Windows with unsaved edits | Spike S2 decides between relying on the installer's close request (which runs the guard) and refusing to install. |
| Signing key lost | Password-manager backup. Without it, everyone updates by hand once (SRS-044 notes). |
| Signing key leaked | Rotate through the key list; the leaked key is dropped in the next release. |
| A new native dependency breaks a frozen build | `UPDATER=ok` in TC-E2E-09, and notarization in CI, on every pull request. |
| The channel's "latest" points at the wrong release | `publish_update.py` marks latest explicitly; never mark it by hand. |

## Out of scope

The same as SRS-044's exclusions: delta updates, background installation,
beta channels, downgrades, Linux, updating the portable zip in place, forced
minimum versions, and telemetry.
