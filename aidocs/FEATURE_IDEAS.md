# Feature Ideas

A backlog of candidate features and research topics for the DICOM Viewer. Nothing
here is committed work — items graduate into `aidocs/requirements/` as SRS
documents once they are accepted.

Status legend: **Idea** (raw), **Research** (needs investigation before it can be
specified), **Ready** (well enough understood to write requirements for).

---

## 1. Dedicated settings view and settings architecture

**Status:** Idea

The application currently has no user-visible configuration surface. This item
covers both halves of the problem:

- A settings **architecture** — a single typed settings store with defaults,
  persistence (QSettings or a JSON file in the per-user config directory),
  change notification so open views update live, and migration when the schema
  changes between releases.
- A settings **view** — a dedicated dialog or panel grouping settings by
  category (general, viewing, dictionaries, updates), rather than scattering
  options through menus.

Open questions: per-user vs. per-machine scope, whether settings should be
exportable/importable for deployment across a clinic.

## 2. Setting for viewing/editing mode

**Status:** Ready

An explicit gate that puts the application into read-only viewing or full
editing. In viewing mode every mutation path is disabled — double-click editing
in the tag tree, the edit dialog, sector value editing, and save — so a file
cannot be modified by accident.

This matters because editing began as a verification aid for one specific work
project, not as a capability the general user of this viewer needs. The gate is
therefore not protecting access to editing; anyone who wants to edit a DICOM
file can do it in three lines of pydicom. Its job is to prevent accidents and to
define what the product is. An environment variable does both of those
completely, so that is the mechanism.

**Mechanism.** A single environment variable, `DICOMVIEWER_EDITING`, read once
at startup and resolved into one `editing_enabled` predicate. Editing is off
unless the variable is set to a truthy value. There is no UI for it and it is
not documented for end users. A single build ships to everyone; there is no
viewer/editor build split, which would otherwise mean four release artifacts
across Windows and macOS instead of two.

**Management.**

- Resolve the variable in exactly one place at startup and expose the result as
  an immutable property on the session; nothing else reads the environment.
- Treat unset, empty, `0`, `false`, and `no` as disabled; accept `1`, `true`,
  and `yes` as enabled, case-insensitively. Anything unrecognised is disabled,
  and says so in the log rather than failing silently.
- Read it once. Re-reading mid-session would let the mode change under open
  windows.
- Gate at construction, not just at invocation: when editing is off, the Edit
  and Save menu entries and toolbar buttons are not created at all, so there is
  nothing disabled-looking to ask about.
- Belt and braces on the write path — the save routine asserts the predicate
  independently, so that a missed UI gate cannot produce a file write.
- Surface the active mode somewhere unobtrusive, such as the status bar or the
  window title, so it is never ambiguous which mode a session is in.
- Tests should cover both states by setting the variable, which is why this is
  cheaper to verify than a build flag.

Explicitly **not** doing: obfuscating the variable name, hashing it, or
compiling the check to resist tampering. None of those change what a determined
user can do, and the threat model here is accident, not adversary.

This predicate is the seam that item 6 later reuses.

## 3. Support for private dictionaries

**Status:** Idea

Vendor private tags currently display as unknown elements with raw values. The
application should be able to load private data dictionaries so private blocks
resolve to readable names and VRs.

Points to settle: dictionary file format (pydicom's private dictionary structure,
or an importable JSON/CSV), where dictionaries are stored and how users add them,
how the private creator string is matched to the right dictionary, and whether
shipped dictionaries for common vendors (Topcon first) are bundled.

## 4. Research: broader DICOM support to generalise the application

**Status:** Research

The viewer is presently shaped around OCT reports and encapsulated PDF. Research
what it would take to serve a wider user base — which modalities, SOP classes,
and transfer syntaxes are worth supporting, what decompression dependencies each
implies, and which of them justify the added surface area.

Output of this research should be a written recommendation listing candidate
capabilities in priority order with rough effort estimates, not an
implementation.

## 5. Remote update support

**Status:** Research

Frozen builds are distributed manually today. Investigate an update mechanism:
an update check against a published manifest, download, signature verification,
and in-place replacement on both Windows and macOS. Note that macOS updates
interact with code signing and notarisation, and Windows updates interact with
the installer layout — the two platforms may need different mechanisms behind
one user-facing "check for updates" action.

Must be optional and disclosed, since it means the application talks to the
network.

## 6. Research: monetisation possibilities and architecture

**Status:** Research

Investigate viable commercial models (one-off licence, subscription, free viewer
with paid editing, site licence) and what each demands technically: licence key
issue and validation, offline grace periods, feature gating, and a trial mode.

**Architecture.** The question to answer first is where the feature gate lives,
and item 2 answers it: the `editing_enabled` predicate established there is the
gate. Monetisation does not add a second gating mechanism — it changes how that
one predicate is resolved, from an environment variable to a licence check. If
item 2 is built as described, this is a change to one resolver function rather
than a change threaded through the codebase.

**Environment variable management under a licensed build.** The variable does
not simply disappear when licensing arrives; it needs a defined relationship to
the licence.

- Keep resolution in the same single place. The resolver becomes: a valid
  licence enables editing; failing that, the environment variable enables it;
  failing both, editing is off.
- Decide deliberately whether the variable stays an override in released builds.
  Leaving it in makes the paid feature free to anyone who reads this document,
  so the likely answer is that it is compiled out or ignored in release builds
  and honoured only in development and internal builds — distinguished by a
  build-time constant, which is a reasonable use of a build flag even though
  gating the whole feature that way is not.
- Keep a developer path that does not require issuing yourself a licence, since
  the original purpose — verification testing for the work project — must keep
  working regardless of what the commercial model becomes.
- Log which resolver granted editing. When a support question arrives about why
  editing is or is not available, that line is the answer.

If licensing is adopted, the mechanism should be signed tokens (Ed25519, public
key in the binary, offline verification, grace period), accepting that a
client-side check is breakable. Its real job is making licence forgery
infeasible and keeping honest customers honest; institutional buyers do not run
cracked builds. Obfuscation and anti-tampering are not worth the effort.

Regulatory framing belongs in this research too: selling a tool that edits
clinical data raises questions this document does not attempt to answer.

---

## Additional suggestions

These were not on the original list but fit the same direction.

### 7. Anonymisation / de-identification

**Status:** Idea

One action that strips or replaces patient-identifying elements per a
configurable profile, with a preview of what will change before it is written.
This is the single most commonly requested capability in DICOM tooling and it
composes well with the private-dictionary work (private tags are exactly what
naive anonymisers miss).

### 8. Batch operations across a folder

**Status:** Idea

Apply an edit, an anonymisation profile, or an export to every file in a folder,
with a summary report of successes and failures. The sibling-file browsing
already in place implies users work with folders, not single files.

### 9. Tag diff between two files

**Status:** Idea

Open two datasets side by side and highlight elements that differ. Useful when
checking that an edit or an export pipeline did what was intended.

### 10. Export and reporting

**Status:** Idea

Export the tag tree to CSV or JSON, export the rendered image to PNG, and export
sector analysis values in a tabular form for downstream analysis.

### 11. Undo/redo for edits

**Status:** Idea

A proper edit history rather than the current modified/unmodified flag. Raises
user confidence in editing, which is a prerequisite for editing being the paid
half of the product in item 6.

### 12. Structured logging and a diagnostics view

**Status:** Idea

A log file plus an in-app view of recent warnings, so that a user reporting a
problem with an unusual file can send something actionable. This becomes more
valuable as the file variety widens under item 4.

### 13. Crash and usage telemetry (opt-in)

**Status:** Research

Opt-in, disclosed, and off by default. Worth researching alongside item 5 since
both need the same network and privacy story, and item 6 benefits from knowing
which features are actually used.
