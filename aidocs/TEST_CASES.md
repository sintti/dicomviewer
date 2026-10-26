# DICOM Viewer — Test Case Specifications

**Round 3 final.**

Companion to [TEST_PLAN.md](TEST_PLAN.md). One entry per concrete, executable test case,
organised under the same subsection headings as TEST_PLAN §3 (3.1 … 3.14). Requirements are
cited as `SRS-0xx` with `AC-0xx-n` acceptance criteria; code-review findings as `D2` / `M5` /
`P1` / `S3` / `Q6`.

> **Note on file references.** This document was written against commit
> `e10dfd5`, when the whole application was a single 1,871-line `main.py`, and
> its `main.py:<line>` citations are preserved as the record of that analysis.
> The code now lives in the `dicomviewer` package; see the project structure in
> [../README.md](../README.md) for where each area moved, or
> [requirements/](requirements/), whose sources name the current modules.

---

## Revision history

### Round 3 — product-owner review responses (final)

Answers to the Round 2 review in `po-review-round-2.md` (verdict: *Approve with changes*, no
blockers, 5 targeted findings + 6 minor wording items). Round 3 renumbers nothing and appends no
new IDs — every change is an in-place edit.

**Round 2 findings actioned**

- **Finding 1 — TC-IMG-09 mis-grounded against a non-existent SRS-024 deviation.** AC-024-4 as
  written at `e10dfd5` *mandates* the global-max inversion reference ("subtracting each value from
  the maximum of the whole decoded array, taken before any frame splitting"), and SRS-024 records
  no Known deviation for it. **TC-IMG-09 recast from `EXPECTED-FAIL (M5)` to PASS**, asserting that
  AC-024-4 clause verbatim; `medical-correctness` tag dropped (its failure mode is the
  M5-preferred behaviour, not a wrong image). Traceability-matrix row restored:
  `AC-024-4 → TC-IMG-02, TC-IMG-09, TC-IMG-55`. A note on TC-IMG-09 records that code-review M5's
  "second fault" (per-displayed-frame maximum) is a **spec change**, not a bug fix, pending the
  requirements owner's ruling. The M5-vs-AC-024-4 divergence is flagged prominently in
  "Coverage gaps & open questions" as a requirements-owner decision item. **Resolved.**
- **Finding 2 — TC-TREE-23 mislabelled Widget.** Relabelled **Integration**: it drives `load_file`
  on the full main window and types into the main-window **toolbar** filter `QLineEdit` (not a
  `DicomTagTree` member) — the exact criterion that moved TC-TREE-22 in Round 1 (TEST_PLAN §2).
  Case note added mirroring TC-TREE-22's. **Resolved.**
- **Finding 3 — AC-011-6 second sentence "GAP closed" over-claimed.** The contract lives on the
  **SQ** branch of `format_value` (`main.py:78`, `len()` un-guarded). **TC-FMT-06 case (c) changed**
  from "a non-binary, non-SQ element whose `len()` raises" (a path that has no `len()` call) to an
  **SQ element whose `.value.__len__` raises** (`ds_bad_element("sq_len_raises")`), asserting
  `pytest.raises` propagation out of `format_value`. AC-011-6 sentence 2 **stays covered** (case
  body now actually exercises the contract); the "ACs not fully covered" entry is corrected to name
  the SQ branch. **Resolved.**
- **Finding 4 — `medical-correctness` tag mis-applied to TC-SPANEL-13.** Tag **removed** (the case
  asserts a *Save Failed* dialog appears, not a wrong stored value); **P0 retained** (D3 cluster /
  data-loss path already gates its scheduling). TC-IMG-55 keeps the tag (genuine wrong-image
  direction concern, re-confirmed). **Resolved.**
- **Finding 5 — TC-MAC-10 fixture hazard.** One-line fixture constraint added: the index-2
  "non-macula" object must **omit at least one** of the stripped macula labels
  `S, NS, NI, I, TI, TS`, because RNFL's stripped label set is a superset of the macula six and a
  careless fixture edit using RNFL stripped labels would pass `all(k in data for k in labels)`
  (`main.py:1280`) and silently invert the test. **Resolved.**

**Minor wording items actioned**

- *Minor 1* — TC-A2P-04 trace line reworded to "Traces SRS-024 Known deviation 2 (neighbour PASS
  for AC-023-3 / AC-024-3: TC-IMG-03, TC-IMG-54)" so the AC-023-3 citation no longer reads as a
  coverage claim.
- *Minor 2* — TC-PSV-02 expected result drops "(normalised)"; now says it returns the fixed
  constant `NA_VALUE` (`"n/a"`) whenever `_is_na()` is true.
- *Minor 3* — Round 2 Blocking #1 bullet tightened so it no longer implies the mixed
  PASS/xfail parametrised `TC-FOLDER-16` literally carries the "asserts no AC as satisfied today"
  phrase.
- *Minor 4* — TC-IMG-56 note cites `main.py:517-522` for the bare `except` that swallows the YBR
  conversion error (per code-review M3), so the "renders without raising" result is not misread as
  clean behaviour.
- *Minor 5* — Document-status level counts adjusted for TC-TREE-23's Widget→Integration move.
- *Minor 6* — §3.1 `_natural_key` / `_is_browsable` ruling block corrected: `_is_browsable` reads
  the **class** attribute `DICOM_EXTS` via `self`, not an instance attribute.

**Carried into Phase 0 unchanged** — the D2 fault-injection `save_as` wrapper fixture (open
question #3) and the Finder-double-click half of AC-004-1 remain known gaps with their existing
rationale; both are listed in "Coverage gaps & open questions" / "Phase-0 fixture risks".

### Round 2 — product-owner review responses

Answers to the Round 1 review in `po-review-round-1.md`. IDs are stable; Round 2 only appends
(`TC-RNFL-11`, `TC-MAC-10`, `TC-IMG-54..56`, `TC-SPANEL-13`, `TC-OPEN-27`, `TC-OPEN-28`,
`TC-E2E-11`, `TC-TREE-23`, `TC-TREE-24`) and edits in place.

**Blocking issues**

- **Blocking #1 — un-entangle currently-passing ACs from strict-xfail cases.** Every strict-xfail
  case that folded a conforming AC into a known-bad baseline is split into a PASS case (the AC that
  holds today) plus a deviation-only `xfail(strict=True)` case:
  - `TC-SPANEL-10` split → new **`TC-SPANEL-13`** (PASS, AC-032-11: failed write-back shows a
    *Save Failed* warning naming the error); `TC-SPANEL-10` keeps only the D3 ordering deviation.
  - `TC-IMG-52` split → new **`TC-IMG-54`** (PASS, AC-024-3: PALETTE COLOR classed as colour, W/L
    hidden); `TC-IMG-52` keeps only the M2 LUT-not-applied deviation.
  - `TC-IMG-09` split → new **`TC-IMG-55`** (PASS, AC-024-4: multi-frame MONOCHROME1 inversion
    *direction*); `TC-IMG-09` keeps only the M5 global-max-reference deviation. *[Superseded in
    Round 3 — see Round 3 finding 1: AC-024-4 mandates the global-max reference, so `TC-IMG-09` was
    recast to PASS and the M5 point escalated to the requirements owner.]*
  - `TC-IMG-51` split → new **`TC-IMG-56`** (PASS, AC-024-3 for YBR: classed colour, W/L hidden,
    renders without raising); `TC-IMG-51` keeps only the M3 silent-conversion-failure deviation.
  - `TC-OPEN-26` split → steps 1–3 stay PASS; the bogus-token step becomes new **`TC-OPEN-27`**
    (`xfail(strict=True)`, Q7).
  - `TC-E2E-10` split → steps 1–4 stay PASS; the non-path-token step becomes new **`TC-E2E-11`**
    (`xfail(strict=True)`, Q7).
  - Full sweep of the remaining expected-fail cases (`TC-A2P-04`, `TC-A2P-06`, `TC-IMG-08`,
    `TC-IMG-14`, `TC-IMG-21`, `TC-IMG-35`, `TC-IMG-45`, `TC-IMG-53`, `TC-FOLDER-09`, `TC-EDIT-04`,
    `TC-SAVE-04`, `TC-SAVE-08`, `TC-SAVE-16`, `TC-SPANEL-09`, `TC-SPANEL-11`, `TC-PARSE-12`,
    `TC-SHELL-05`, `TC-SHELL-11`, plus the sub-entries of `TC-E2E-08`): none folds a conforming
    AC — each is a pure known-bad baseline citing only a *Known deviation* / limitation line — and
    a one-line **"asserts no AC as satisfied today"** note plus a pointer to the PASS case that
    covers the neighbouring conforming AC was added to each. The parametrised `TC-FOLDER-16` is a
    **mixed** PASS (param e) / xfail (params a–d, f) case, not a pure baseline, so it carries that
    note only on its xfail params — the uniform-phrasing claim above is about the pure-baseline
    cases. `TC-TREE-04` and `TC-TED-04` already carried a PASS arm (the darwin branch) and were
    left as-is.
- **Blocking #2 — AC-030-1 negative selection.** New **`TC-RNFL-11`**: an item carrying all twelve
  `12_*` keys but a non-`TSNIT`/`RNFL` `(3F93,1020)`/`(3F93,1021)` is rejected and a later genuine
  TSNIT/RNFL item wins. Source checked: `main.py:1327-1331` does test
  `t1020 != "TSNIT" or t1021 != "RNFL"` — the discriminator exists, so this case PASSES today and
  **no new finding / Known deviation is needed**. Analogous macula case added as **`TC-MAC-10`**
  (index-2 probe item holding a non-macula JSON object is not matched; a later correct 6-key item
  wins).
- **Blocking #3 — `TC-PSV-04` over-specified contract.** Rewritten so the primary assertion is the
  observable AC-030-9 / AC-031-9 outcome (item skipped, search continues, no exception escapes
  `_try_auto_*`). Source now read: `_parse_sector_value` calls `_lenient_float`, which **raises**
  (`ValueError` for non-numeric text, `TypeError` for `None`) — there is no failure sentinel; only
  the `n/a` marker returns a sentinel (`NA_VALUE`). Both `_try_auto_rnfl` and `_try_auto_macula`
  wrap the call in `except (ValueError, TypeError): continue` (`main.py:1284-1288`, `1346-1350`).
  The raise-vs-sentinel fact is now a confirmed secondary assertion, not an open question. Bad
  datum `"1,2"` (which `_lenient_float` accepts as `1.2` via comma-swap) replaced with `"1,2,3"`.
  `TC-PSV-03` likewise rewritten to the real contract (direct `None` → `TypeError`, `""` →
  `ValueError`; the "no value" result is produced by the *caller's* `if … is not None` guard, not
  by `_parse_sector_value`).
- **Blocking #4 — colour channel order.** `TC-A2P-03` now uses an RGB fixture with three known
  pixels (pure red / green / blue) and asserts the read-back channel values in order; a BGR swap
  fails the case. `TC-IMG-51`'s conforming target and the new `TC-IMG-56` assert YBR triples decode
  to their known RGB equivalents (a broken YBR→RGB matrix fails).

**Major gaps**

- **#1 medical-correctness priority.** Added a `medical-correctness` tag to the Priority line of
  `TC-IMG-53` (M1), `TC-IMG-52` / `TC-A2P-04` (M2), `TC-IMG-51` (M3) and `TC-IMG-08` / `TC-IMG-09`
  / `TC-IMG-14` (M5) so Phase 2/6 scheduling cannot bury them behind string checks. *[Round 3:
  the tag was removed from `TC-IMG-09` when it was recast to PASS — Round 3 finding 1 — and from
  `TC-SPANEL-13` — Round 3 finding 4.]* `TC-SPANEL-11`
  and `TC-SAVE-15` (S3) promoted **P1 → P0** (named trigger of the D2 original-file-destruction
  path).
- **#2 verifiability wording.** `TC-IMG-46` now spies on the `QPixmap.scaled(...)` call and asserts
  `Qt.KeepAspectRatio` + `Qt.SmoothTransformation`. `TC-IMG-25` / `TC-IMG-30` / `TC-E2E-04` state
  the mechanism (`QPixmap.toImage()` byte-hash inequality). `TC-SHELL-15` and the raise/focus half
  of `TC-OPEN-22` now spy on `show` / `raise_` / `activateWindow` calls (observable headlessly)
  rather than asserting window state under offscreen Qt.
- **#3 boundary cases.** New **`TC-OPEN-28`** (`load_file` on a path that is a directory →
  AC-007-1). New **`TC-TREE-24`** (filter string matching nothing → every row hidden, no crash).
  `TC-TED-06` gains an empty-JSON-array sub-step (AC-021-4). `TC-IMG-44` fixture-feasibility note
  added (use a captured byte blob / PyMuPDF-generated file). `TC-TREE-14` gains the AC-018-5
  "no message shown / row still selected" assertions.
- **#4 test-level relabels.** `TC-OPEN-25` Integration → **Unit** (static data assertion).
  `TC-SPANEL-04..12` Integration → **Widget**. `TC-TREE-22` Widget → **Integration**.
- **#5 traceability over-claims.** Matrix annotated: AC-022-3's bullet is `TC-EDIT-06` (SPANEL-04
  is signal-only); AC-017-4's value assignment is `TC-TED-01` step 6 (TREE-13 is routing-only);
  AC-018-5 moved onto `TC-TREE-14` (the blocked-row case).

**Minor suggestions** — `TC-TREE-01` de-circularised (literal expected strings for one binary and
one ordinary row). `TC-PARSE-09` / `TC-PARSE-10` backslash literals spelled out. Intentional
duplicates tagged (`TC-OPEN-26`⟷`TC-E2E-10`, `TC-FOLDER-08`⟷`TC-SHELL-08`). `TC-A2P-06` marked
deferrable to Phase 7 (no AC, not release-gating). `TC-SAVE-16` Priority rubric divergence noted.
`ds_encap_pdf(pages=N)` multi-page builder flagged as a Phase-0 fixture risk. New **`TC-TREE-23`**
adds the dedicated AC-014-11 case (spy on `DicomTagTree.filter` during `load_file`).

**Open-question rulings folded in**

1. **AC count.** The Round 1 "yields 280" line was an arithmetic slip. The 38 SRS files enumerate
   **295** ACs (per-file counts re-verified against the tables:
   `5,4,5,4,10,4,5,11,6,11,7,7,6,12,5,5,9,5,10,7,8,7,8,6,11,9,7,8,10,11,11,11,6,10,10,8,8,8` →
   sum 295, matching `requirements/README.md`). The traceability matrix already enumerates each
   file's ACs individually; it was re-walked and covers all 295 with no AC left unlisted.
2. **`main()` self-test seam.** Adopt an **environment-variable** seam
   (`DICOMVIEWER_SELFTEST=1` → `window.show()` then `QTimer.singleShot(0, app.quit)`), *not* a
   `--selftest` CLI flag (a flag is the wrong shape for a bug about mishandling the first
   argument). Preferred companion refactor: `main()` returns `(app, window)` before `app.exec()`
   for in-process E2E. `TC-OPEN-26/27` and `TC-E2E-10/11` updated to name the env-var seam; they
   do not drop to GAP.
3. **`_is_browsable` / `_natural_key`.** Ruling: extract both to module-level free functions in
   Phase 0. `TC-BROW-*` / `TC-NKEY-*` now target the free functions directly (the "bound method
   with stub `self`" wording is removed).
4. **AC-033 "on every load" includes re-loading the same path.** `TC-SHELL-12` gains a step: load a
   sector file, switch to Image manually, re-load the *same* file, assert Sector Analysis is raised
   again.
5. **`TC-TREE-22` level.** Ruling: Integration (main-window toolbar widget wired to the tree).
6. **`TC-OPEN-25`.** Keep the check; relabel its level (static data assertion) and note it is the
   single permitted packaging-data check because AC-004-4 names the bundle declaration.

**GAP items closed**

- AC-014-11 — now has a dedicated case (`TC-TREE-23`); gaps table updated from *Partial* to
  covered.
- AC-011-6 (2nd sentence) — direct `format_value` assertion added to `TC-FMT-06`; gaps table
  updated. *[Round 3 finding 3: TC-FMT-06 case (c) corrected to an SQ-length-raises element — the
  branch AC-011-6 sentence 2 actually names — so the assertion genuinely exercises the contract.]*

---

## Conventions

- **ID** — `TC-<AREA><nn>`. Stable. Later rounds append new numbers; they never renumber or
  reuse an existing one.
- **Level** — Unit / Widget / Integration / E2E, per the TEST_PLAN §2 definitions.
- **Priority** — risk-driven:
  - **P0** — tied to a *critical* code-review finding (D1/D2/D3) or a data-loss path.
  - **P1** — tied to a *major* finding (M1–M3, M5, P1–P2, S1–S3, B1, Q1–Q2) **or** verifies a
    requirement whose README status is *Deviation*.
  - **P2** — verifies an *Implemented* requirement with no associated finding.
  - Where the Priority follows requirement status rather than finding severity (or vice-versa),
    the divergence is called out in the case's Notes so it does not read as an error (e.g.
    `TC-SAVE-16`).
- **`medical-correctness` tag** (Round 2) — appended to the Priority line of cases whose failure
  renders a *convincing wrong image or wrong stored value* (M1/M2/M3/M5 render faults; the S3
  `str`→`UN` payload write). Phase 2/6 scheduling must not defer a `medical-correctness` case
  behind string/label checks of the same nominal priority.
- **Deviation** line on each case:
  - `PASS` — the case asserts conforming behaviour and is expected to pass today.
  - `EXPECTED-FAIL (<finding>)` — the case locks in a **known-bad baseline**. It is written
    `xfail(strict=True)` (or `strict=False` where the outcome is runtime/version dependent, always
    noted); when the finding is fixed the xfail flips to an unexpected pass, forcing the engineer
    to replace the assertion with the conforming expectation stated in the case's *Target* note. A
    known-bad baseline is never asserted as "correct", and (Round 2) every `EXPECTED-FAIL` case
    carries an explicit **"asserts no AC as satisfied today"** note — any conforming AC that used
    to be entangled in an xfail now has its own PASS case.
- **Fixtures / test data** — every dataset is **synthetic, built in-memory** from the fixture
  factory planned in TEST_PLAN §5. No real patient file is referenced anywhere.
- Unless stated otherwise, every Widget / Integration / E2E case runs under
  `QT_QPA_PLATFORM=offscreen` with a session-scoped headless `QApplication` (TEST_PLAN §6) and,
  where settings are touched, an isolated `QSettings` scope (TEST_PLAN §5), never
  `DicomViewer/DicomViewer`.

### Fixture-factory vocabulary (planned module, not yet written — TEST_PLAN §5, Phase 0)

| Builder | Produces |
|---|---|
| `ds_min()` | bare `Dataset`, no preamble, a handful of string/UI elements, no pixel data |
| `ds_flat_multivr()` | one dataset with one element of each of DS, IS, UI, PN, DA, LO, US, SQ(1 item), OB(Pixel Data) |
| `ds_nested_sq(depth)` | dataset with an SQ nested `depth` levels deep, ≥2 items at each level |
| `ds_bad_element(kind)` | dataset carrying one element that raises on retrieval/format; `kind ∈ {comma_ds, undecodable_un, sq_len_raises}` |
| `ds_monochrome2(frames=1, bits=16)` | grayscale MONOCHROME2, synthetic ramp pixel array |
| `ds_monochrome1(frames=1)` | grayscale MONOCHROME1, synthetic ramp |
| `ds_rgb(frames=1)` | 3-samples-per-pixel RGB, PhotometricInterpretation `RGB` |
| `ds_palette()` | PhotometricInterpretation `PALETTE COLOR` with red/green/blue LUT descriptors |
| `ds_ybr()` | PhotometricInterpretation `YBR_FULL` |
| `ds_multiframe_gray(n)` | MONOCHROME2, `NumberOfFrames=n`, 3-D array `(n, R, C)` |
| `ds_wl(center, width, multi=False, as_str=False)` | grayscale + explicit `WindowCenter`/`WindowWidth` |
| `ds_topcon(kind)` | private seq `(3F93,101F)`; `kind ∈ {rnfl, macula, both, rnfl_bytes, macula_bytes, missing_key, bad_json, na_values, no_seq, empty_seq, un_vr}` |
| `ds_encap_pdf(pages=1, payload="valid"\|"corrupt"\|"empty"\|"not_pdf", with_pixels=False)` | SOP Class `1.2.840.10008.5.1.4.1.1.104.1`, `EncapsulatedDocument` = generated minimal PDF bytes |
| `ds_malformed(kind)` | `kind ∈ {no_preamble, comma_ds, truncated, non_dicom}` |
| `qfd(monkeypatch, path)` / `qmb(monkeypatch, button)` / `qid(monkeypatch, text, ok)` | monkeypatch `QFileDialog` / `QMessageBox` / `QInputDialog` static methods to fixed returns (TEST_PLAN §2, §5) |

---

## 3.1 Pure logic — module-level helpers (Unit)

No `QApplication`. Fastest, highest-value tier.

### `format_value()` — SRS-011

**TC-FMT-01 — Pixel Data renders as byte-count summary**
- Level Unit · Priority P1 · Traces [SRS-011](requirements/SRS-011-format-element-values-for-display.md) AC-011-1
- Fixtures: none (pure). Data: `DataElement((0x7FE0,0x0010), "OW", b"\x00" * 4096)`.
- Steps: 1) call `format_value(elem)`.
- Expected: 1) returns exactly `[Pixel Data: 4,096 bytes]`, thousands separator present — AC-011-1.
- Deviation: PASS.

**TC-FMT-02 — Binary-VR element renders as byte-count summary**
- Level Unit · Priority P1 · Traces SRS-011 AC-011-2
- Data: one element per VR in `{OB,OW,OD,OF,OL,OV,UN}`, each value `b"\x00"*1234` (parametrised).
- Steps: 1) call `format_value(elem)` for each VR.
- Expected: 1) each returns `[Binary: 1,234 bytes]` — AC-011-2.
- Deviation: PASS.

**TC-FMT-03 — SQ element renders as item count with singular/plural**
- Level Unit · Priority P2 · Traces SRS-011 AC-011-3
- Data: SQ element with 1 item; second with 3 items.
- Steps: 1) `format_value` on the 1-item SQ; 2) on the 3-item SQ.
- Expected: 1) `[Sequence: 1 item]`; 2) `[Sequence: 3 items]` — AC-011-3.
- Deviation: PASS.

**TC-FMT-04 — Ordinary value renders as its string form**
- Level Unit · Priority P2 · Traces SRS-011 AC-011-4
- Data: `LO` element value `"ACME Hospital"`; `US` element value `42`.
- Steps: 1) `format_value` on each.
- Expected: 1) returns `"ACME Hospital"`; 2) returns `"42"` — AC-011-4.
- Deviation: PASS.

**TC-FMT-05 — Over-long value truncated to 200 chars plus ellipsis**
- Level Unit · Priority P2 · Traces SRS-011 AC-011-5
- Data: `LT` element whose value is `"x" * 500`.
- Steps: 1) `format_value(elem)`; 2) measure length and last character.
- Expected: 1) result length is 201; 2) first 200 chars are `x`, char 201 is `…` (U+2026) — AC-011-5.
- Deviation: PASS.

**TC-FMT-06 — Binary element whose length is undeterminable reports size 0; an SQ whose length raises propagates**
- Level Unit · Priority P2 · Traces SRS-011 AC-011-6
- Data: a) a Pixel Data / `OB` element stub whose `__len__` raises (`ds_bad_element("undecodable_un")` element); b) a non-Pixel-Data binary-VR element whose `.value` is falsy (`None`); c) an **SQ** element whose `.value.__len__` raises (`ds_bad_element("sq_len_raises")` element).
- Steps: 1) call `format_value(elem)` for a) and b); 2) call `format_value(elem)` for c) inside `pytest.raises`.
- Expected: 1) returns `[Binary: 0 bytes]` (or `[Pixel Data: 0 bytes]` for `(7FE0,0010)`); no exception — AC-011-6 (first sentence); 2) direct check of AC-011-6's **second sentence**: the SQ branch computes `count = len(element.value) if element.value else 0` with **no** `try/except` (`main.py:78`), so a sequence whose `__len__` raises propagates that exception straight out of `format_value` to the caller (which SRS-013 handles at the tree level — the contract TC-TREE-10 relies on); asserted here with `pytest.raises`.
- Deviation: PASS. Notes: closes the Round 1 GAP entry for AC-011-6 (2nd sentence) — previously covered only indirectly via TC-TREE-10. Round 3: case (c) changed from a "non-binary, non-SQ element whose `len()` raises" (a path `format_value` has no `len()` call on) to the SQ-length-raises path, which is the branch AC-011-6 sentence 2 actually names. The SQ-length branch is intentionally *un*-guarded, unlike the Pixel-Data and binary-VR branches — see TC-TREE-10.

**TC-FMT-07 — Value that cannot be stringified renders as `<unreadable>`**
- Level Unit · Priority P2 · Traces SRS-011 AC-011-7
- Data: element whose `.value` object raises inside `__str__`.
- Steps: 1) call `format_value(elem)`.
- Expected: 1) returns exactly `<unreadable>`; no exception — AC-011-7.
- Deviation: PASS.

### `tag_str()` — SRS-010

**TC-TSTR-01 — Tag formats as `(GGGG,EEEE)` uppercase hex**
- Level Unit · Priority P2 · Traces [SRS-010](requirements/SRS-010-present-dataset-as-tag-tree.md) AC-010-2
- Data: tags `(0x0010,0x0010)`, `(0x7FE0,0x0010)`, `(0x3F93,0x101F)`.
- Steps: 1) call `tag_str(tag)` for each.
- Expected: 1) returns `(0010,0010)`, `(7FE0,0010)`, `(3F93,101F)` — exactly 8 hex digits, uppercase A–F, parenthesised, comma-separated, no spaces — AC-010-2.
- Deviation: PASS.

### `value_to_edit_str()` — SRS-017

**TC-VES-01 — Multi-value joins on backslash**
- Level Unit · Priority P2 · Traces [SRS-017](requirements/SRS-017-edit-element-by-double-click.md) AC-017-3
- Data: value `MultiValue` `[1.5, 2.5, 3.0]`.
- Steps: 1) call `value_to_edit_str(value)`.
- Expected: 1) returns `1.5\2.5\3.0` — AC-017-3.
- Deviation: PASS.

**TC-VES-02 — `None` becomes the empty string**
- Level Unit · Priority P2 · Traces SRS-017 AC-017-3
- Data: `None`.
- Steps: 1) call `value_to_edit_str(None)`.
- Expected: 1) returns `""` — AC-017-3.
- Deviation: PASS.

### `_lenient_float()` — SRS-019

**TC-LF-01 — Comma decimal separator is accepted**
- Level Unit · Priority P1 · Traces [SRS-019](requirements/SRS-019-parse-edited-values-by-vr.md) AC-019-5
- Data: `"1,5"`.
- Steps: 1) call `_lenient_float("1,5")`.
- Expected: 1) returns `1.5` (float) — AC-019-5.
- Deviation: PASS.

**TC-LF-02 — Plain dotted float is unaffected**
- Level Unit · Priority P2 · Traces SRS-019 AC-019-5
- Data: `"1.5"`, `"-3"`, `"2e3"`.
- Steps: 1) call `_lenient_float` on each.
- Expected: 1) returns `1.5`, `-3.0`, `2000.0` — AC-019-5.
- Deviation: PASS.

**TC-LF-03 — Non-numeric text raises `ValueError`**
- Level Unit · Priority P2 · Traces SRS-019 AC-019-5 (supports AC-019-10)
- Data: `"abc"`, `"1,2,3"`.
- Steps: 1) call `_lenient_float` on each inside `pytest.raises(ValueError)`.
- Expected: 1) `ValueError` raised for both — AC-019-5.
- Deviation: PASS.

### `_is_na()` / `_has_na()` — SRS-020

**TC-ISNA-01 — Scalar marker recognised case- and whitespace-insensitively**
- Level Unit · Priority P1 · Traces [SRS-020](requirements/SRS-020-accept-na-marker-in-numeric-tags.md) AC-020-1
- Data: `"n/a"`, `"N/A"`, `" N/a "`, `"na"`, `"5"`, `""`.
- Steps: 1) call `_is_na(x)` for each.
- Expected: 1) `True` for `"n/a"`, `"N/A"`, `" N/a "`; `False` for `"na"`, `"5"`, `""` — AC-020-1.
- Deviation: PASS.

**TC-ISNA-02 — `_has_na` detects a marker anywhere in a multi-value**
- Level Unit · Priority P1 · Traces SRS-020 AC-020-1, AC-020-3
- Data: `[1, 2, "n/a"]`, `["N/A"]`, `[1, 2, 3]`, scalar `"n/a"`.
- Steps: 1) call `_has_na(x)` for each.
- Expected: 1) `True`, `True`, `False`, `True` — AC-020-1, AC-020-3.
- Deviation: PASS.

### `_parse_sector_value()` — SRS-020 / SRS-030 / SRS-031

**TC-PSV-01 — Numeric string parses to float**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-7, [SRS-031](requirements/SRS-031-detect-and-display-macula-6-sectors.md) AC-031-5
- Data: `"85"`, `"85.4"`, `85`.
- Steps: 1) call `_parse_sector_value(x)` for each.
- Expected: 1) returns `85.0`, `85.4`, `85.0` — AC-030-7.
- Deviation: PASS.

**TC-PSV-02 — `n/a` marker is preserved, not coerced**
- Level Unit · Priority P1 · Traces SRS-020 AC-020-6, SRS-030 AC-030-7
- Data: `"n/a"`, `" N/A "`.
- Steps: 1) call `_parse_sector_value(x)` for each.
- Expected: 1) returns the constant `NA_VALUE` (the fixed literal `"n/a"`) whenever `_is_na()` is true — `_parse_sector_value` returns that literal, it does **not** normalise the input; not a number, no exception — AC-020-6, AC-030-7.
- Deviation: PASS.

**TC-PSV-03 — The "no value" result is produced by the caller's guard, not by `_parse_sector_value`**
- Level Unit · Priority P2 · Traces SRS-030 AC-030-6, SRS-031 AC-031-4
- Data: `None`, `""`.
- Steps: 1) call `_parse_sector_value(None)` inside `pytest.raises(TypeError)`; 2) call `_parse_sector_value("")` inside `pytest.raises(ValueError)`; 3) at the caller level, verify the "no value" path: `_try_auto_rnfl` / `_try_auto_macula` compute `total = _parse_sector_value(total_raw) if total_raw is not None else None`, so an absent `Total` yields `None` **without** calling the function.
- Expected: 1) `_parse_sector_value(None)` raises `TypeError` (`_lenient_float` does `float(None)`); 2) `_parse_sector_value("")` raises `ValueError` (`float("")`); 3) the wheel's empty ("no value") colour is driven by the caller passing `None`, which happens only for an absent `Total` or a padded/short value list — never from `_parse_sector_value` returning a sentinel — AC-030-6, AC-031-4.
- Deviation: PASS. Notes: source read in Round 2 (`main.py:50-54`, `102-106`). Round 1 wrongly assumed a `None` sentinel; the per-sector keys are all guaranteed present by the `all(k in data)` check before parsing, so `_parse_sector_value` is never reached with `None`/`""` for a sector value in normal operation.

**TC-PSV-04 — Unconvertible sector value causes the item to be skipped and the search to continue**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-9, SRS-031 AC-031-9
- Data: item 0 of `(3F93,101F)` has a full 12-key (RNFL) / 6-key (macula) JSON object in which one
  sector value is `"eighty"` (a second parametrised variant uses `"1,2,3"`); item 1 is a
  well-formed item.
- Steps: **primary (observable):** 1) call `SectorPanel._try_auto_rnfl(ds)` / `._try_auto_macula(ds)`;
  2) observe the return. **secondary (white-box, now confirmed from source):** 3) call
  `_parse_sector_value("eighty")` and `_parse_sector_value("1,2,3")` directly.
- Expected: 1/2) item 0 is skipped, the result derives from item 1 (recorded originating index 1),
  and **no exception escapes** `_try_auto_rnfl` / `_try_auto_macula` — AC-030-9, AC-031-9; 3) each
  direct call raises `ValueError` (via `_lenient_float`: `float("eighty")`, `float("1.2.3")`),
  which the loop catches as `except (ValueError, TypeError): continue` at `main.py:1284-1288` /
  `1346-1350`. There is **no failure sentinel** — only `n/a` returns one (`NA_VALUE`).
- Deviation: PASS. Notes: Round 2 replaced the Round 1 datum `"1,2"` — `_lenient_float` swaps the
  comma and accepts it as `1.2`, so it does **not** signal failure. Contract confirmed from source;
  the raise-vs-sentinel question is closed.

### `_set_element_value()` — SRS-020 · regression against Q2

**TC-SEV-01 — Marker-free value uses the normal validated path**
- Level Unit · Priority P1 · Traces SRS-020 AC-020-5
- Data: `DataElement((0x0028,0x1050),"DS", None)` (Window Center); new value `[40, 400]`.
- Steps: 1) call `_set_element_value(elem, [40, 400])`.
- Expected: 1) `elem.value == [40, 400]`; assignment went through `DataElement.value` (validated), not the `_value` bypass — AC-020-5.
- Deviation: PASS.

**TC-SEV-02 — `n/a` in a numeric VR bypasses validation via `_value`**
- Level Unit · Priority P1 · Traces SRS-020 AC-020-2, AC-020-4 · finding Q2
- Data: `DataElement((0x0028,0x1050),"DS", "100")`; new value `"n/a"`.
- Steps: 1) call `_set_element_value(elem, "n/a")`; 2) read `elem._value`; 3) read `elem.value`.
- Expected: 1) no `ValueError`/validation error; 2) `elem._value == "n/a"`; 3) `elem.value == "n/a"` — AC-020-2, AC-020-4.
- Deviation: PASS. Notes: **regression sentinel for Q2** — this case deliberately asserts the
  private-attribute (`DataElement._value`) contract. If a pydicom upgrade breaks it the case fails
  in CI rather than on a workstation. Pair with the `pydicom>=2.4,<4` pin recommended in Q2.

**TC-SEV-03 — Mixed numeric + marker multi-value assigned with `str` element type**
- Level Unit · Priority P1 · Traces SRS-020 AC-020-3
- Data: `DS` element; new value `[1.0, "n/a", 3.0]`.
- Steps: 1) call `_set_element_value(elem, [1.0, "n/a", 3.0])`.
- Expected: 1) `elem.value` is a 3-element multi-value, every part a `str`, marker preserved as `"n/a"`; validation bypassed — AC-020-3.
- Deviation: PASS.

### `parse_edit_str()` — SRS-019 (all AC) + known-deviation regressions

**TC-PARSE-01 — Splits on backslash, strips each part**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-1
- Data: VR `LO`, text `" a \ b \c "`.
- Steps: 1) call `parse_edit_str(" a \ b \c ", "LO")`.
- Expected: 1) returns `["a", "b", "c"]` — AC-019-1.
- Deviation: PASS.

**TC-PARSE-02 — DS/FL/FD parts convert to float**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-2
- Data: VRs `DS`, `FL`, `FD`; text `"1.25\2.5"` (parametrised over the three VRs).
- Steps: 1) call `parse_edit_str(text, vr)`.
- Expected: 1) returns `[1.25, 2.5]`, every element `float` — AC-019-2.
- Deviation: PASS.

**TC-PARSE-03 — IS/SL/SS/UL/US/SV/UV parts convert to int**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-3
- Data: each VR in `{IS,SL,SS,UL,US,SV,UV}`; text `"3\4"` (parametrised).
- Steps: 1) call `parse_edit_str(text, vr)`.
- Expected: 1) returns `[3, 4]`, every element `int` — AC-019-3.
- Deviation: PASS.

**TC-PARSE-04 — Other VRs keep parts as `str`**
- Level Unit · Priority P2 · Traces SRS-019 AC-019-4
- Data: VRs `PN`, `LO`, `UI`, `DA`; text `"A\B"`.
- Steps: 1) call `parse_edit_str(text, vr)`.
- Expected: 1) returns `["A", "B"]`, every element `str` — AC-019-4.
- Deviation: PASS.

**TC-PARSE-05 — Float VR accepts comma decimal**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-5
- Data: VR `DS`, text `"1,5"`.
- Steps: 1) call `parse_edit_str("1,5", "DS")`.
- Expected: 1) returns scalar `1.5` — AC-019-5, AC-019-6.
- Deviation: PASS.

**TC-PARSE-06 — Single part yields a scalar, not a list**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-6
- Data: VR `IS`, text `"7"`; VR `LO`, text `"solo"`.
- Steps: 1) call `parse_edit_str` on each.
- Expected: 1) returns `7` and `"solo"` respectively — not `[7]`, not `["solo"]` — AC-019-6.
- Deviation: PASS.

**TC-PARSE-07 — Two-plus parts yield a multi-value typed by the first part**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-7
- Data: VR `DS`, text `"1\2\3"`.
- Steps: 1) call `parse_edit_str("1\2\3", "DS")`.
- Expected: 1) returns `[1.0, 2.0, 3.0]`, element type `float` (type of first converted part) — AC-019-7.
- Deviation: PASS.

**TC-PARSE-08 — Multi-value containing the marker is typed `str`**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-7, SRS-020 AC-020-3
- Data: VR `DS`, text `"1\n/a\3"`.
- Steps: 1) call `parse_edit_str("1\n/a\3", "DS")`.
- Expected: 1) returns a 3-element multi-value, every element `str`, marker preserved — AC-019-7.
- Deviation: PASS.

**TC-PARSE-09 — Numeric VR discards empty parts; empty / separators-only → empty string**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-8
- Data: VR `DS`; four texts — (i) the empty string `""`; (ii) a single literal backslash `\`;
  (iii) two consecutive literal backslashes `\\`; (iv) the three characters `1`, `\`, `2`
  (one literal backslash between two digits).
- Steps: 1) call `parse_edit_str(text, "DS")` for each.
- Expected: 1) `""` for (i), (ii) and (iii) — every part is empty and dropped; `[1.0, 2.0]` for
  (iv) — AC-019-8. (In test code the literals are written raw-string / escaped, e.g. `r"\\"` for
  case (iii) and `"1\\2"` for case (iv).)
- Deviation: PASS.

**TC-PARSE-10 — Non-numeric VR retains empty parts**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-9
- Data: VR `LO`; text = a single literal backslash `\` (one separator, two empty parts around it;
  in test code `"\\"` or `r"\"` + guard).
- Steps: 1) call `parse_edit_str` on that one-backslash string with VR `LO`.
- Expected: 1) returns `["", ""]` — a two-element multi-value of empty strings, not `""` — AC-019-9.
- Deviation: PASS.

**TC-PARSE-11 — Unconvertible text for the VR raises, naming the VR**
- Level Unit · Priority P1 · Traces SRS-019 AC-019-10
- Data: VR `IS`, text `"abc"`; VR `FD`, text `"x"`.
- Steps: 1) call `parse_edit_str` inside `pytest.raises(ValueError)`; 2) inspect message.
- Expected: 1) `ValueError`; 2) message includes the VR string and the underlying conversion error (this is what `TagEditDialog._on_accept` surfaces as the "Invalid Value" dialog per AC-019-10) — AC-019-10.
- Deviation: PASS.

**TC-PARSE-12 — `n/a` into an integer VR currently fails (Q6 / SRS-019 deviation)**
- Level Unit · Priority P1 · Traces SRS-019 Known deviation · finding Q6
- Data: VR `IS`, text `"n/a"`.
- Steps: 1) call `parse_edit_str("n/a", "IS")`.
- Expected (baseline): 1) raises `ValueError` (no `_is_na` check in the integer branch).
- Deviation: **EXPECTED-FAIL (Q6)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing the SRS-019 Known deviation. The conforming integer-branch conversion (AC-019-3) is
  covered positively by TC-PARSE-03; the DS/FL/FD marker tolerance by TC-PARSE-13. *Target after
  fix:* returns scalar `"n/a"`, matching `_set_element_value`'s acceptance of the marker for all
  `NUMERIC_VRS`. `xfail(strict=True)`.

**TC-PARSE-13 — `n/a` into DS/FL/FD is accepted as the marker string**
- Level Unit · Priority P1 · Traces SRS-020 AC-020-2
- Data: VRs `DS`, `FL`, `FD`; text `"n/a"` (parametrised).
- Steps: 1) call `parse_edit_str("n/a", vr)`.
- Expected: 1) returns scalar `"n/a"` for each — AC-020-2.
- Deviation: PASS. Notes: documents that the tolerance lives only in the DS/FL/FD branch — the
  integer-branch gap is TC-PARSE-12.

### `_natural_key()` — SRS-008

> **Round 2 ruling:** `_natural_key` (currently `DicomTagTree._natural_key`, a `@staticmethod`,
> `main.py:1595-1598`) and `_is_browsable` (currently `DicomViewerApp._is_browsable`, an instance
> method that reads the **class** attribute `DICOM_EXTS` via `self` — `main.py:1592`, `1600-1604`,
> not an instance attribute) are to be **extracted to module-level free functions** in Phase 0.
> The cases below target the free functions directly.


**TC-NKEY-01 — Number-aware ordering: `file2` before `file10`**
- Level Unit · Priority P2 · Traces [SRS-008](requirements/SRS-008-browse-sibling-files-in-folder.md) AC-008-6
- Data: `["file10", "file2", "file1", "file20"]`.
- Steps: 1) `sorted(names, key=_natural_key)`.
- Expected: 1) `["file1", "file2", "file10", "file20"]` — AC-008-6.
- Deviation: PASS.

**TC-NKEY-02 — Mixed alpha/numeric segments and case are ordered stably**
- Level Unit · Priority P2 · Traces SRS-008 AC-008-6
- Data: `["IMG_9", "img_10", "IMG_1", "scan", "scan2"]`.
- Steps: 1) sort with `_natural_key`.
- Expected: 1) deterministic order with numeric runs compared as integers (`IMG_1`, `IMG_9`, `img_10` grouped by their numeric tail regardless of case), `scan` before `scan2` — AC-008-6.
- Deviation: PASS. Notes: source read in Round 2 — `_natural_key` splits on `(\d+)` and maps each
  token to `int(t) if t.isdigit() else t.lower()` (`main.py:1595-1598`), so alphabetic segments are
  compared **case-folded** (`img_10` and `IMG_1` sort by the lower-cased alpha run then the integer
  tail). Assert exactly that.

### `_is_browsable()` — SRS-008

**TC-BROW-01 — `.dcm` / `.dicom` in any case are browsable**
- Level Unit · Priority P2 · Traces SRS-008 AC-008-1
- Data: `a.dcm`, `a.DCM`, `a.Dicom`, `a.DICOM`.
- Steps: 1) call the extracted free function `_is_browsable(name)` (Round 2 ruling — see the SRS-008 note above) for each.
- Expected: 1) `True` for all four — AC-008-1.
- Deviation: PASS.

**TC-BROW-02 — Extensionless files are browsable**
- Level Unit · Priority P2 · Traces SRS-008 AC-008-2
- Data: `IM000001`, `scan`.
- Steps: 1) call `_is_browsable(name)` for each.
- Expected: 1) `True` for both — AC-008-2.
- Deviation: PASS.

**TC-BROW-03 — Dotfiles are excluded**
- Level Unit · Priority P2 · Traces SRS-008 AC-008-3
- Data: `.DS_Store`, `.hidden`, `.a.dcm`.
- Steps: 1) call `_is_browsable(name)` for each.
- Expected: 1) `False` for all three — AC-008-3.
- Deviation: PASS.

**TC-BROW-04 — Unrelated extensions are excluded**
- Level Unit · Priority P2 · Traces SRS-008 AC-008-1 (by exclusion)
- Data: `notes.txt`, `preview.png`, `archive.zip`.
- Steps: 1) call `_is_browsable(name)` for each.
- Expected: 1) `False` for all three — AC-008-1.
- Deviation: PASS. Notes: Round 2 ruling — `_is_browsable` is extracted to a free function, so
  this runs without constructing `DicomViewerApp`.

---

## 3.2 Pure logic — sector detection (Unit)

`_try_auto_rnfl` / `_try_auto_macula` are `@staticmethod`s taking a `pydicom.Dataset` and
returning plain data. Adversarial set, not just happy path.

### `SectorPanel._try_auto_rnfl()` — SRS-030

**TC-RNFL-01 — Happy path: well-formed TSNIT/RNFL item, 12 keys, JSON as `str`**
- Level Unit · Priority P1 · Traces [SRS-030](requirements/SRS-030-detect-and-display-rnfl-12-sectors.md) AC-030-1, AC-030-2, AC-030-3, AC-030-4
- Fixtures: `ds_topcon("rnfl")` — `(3F93,101F)` with one item whose `(3F93,1020)="TSNIT"`,
  `(3F93,1021)="RNFL"`, `(3F93,1023)` a `str` JSON object holding all 12 keys
  `12_S,12_SN,12_NS,12_N,12_NI,12_IN,12_I,12_IT,12_TI,12_T,12_TS,12_ST` with values `70..81`.
- Steps: 1) call `SectorPanel._try_auto_rnfl(ds)`.
- Expected: 1) returns a result marked "found"; 12 values in clockwise key order `[70,71,…,81]`;
  labels are the keys with the `12_` prefix stripped (`S,SN,NS,N,NI,IN,I,IT,TI,T,TS,ST`); the
  originating item index and JSON keys are recorded for later write-back — AC-030-1..4.
- Deviation: PASS.

**TC-RNFL-02 — JSON payload stored as `bytes`**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-2
- Fixtures: `ds_topcon("rnfl_bytes")` — identical to TC-RNFL-01 but `(3F93,1023)` is `bytes` (UTF-8).
- Steps: 1) call `_try_auto_rnfl(ds)`.
- Expected: 1) same result as TC-RNFL-01; the `bytes` payload is `.decode()`d before `json.loads` — AC-030-2.
- Deviation: PASS.

**TC-RNFL-03 — `n/a` marker in sector values and/or `Total`**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-7, AC-030-8, SRS-020 AC-020-7
- Fixtures: `ds_topcon("na_values")` — `12_S` and `12_I` are `"n/a"`, `Total` is `"n/a"`.
- Steps: 1) call `_try_auto_rnfl(ds)`.
- Expected: 1) result "found"; positions 0 and 6 carry the marker (rendered `n/a`, not a number);
  `Total` recorded as the marker for caption `  ·  Total: n/a` — AC-030-7, AC-030-8.
- Deviation: PASS.

**TC-RNFL-04 — Item missing one of the 12 keys is skipped; search continues**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-9
- Fixtures: `ds_topcon("missing_key")` — item 0 lacks `12_ST`; item 1 is a complete RNFL item.
- Steps: 1) call `_try_auto_rnfl(ds)`.
- Expected: 1) item 0 skipped; result derives from item 1; recorded originating index is 1 — AC-030-9.
- Deviation: PASS.

**TC-RNFL-05 — Malformed JSON payload is skipped; search continues**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-9
- Fixtures: `ds_topcon("bad_json")` — item 0 payload is `"{not json"`; item 1 well-formed.
- Steps: 1) call `_try_auto_rnfl(ds)`.
- Expected: 1) `json.JSONDecodeError` on item 0 is caught, item skipped; result from item 1; no exception out of the method — AC-030-9.
- Deviation: PASS.

**TC-RNFL-06 — No `(3F93,101F)` sequence at all**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-10
- Fixtures: `ds_topcon("no_seq")` — dataset without the private sequence.
- Steps: 1) call `_try_auto_rnfl(ds)`.
- Expected: 1) returns the "not found" result; no exception — AC-030-10.
- Deviation: PASS.

**TC-RNFL-07 — Empty `(3F93,101F)` sequence**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-10
- Fixtures: `ds_topcon("empty_seq")` — `(3F93,101F)` present with zero items.
- Steps: 1) call `_try_auto_rnfl(ds)`.
- Expected: 1) "not found"; no exception — AC-030-10.
- Deviation: PASS.

**TC-RNFL-08 — `Total` present vs absent**
- Level Unit · Priority P2 · Traces SRS-030 AC-030-8
- Fixtures: `ds_topcon("rnfl")` with `Total=95`; variant without a `Total` key.
- Steps: 1) call `_try_auto_rnfl(ds)` for each.
- Expected: 1) with `Total` → total value `95` recorded for caption `  ·  Total: 95 µm` (U+00B5);
  without → no total, caption carries no `Total` fragment — AC-030-8.
- Deviation: PASS.

**TC-RNFL-09 — Non-numeric, non-marker value causes item skip**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-9
- Fixtures: `ds_topcon` variant where `12_N` is `"bad"` in item 0; item 1 well-formed.
- Steps: 1) call `_try_auto_rnfl(ds)`.
- Expected: 1) item 0 skipped on the conversion failure; result from item 1 — AC-030-9.
- Deviation: PASS.

**TC-RNFL-10 — Clockwise key order and label stripping**
- Level Unit · Priority P2 · Traces SRS-030 AC-030-4
- Fixtures: `ds_topcon("rnfl")` with distinguishable values (`12_S=1, 12_SN=2, … 12_ST=12`).
- Steps: 1) call `_try_auto_rnfl(ds)`; 2) read the ordered value list and labels.
- Expected: 1) values `[1,2,3,4,5,6,7,8,9,10,11,12]` in the exact key order of AC-030-3; 2) labels `["S","SN","NS","N","NI","IN","I","IT","TI","T","TS","ST"]` — AC-030-4.
- Deviation: PASS.

**TC-RNFL-11 — Selection discriminator: an item with all 12 keys but a non-`TSNIT`/`RNFL` marker is rejected**
- Level Unit · Priority P1 · Traces SRS-030 AC-030-1
- Fixtures: `ds_topcon` variant with two items in `(3F93,101F)`: item 0 carries a complete, valid
  12-key `12_*` JSON object in `(3F93,1023)` but `(3F93,1020)="OTHER"` / `(3F93,1021)="X"`;
  item 1 is a genuine `TSNIT` / `RNFL` item with a different, distinguishable 12-key payload.
  A second parametrised variant has **only** item 0 (the non-TSNIT one).
- Steps: 1) call `SectorPanel._try_auto_rnfl(ds)` for both variants.
- Expected: 1) variant A → result "found" from **item 1** (recorded originating index 1); item 0 is
  not selected despite carrying all 12 keys — AC-030-1. Variant B → "not found" (`6×None`); the
  lone non-TSNIT item is rejected, not used as a fallback — AC-030-1.
- Deviation: PASS. Notes: **source confirmed** (`main.py:1327-1331`):
  `t1020 = str(item[0x3F93,0x1020].value).strip()`, `t1021 = str(item[0x3F93,0x1021].value).strip()`,
  then `if t1020 != "TSNIT" or t1021 != "RNFL": continue`. The discriminator exists — no new
  finding, no Known deviation for AC-030-1. Contrast with macula (TC-MAC-10), which has no such
  private-tag discriminator and matches purely on the 6 label keys + probe order.

### `SectorPanel._try_auto_macula()` — SRS-031

**TC-MAC-01 — Happy path: 6 keys, "probe item 2 first" ordering**
- Level Unit · Priority P1 · Traces SRS-031 AC-031-1
- Fixtures: `ds_topcon("macula")` — `(3F93,101F)` with ≥3 items; item index 2 carries the JSON
  object with all six keys `S,NS,NI,I,TI,TS`; items 0 and 1 do not.
- Steps: 1) call `SectorPanel._try_auto_macula(ds)`.
- Expected: 1) result "found" from item index 2 (probed before 0 and 1); six values in key order
  `S,NS,NI,I,TI,TS`; originating item index recorded as 2 — AC-031-1.
- Deviation: PASS.

**TC-MAC-02 — JSON payload stored as `bytes`**
- Level Unit · Priority P1 · Traces SRS-031 AC-031-2
- Fixtures: `ds_topcon("macula_bytes")`.
- Steps: 1) call `_try_auto_macula(ds)`.
- Expected: 1) same result as TC-MAC-01; `bytes` decoded before parse — AC-031-2.
- Deviation: PASS.

**TC-MAC-03 — `n/a` marker in sector values**
- Level Unit · Priority P1 · Traces SRS-031 AC-031-5
- Fixtures: `ds_topcon("macula")` with `NI` and `TS` set to `"n/a"`.
- Steps: 1) call `_try_auto_macula(ds)`.
- Expected: 1) result "found"; the two marked sectors carry the marker (rendered `n/a`), others numeric — AC-031-5.
- Deviation: PASS.

**TC-MAC-04 — Item missing one of the 6 keys is skipped; search continues**
- Level Unit · Priority P1 · Traces SRS-031 AC-031-9
- Fixtures: `ds_topcon("missing_key")` macula variant — item 2 lacks `TI`, item 3 complete.
- Steps: 1) call `_try_auto_macula(ds)`.
- Expected: 1) item 2 skipped; result from item 3; recorded index 3 — AC-031-9.
- Deviation: PASS.

**TC-MAC-05 — Malformed JSON is skipped; search continues**
- Level Unit · Priority P1 · Traces SRS-031 AC-031-9
- Fixtures: `ds_topcon("bad_json")` macula variant.
- Steps: 1) call `_try_auto_macula(ds)`.
- Expected: 1) decode error caught, item skipped; next valid item used or "not found"; no exception out — AC-031-9.
- Deviation: PASS.

**TC-MAC-06 — Absent and empty `(3F93,101F)` sequence**
- Level Unit · Priority P1 · Traces SRS-031 AC-031-10
- Fixtures: `ds_topcon("no_seq")` and `ds_topcon("empty_seq")`.
- Steps: 1) call `_try_auto_macula(ds)` for each.
- Expected: 1) "not found" for both; no exception — AC-031-10.
- Deviation: PASS.

**TC-MAC-07 — `Total` present vs absent vs `n/a`**
- Level Unit · Priority P2 · Traces SRS-031 AC-031-7, AC-031-8
- Fixtures: `ds_topcon("macula")` with `Total=280`; variant without `Total`; variant `Total="n/a"`.
- Steps: 1) call `_try_auto_macula(ds)` for each.
- Expected: 1) `280` recorded (fovea shows `280`, caption `  ·  Total: 280 µm`); absent → no total;
  `"n/a"` → marker (fovea `n/a`, caption `  ·  Total: n/a`) — AC-031-7, AC-031-8.
- Deviation: PASS.

**TC-MAC-08 — Layer name from `(3F93,1021)`, default `Macula6` when absent**
- Level Unit · Priority P2 · Traces SRS-031 AC-031-8
- Fixtures: `ds_topcon("macula")` with `(3F93,1021)="GCL+"`; variant without `(3F93,1021)`.
- Steps: 1) call `_try_auto_macula(ds)` for each; 2) read the caption layer name.
- Expected: 1) `"GCL+"`; 2) `"Macula6"` — AC-031-8.
- Deviation: PASS.

**TC-MAC-09 — Probe order proven: item 2 wins over an equally valid item 0**
- Level Unit · Priority P2 · Traces SRS-031 AC-031-1
- Fixtures: `ds_topcon("macula")` where **both** item 0 and item 2 carry a full 6-key object, with
  distinguishable values.
- Steps: 1) call `_try_auto_macula(ds)`.
- Expected: 1) result comes from item 2 (recorded index 2), confirming `[2] + rest` probe order — AC-031-1.
- Deviation: PASS. Notes: source confirmed — `idxs = [2] + [i for i in range(len(seq)) if i != 2]` (`main.py:1267`).

**TC-MAC-10 — Selection is key-based only: an index-2 item with a non-macula JSON object is not matched**
- Level Unit · Priority P1 · Traces SRS-031 AC-031-1 (negative — analogue of TC-RNFL-11)
- Fixtures: `ds_topcon` macula variant with ≥4 items: item index 2 (the probe-first slot) carries a
  well-formed JSON object that is **not** a Macula6 payload — e.g. the twelve `12_*` RNFL keys, or
  six keys under different names (`sup`,`nas_sup`,…); item index 3 carries the correct six macula
  label keys `S,NS,NI,I,TI,TS`. A second parametrised variant has the non-macula object at index 2
  and **no** correct item anywhere.
  **Fixture constraint (Round 3, Round 2 finding 5):** the index-2 "non-macula" object must **omit
  at least one** of the six stripped macula labels `S, NS, NI, I, TI, TS`. RNFL's *stripped* label
  set (`S, SN, NS, N, NI, IN, I, IT, TI, T, TS, ST`) is a **superset** of the macula six, so an
  object populated with RNFL stripped labels would satisfy `all(k in data for k in labels)`
  (`main.py:1280`) and be wrongly matched — silently inverting this test. The `12_*`-prefixed RNFL
  keys and the `sup`/`nas_sup`/… names given above are both safe; a raw stripped-RNFL-label object
  is not.
- Steps: 1) call `SectorPanel._try_auto_macula(ds)` for both variants.
- Expected: 1) variant A → result "found" from **item 3** (recorded index 3); the index-2 item is
  skipped by `if not all(k in data for k in labels): continue` (`main.py:1280`) even though it is
  probed first — AC-031-1. Variant B → "not found" (`5×None`) — AC-031-1.
- Deviation: PASS. Notes: unlike RNFL there is no `(3F93,1020)`/`(3F93,1021)` discriminator for
  macula; the only gate is the presence of all six `Macula6Widget.LABELS` keys. This case locks
  that in so a future "probe order wins regardless of content" regression is caught.

---

## 3.3 Rendering math (Unit; `QApplication` for `QPixmap`/`QImage`, no widget shown)

### `array_to_qpixmap()` — SRS-026, SRS-023

**TC-A2P-01 — Grayscale windowing endpoints and clamping**
- Level Unit · Priority P1 · Traces [SRS-026](requirements/SRS-026-window-centre-and-width-controls.md) AC-026-3
- Fixtures: headless `QApplication`. Data: 1-D/2-D `int16` array with values
  `[wc-ww/2, wc, wc+ww/2, wc-ww, wc+ww]` for `wc=1000, ww=400` → `[800,1000,1200,600,1400]`.
- Steps: 1) call `array_to_qpixmap(arr, wc=1000, ww=400)`; 2) read back the 8-bit pixel values.
- Expected: 1) value `800 → 0`, `1200 → 255`, `1000 → 127` or `128` (midpoint, ±1), `600 → 0`
  (clamped), `1400 → 255` (clamped) — AC-026-3.
- Deviation: PASS.

**TC-A2P-02 — Zero width cannot divide by zero**
- Level Unit · Priority P1 · Traces SRS-026 AC-026-4 · finding M5
- Data: constant array `[500,500,500]`, `wc=500`, `ww=0`.
- Steps: 1) call `array_to_qpixmap(arr, wc=500, ww=0)`.
- Expected: 1) no `ZeroDivisionError`/`FloatingPointError`; divisor floored at 1; returns a valid pixmap — AC-026-4.
- Deviation: PASS. Notes: regression anchor for M5's observation that a **dataset**-supplied width
  of 0 is not floored before this call — the function-level guard here is the only thing standing
  between that data and a divide-by-zero. See TC-IMG-34.

**TC-A2P-03 — Three-channel array takes the RGB branch and keeps channel order**
- Level Unit · Priority P1 · Traces [SRS-023](requirements/SRS-023-render-pixel-data.md) AC-023-3, [SRS-024](requirements/SRS-024-apply-photometric-interpretation.md) AC-024-5
- Data: `uint8` array shape `(4, 6, 3)` with three **known** pixels — `arr[0,0] = (255, 0, 0)`
  (pure red), `arr[0,1] = (0, 255, 0)` (pure green), `arr[0,2] = (0, 0, 255)` (pure blue); rest zero.
- Steps: 1) call `array_to_qpixmap(arr, wc=0, ww=1, is_color=True)` (real signature —
  `main.py:251`: `array_to_qpixmap(arr, wc, ww, is_color)`; `wc`/`ww` are ignored on the colour
  branch); 2) inspect the backing `QImage` format and size; 3) `pixmap.toImage()` and read back
  `QColor` at `(0,0)`, `(1,0)`, `(2,0)` (note `QImage` is x,y-indexed).
- Expected: 1/2) `QImage` format is `Format_RGB888`, pixmap size `6 × 4` (W×H) — AC-023-3; 3)
  read-back is `(255,0,0)`, `(0,255,0)`, `(0,0,255)` **in that order** — the array's last-axis
  order reaches the display unchanged. A BGR swap or a byte-stride bug makes step 3 fail — AC-024-5.
- Deviation: PASS. Notes: the RGB branch writes `arr8.tobytes()` straight into
  `QImage(..., w*3, Format_RGB888)`, so this is a genuine end-to-end channel-order check, not a
  format-name check.

**TC-A2P-04 — Single-channel array on the colour branch falls through to grayscale**
- Level Unit · Priority P1 · medical-correctness · Traces SRS-024 Known deviation 2 (neighbour PASS for AC-023-3 / AC-024-3: TC-IMG-03, TC-IMG-54) · finding M2
- Data: `uint8` array shape `(4, 6)` passed with `is_color=True` (as unresolved `PALETTE COLOR`
  indices would be).
- Steps: 1) call `array_to_qpixmap(arr, wc=0, ww=1, is_color=True)` (real signature, 4th arg
  positional bool — not `color=`); 2) inspect format.
- Expected (baseline): 1) `arr8.ndim == 3 and arr8.shape[2] == 3` is `False`, so the code paints
  `Format_Grayscale8` over palette indices (`main.py:255-258`).
- Deviation: **EXPECTED-FAIL (M2)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-024 Known deviation 2. *Target after fix:* `PALETTE COLOR` is resolved by
  `apply_color_lut` before it reaches here, so this exact array never arrives on the colour branch;
  when it does, the function should raise or reject rather than silently paint indices as brightness.
  `xfail(strict=True)`.

**TC-A2P-05 — Output dimensions match input for both branches**
- Level Unit · Priority P2 · Traces SRS-023 AC-023-1, SRS-028 AC-028-1
- Data: grayscale `(30, 40)`; RGB `(30, 40, 3)`.
- Steps: 1) call `array_to_qpixmap` on each.
- Expected: 1) both pixmaps are `40 × 30` (W×H) — AC-023-1.
- Deviation: PASS.

**TC-A2P-06 — Float32, not float64, intermediates (perf guard)**
- Level Unit · Priority P2 · Traces SRS-026 limitation · finding P3
- Data: large-ish `int16` array `(512, 512)`.
- Steps: 1) monkeypatch / spy `numpy.ndarray.astype` calls; 2) call `array_to_qpixmap`.
- Expected (baseline): 1) cast is to `float` (float64).
- Deviation: **EXPECTED-FAIL (P3)**. Asserts no AC as satisfied — **no AC exists** for this; pure
  perf-guard baseline. *Target after fix:* cast is `np.float32`. `xfail(strict=True)`.
- Notes: **explicitly deferrable to Phase 7 — not release-gating.** Non-functional; must not be
  scheduled or reported as a blocking expected-fail.

---

## 3.4 `TagEditDialog` (Widget)

Headless `QApplication`. Dialog instantiated directly with a synthetic `DataElement`; `.exec()`
is never called — `_setup_ui` / `_on_accept` / `get_result_value` are driven directly.

**TC-TED-01 — Non-binary, non-SQ VR: fields shown, value pre-filled, edit accepted**
- Level Widget · Priority P1 · Traces SRS-017 AC-017-1, AC-017-2, AC-017-3, AC-017-4
- Data: `DataElement((0x0010,0x0010),"PN","DOE^JANE")`.
- Steps: 1) construct `TagEditDialog(elem)`; 2) read the tag / VR / description fields; 3) read the edit field; 4) set edit text `DOE^JOHN`; 5) call `_on_accept()`; 6) call `get_result_value()`.
- Expected: 1) title `Edit (0010,0010) — Patient's Name` (em dash U+2014) — AC-017-1; 2) tag `(0010,0010)`, VR `PN`, description keyword, all read-only — AC-017-2; 3) edit field pre-filled `DOE^JANE` — AC-017-3; 6) returns `DOE^JOHN` (parsed per SRS-019) — AC-017-4.
- Deviation: PASS.

**TC-TED-02 — Multi-valued element pre-fills backslash-joined**
- Level Widget · Priority P2 · Traces SRS-017 AC-017-3
- Data: `DataElement((0x0028,0x0030),"DS",[0.25, 0.25])` (Pixel Spacing).
- Steps: 1) construct dialog; 2) read edit field.
- Expected: 2) edit field shows `0.25\0.25` — AC-017-3.
- Deviation: PASS.

**TC-TED-03 — Binary VR / Pixel Data: byte-count message, no field, OK disabled**
- Level Widget · Priority P1 · Traces [SRS-018](requirements/SRS-018-prevent-editing-binary-elements.md) AC-018-3, AC-018-4
- Data: `DataElement((0x7FE0,0x0010),"OW", b"\x00"*524288)`.
- Steps: 1) construct dialog; 2) read the message label; 3) query for an edit field; 4) read the OK button `isEnabled()`.
- Expected: 2) label reads `Binary data (524,288 bytes) — not editable`, grey, em dash, thousands separator — AC-018-3; 3) no edit field present — AC-018-3; 4) OK disabled — AC-018-4.
- Deviation: PASS.

**TC-TED-04 — SQ VR: DICOM-JSON text area pre-filled**
- Level Widget · Priority P1 · Traces [SRS-021](requirements/SRS-021-edit-sequences-as-dicom-json.md) AC-021-1, AC-021-2
- Data: SQ element with 2 items, each a small dataset (`PatientName`, `PatientID`).
- Steps: 1) construct dialog; 2) measure the text area minimum height; 3) read its text; 4) `json.loads` the text.
- Expected: 2) text area >= 320 px tall — AC-021-1; 3) text is a JSON array of 2 objects, DICOM-JSON form, 2-space indent — AC-021-2; 4) parses to a list of length 2.
- Deviation: PASS. Notes: AC-021-1's "code font" is requested as `Menlo`; on Windows it falls
  back silently (Q3 / SRS-021 deviation). Assert the *requested* family via `QFont.family()`, gate
  that assertion on `sys.platform == "darwin"`; the behavioural assertions above are
  platform-independent and PASS.

**TC-TED-05 — Unserialisable sequence pre-fills an error comment, still opens**
- Level Widget · Priority P1 · Traces SRS-021 AC-021-3
- Data: SQ element whose `to_json()` raises (item holds a value pydicom cannot encode to JSON).
- Steps: 1) construct dialog; 2) read the text area.
- Expected: 1) dialog constructs without raising; 2) text area holds a comment line naming the serialisation error (not valid JSON, but present) — AC-021-3.
- Deviation: PASS.

**TC-TED-06 — SQ accept: valid JSON array rebuilds the sequence (incl. empty array)**
- Level Widget · Priority P1 · Traces SRS-021 AC-021-4
- Data: parametrised — (a) SQ element with 1 item, edited text = JSON array of 3 DICOM-JSON
  objects; (b) same element, edited text = `[]` (empty array).
- Steps: 1) construct dialog; 2) set text to the array; 3) call `_on_accept()`; 4) call `get_result_value()`.
- Expected: (a) returns a `pydicom.Sequence` of length 3, one `Dataset` per array entry; (b)
  returns an **empty** `pydicom.Sequence` (length 0), not `None`, and `_on_accept` treats it as a
  valid accept (dialog closes) — AC-021-4.
- Deviation: PASS. Notes: Round 2 added the empty-array boundary (`[]`).

**TC-TED-07 — SQ accept: non-array top-level JSON warns and stays open**
- Level Widget · Priority P1 · Traces SRS-021 AC-021-5
- Data: SQ element; edited text = a JSON object (not an array).
- Steps: 1) monkeypatch `QMessageBox.warning` to record calls; 2) set text; 3) call `_on_accept()`.
- Expected: 3) `QMessageBox.warning` called with title `Invalid JSON`; not accepted; `get_result_value()` is `None`; original element untouched — AC-021-5.
- Deviation: PASS.

**TC-TED-08 — SQ accept: non-JSON / bad DICOM-JSON entries warn and stay open**
- Level Widget · Priority P1 · Traces SRS-021 AC-021-6
- Data: two cases — `not json at all`; a JSON array whose entry is `{"nonsense":1}`.
- Steps: 1) monkeypatch `QMessageBox.warning`; 2) set text; 3) call `_on_accept()` for each case.
- Expected: 3) `Invalid JSON` warning for both; element unchanged; `get_result_value()` is `None` — AC-021-6.
- Deviation: PASS.

**TC-TED-09 — Non-SQ accept: unparseable text warns, names the VR, stays open**
- Level Widget · Priority P1 · Traces SRS-019 AC-019-10
- Data: `DataElement((0x0028,0x0010),"US", 512)` (Rows); edited text `abc`.
- Steps: 1) monkeypatch `QMessageBox.warning`; 2) set text `abc`; 3) call `_on_accept()`.
- Expected: 3) warning shown, title `Invalid Value`, message names VR `US` and the conversion error; dialog not accepted; `get_result_value()` is `None`; no assignment made — AC-019-10.
- Deviation: PASS.

**TC-TED-10 — Cancel at every VR branch: result is `None`, no exception**
- Level Widget · Priority P1 · Traces SRS-017 AC-017-5
- Data: parametrised over a string VR, a binary VR, an SQ VR element.
- Steps: 1) construct dialog; 2) call the reject path (do not call `_on_accept`); 3) call `get_result_value()`.
- Expected: 3) returns `None` for every branch; no exception at construction or teardown — AC-017-5.
- Deviation: PASS.

**TC-TED-11 — Title uses an em dash and the element description**
- Level Widget · Priority P2 · Traces SRS-017 AC-017-1
- Data: `DataElement((0x0008,0x103E),"LO","AX T2")` (Series Description).
- Steps: 1) construct dialog; 2) read `windowTitle()`.
- Expected: 2) exactly `Edit (0008,103E) — Series Description`, separator is U+2014, not `-` or `--` — AC-017-1.
- Deviation: PASS.

---

## 3.5 `DicomTagTree` (Widget)

**TC-TREE-01 — `populate()`: one row per element, four columns correct, dataset order kept**
- Level Widget · Priority P1 · Traces SRS-010 AC-010-1, AC-010-3, AC-010-4, AC-010-5, AC-010-6
- Fixtures: `ds_flat_multivr()` (elements added in a deliberately non-sorted tag order).
- Steps: 1) `tree.populate(ds)`; 2) walk top-level rows; 3) for two specific rows, compare the four
  column strings to **literals** hard-coded in the test (not to a re-computed `format_value`): (a)
  the Pixel Data / `OB` row → column 4 exactly `[Binary: 1,234 bytes]` (or `[Pixel Data: …]`), VR
  column exactly `OB`; (b) an ordinary `LO` row with value `"ACME Hospital"` → column 4 exactly
  `ACME Hospital`, column 1 exactly `(0008,0080)`, column 2 exactly `LO`.
- Expected: 1) exactly one top-level row per element of `ds` — AC-010-6; 2) column 1 = `tag_str`
  form, column 2 = VR, column 3 = keyword (or name when no keyword), column 4 = the displayed value
  — AC-010-2..5; 3) the two spot-checked rows match the hard-coded literals character-for-character
  (de-circularised: the test does not call `format_value` to build its own expectation); 4) row
  order equals dataset iteration order, not sorted-tag order — AC-010-6.
- Deviation: PASS.

**TC-TREE-02 — Header labels and column sizing**
- Level Widget · Priority P2 · Traces SRS-010 AC-010-1, AC-010-7
- Fixtures: `ds_flat_multivr()`.
- Steps: 1) construct tree; 2) read the 4 header labels; 3) read header resize modes and the Description column initial width.
- Expected: 2) `["Tag","VR","Description","Value"]` in that order — AC-010-1; 3) Tag and VR `ResizeToContents`, Description `Interactive` with initial width 240 px, Value `Stretch` — AC-010-7.
- Deviation: PASS.

**TC-TREE-03 — Alternating row colours and single-selection**
- Level Widget · Priority P2 · Traces SRS-010 AC-010-8
- Steps: 1) construct tree; 2) read `alternatingRowColors()`; 3) read `selectionMode()`.
- Expected: 2) `True`; 3) `SingleSelection` — AC-010-8.
- Deviation: PASS.

**TC-TREE-04 — Rows drawn in a fixed-width font**
- Level Widget · Priority P2 · Traces SRS-010 AC-010-11 + Known deviation · finding Q3
- Steps: 1) construct tree; 2) read the tree/base item font family.
- Expected (macOS): 2) family resolves to `Menlo` (fixed-width) — AC-010-11.
- Deviation: **EXPECTED-FAIL (Q3)** on non-macOS. *Target after fix:* a real fixed-pitch face
  (`QFontDatabase.systemFont(FixedFont)`) on every platform, `QFontInfo(font).fixedPitch()` is
  `True`. `xfail(strict=True)` gated on `sys.platform != "darwin"`; PASS on macOS.

**TC-TREE-05 — Nested SQ produces `Item i` rows and recurses >=3 levels**
- Level Widget · Priority P1 · Traces [SRS-012](requirements/SRS-012-represent-sequences-as-nested-items.md) AC-012-1, AC-012-2, AC-012-4, AC-012-5
- Fixtures: `ds_nested_sq(depth=3)` — 2 items at each level.
- Steps: 1) `populate(ds)`; 2) expand fully; 3) walk the tree.
- Expected: 1) the SQ row is expandable — AC-012-1; 2) each level has child rows `Item 0`, `Item 1` numbered from 0 — AC-012-2; 3) each item's own elements appear beneath its row, formatted per SRS-010/011 — AC-012-4; 4) the level-3 SQ is expanded by the same rules — AC-012-5.
- Deviation: PASS.

**TC-TREE-06 — `Item i` rows: no VR/desc/value, mid colour, empty SQ non-expandable**
- Level Widget · Priority P2 · Traces SRS-012 AC-012-3, AC-012-6
- Fixtures: one SQ with 2 items; one SQ with 0 items.
- Steps: 1) `populate(ds)`; 2) inspect an `Item i` row's columns 2-4 and foreground brush; 3) check the 0-item SQ row's `childCount()` / expandability.
- Expected: 2) columns 2-4 empty, foreground is the palette Mid colour — AC-012-3; 3) 0-item SQ has no children and is not expandable — AC-012-6.
- Deviation: PASS.

**TC-TREE-07 — On load, top-level rows expanded, `Item i` rows collapsed**
- Level Widget · Priority P2 · Traces SRS-012 AC-012-7
- Fixtures: `ds_flat_multivr()` (contains one SQ with 2 items).
- Steps: 1) `populate(ds)` via the load path; 2) read `isExpanded()` for the SQ row and its `Item i` children.
- Expected: 1) SQ top-level row expanded (its `Item i` rows visible); 2) each `Item i` row collapsed — AC-012-7.
- Deviation: PASS.

**TC-TREE-08 — Element raising on retrieval -> red error row, rest renders**
- Level Widget · Priority P1 · Traces [SRS-013](requirements/SRS-013-tolerate-undecodable-elements.md) AC-013-1, AC-013-2, AC-013-4
- Fixtures: `ds_bad_element("comma_ds")` plus 5 well-formed elements around it.
- Steps: 1) `populate(ds)`; 2) find the error row; 3) inspect its columns and the Value foreground brush; 4) count the other rows.
- Expected: 2/3) error row shows the tag, VR `??`, description `<decode error>`, value `<unreadable: reason>` — AC-013-1; Value text drawn red — AC-013-2; 4) all 5 other elements rendered normally — AC-013-4.
- Deviation: PASS.

**TC-TREE-09 — DS with a comma decimal renders completely with one error row**
- Level Widget · Priority P1 · Traces SRS-013 AC-013-3, AC-013-5
- Fixtures: `ds_malformed("comma_ds")` — a `DS` element whose stored text is `1,5`, plus other normal elements.
- Steps: 1) `populate(ds)`; 2) inspect rows.
- Expected: 1) the offending DS element is an error row (`<decode error>` / `<unreadable: ...>`); every other element is a normal row — AC-013-3, AC-013-5.
- Deviation: PASS.

**TC-TREE-10 — SQ whose item collection cannot be inspected -> non-expandable row, tree survives**
- Level Widget · Priority P1 · Traces SRS-013 AC-013-6, SRS-011 AC-011-6 (second sentence)
- Fixtures: `ds_bad_element("sq_len_raises")` — an SQ element whose `len()`/iteration raises.
- Steps: 1) `populate(ds)`.
- Expected: 1) that element renders as a single non-expandable row (or an error row); the rest of the dataset still renders; `populate` does not raise — AC-013-6.
- Deviation: PASS.

**TC-TREE-11 — Empty / `None` dataset shows the placeholder row**
- Level Widget · Priority P2 · Traces SRS-010 AC-010-9
- Steps: 1) call `_show_placeholder()` / `populate(None)`; 2) read the single row.
- Expected: 2) exactly one row reading `Open a DICOM file to view its tags` — AC-010-9.
- Deviation: PASS.

**TC-TREE-12 — Re-populate clears all prior rows**
- Level Widget · Priority P1 · Traces SRS-010 AC-010-10
- Fixtures: `ds_flat_multivr()` then `ds_min()`.
- Steps: 1) `populate(ds_flat_multivr())`; 2) `populate(ds_min())`; 3) walk rows.
- Expected: 3) tree contains only rows from `ds_min()`; no row from the first dataset remains — AC-010-10.
- Deviation: PASS.

**TC-TREE-13 — Double-click on an editable element row emits `edit_requested`**
- Level Widget · Priority P1 · Traces SRS-017 AC-017-4 (routing), SRS-018 AC-018-5
- Fixtures: `ds_flat_multivr()`.
- Steps: 1) `populate(ds)`; 2) connect a spy to `edit_requested`; 3) double-click a `PN` row.
- Expected: 3) `edit_requested` emitted once, carrying that row's stored `DataElement`; the row is also selected by the preceding press — SRS-017, AC-018-5.
- Deviation: PASS. Notes: this case verifies **signal routing only** (that the double-click emits
  the right payload). The actual value-assignment for AC-017-4 is TC-TED-01 step 6; the blocked-row
  side of AC-018-5 is TC-TREE-14. The matrix reflects this split.

**TC-TREE-14 — Double-click on a binary / Pixel Data row does not emit, shows no message, keeps selection**
- Level Widget · Priority P1 · Traces SRS-018 AC-018-1, AC-018-2, AC-018-5
- Fixtures: dataset with `(7FE0,0010)` Pixel Data and one `OB` private element.
- Steps: 1) `populate(ds)`; 2) spy on `edit_requested`; 3) monkeypatch `QMessageBox` static methods
  (`information`/`warning`/`critical`) to record any call; 4) single-press then double-click the
  Pixel Data row, then the `OB` row; 5) read `selectedItems()` after each.
- Expected: 3/4) `edit_requested` not emitted for either row — AC-018-1, AC-018-2; **no
  `QMessageBox` of any kind is shown** — blocking the edit is silent — AC-018-5; 5) after each
  double-click the clicked row is still the selected row (selection set by the preceding press is
  not cleared by the blocked edit) — AC-018-5.
- Deviation: PASS. Notes: Round 2 added the "no message / still selected" assertions; AC-018-5 in
  the traceability matrix now points here rather than at TC-TREE-13 (an editable-row case).

**TC-TREE-15 — Double-click on an `Item i` row does nothing**
- Level Widget · Priority P2 · Traces SRS-017 AC-017-8
- Fixtures: dataset with an SQ of >=1 item.
- Steps: 1) `populate(ds)`; 2) spy on `edit_requested`; 3) double-click an `Item i` row.
- Expected: 3) not emitted (row carries no `DataElement`) — AC-017-8.
- Deviation: PASS.

**TC-TREE-16 — `filter()`: case-insensitive, whitespace-trimmed substring across all 4 columns**
- Level Widget · Priority P1 · Traces [SRS-014](requirements/SRS-014-filter-tag-tree.md) AC-014-2, AC-014-3, AC-014-4, AC-014-5, AC-014-9
- Fixtures: dataset with `PatientName="DOE^JANE"`, `PatientID="0010ABC"`, `Modality="OCT"`.
- Steps: 1) `populate(ds)`; 2) `filter("  PATIENT ")`; 3) note visible rows; 4) `filter("0010")`; 5) `filter("jane")`.
- Expected: 2/3) rows whose Description contains `patient` (case-insensitively, trimmed) visible, others hidden — AC-014-2, AC-014-4, AC-014-9; 4) tag-fragment match on `(0010,xxxx)` rows and the `PatientID` value — AC-014-3; 5) value-fragment match shows the `PatientName` row — AC-014-5.
- Deviation: PASS.

**TC-TREE-17 — `filter()`: non-matching parent of a matching child stays visible**
- Level Widget · Priority P1 · Traces SRS-014 AC-014-6
- Fixtures: SQ `ReferencedImageSequence` (no textual match) containing an item element `PatientID` matching the filter.
- Steps: 1) `populate(ds)`; 2) `filter("PatientID")`.
- Expected: 2) the SQ row and the `Item i` row remain visible as ancestors of the match — AC-014-6.
- Deviation: PASS.

**TC-TREE-18 — `filter()`: all descendants of a matching row stay visible**
- Level Widget · Priority P1 · Traces SRS-014 AC-014-7
- Fixtures: SQ row whose Description matches the filter; item holds 3 non-matching elements.
- Steps: 1) `populate(ds)`; 2) `filter(<the SQ description>)`.
- Expected: 2) the SQ row plus its `Item i` rows plus all 3 child elements remain visible even though the children do not match — AC-014-7.
- Deviation: PASS.

**TC-TREE-19 — `filter()`: matching rows auto-expand**
- Level Widget · Priority P2 · Traces SRS-014 AC-014-8
- Fixtures: collapsed SQ whose child element matches.
- Steps: 1) `populate(ds)`; 2) collapse all; 3) `filter(<child value>)`; 4) read `isExpanded()` on the SQ and `Item i` rows.
- Expected: 4) ancestor rows expanded so the matching descendant is reachable — AC-014-8.
- Deviation: PASS.

**TC-TREE-20 — Clearing the filter restores every row; auto-expansion not undone**
- Level Widget · Priority P2 · Traces SRS-014 AC-014-10, AC-014-12
- Steps: 1) `populate(ds)`; 2) collapse all; 3) `filter("x")` (auto-expands some rows); 4) `filter("")`.
- Expected: 4) all rows visible again — AC-014-10; rows expanded by step 3 remain expanded, i.e. the pre-filter collapse state is *not* restored — AC-014-12.
- Deviation: PASS.

**TC-TREE-21 — `expandAll()` / `collapseAll()` wiring**
- Level Widget · Priority P2 · Traces [SRS-015](requirements/SRS-015-expand-and-collapse-tree.md) AC-015-3, AC-015-4, AC-015-5
- Fixtures: `ds_nested_sq(depth=3)`; select a mid-tree row first.
- Steps: 1) `populate(ds)`; 2) trigger Expand All; 3) count visible rows; 4) trigger Collapse All; 5) count visible rows.
- Expected: 3) every descendant row visible regardless of the selected row — AC-015-3, AC-015-5; 5) only top-level rows visible — AC-015-4.
- Deviation: PASS.

**TC-TREE-22 — Filter field label, placeholder, clear button**
- Level Integration · Priority P2 · Traces SRS-014 AC-014-1
- Fixtures: full main window (the filter `QLineEdit` is a main-window **toolbar** widget wired to
  `DicomTagTree.filter`; it is not a `DicomTagTree` member, so this is an Integration case per
  TEST_PLAN §2 — Round 2 ruling).
- Steps: 1) locate the toolbar filter `QLineEdit` and its preceding label; 2) read label text, placeholder, `isClearButtonEnabled()`.
- Expected: 1) label is exactly `" Filter: "` (leading + trailing space); placeholder `Tag, name, or value…`; clear button enabled — AC-014-1.
- Deviation: PASS.

**TC-TREE-23 — `load_file` clears the filter field without re-running `filter()` on the old tree**
- Level Integration · Priority P1 · Traces SRS-014 AC-014-11
- Fixtures: full main window; two synthetic files; a spy wrapping `DicomTagTree.filter`. The filter
  input is a main-window **toolbar** `QLineEdit` wired to `DicomTagTree.filter`, not a
  `DicomTagTree` member, and the case drives `load_file` on the whole `DicomViewerApp` — two
  components wired through the app, so this is Integration per TEST_PLAN §2.
- Steps: 1) `load_file(A)`; 2) type `PatientName` into the toolbar filter field (tree now filtered);
  3) reset the `filter` spy's call count; 4) `load_file(B)`; 5) inspect the filter field text and
  the spy.
- Expected: 4/5) after loading B the filter field is empty (`text() == ""`) — AC-014-11; the
  `filter` spy is **not** invoked as a side effect of clearing the field during `load_file` (the
  field is cleared with signals blocked, or the clear happens before `populate`), so no filter pass
  runs against the stale or the fresh tree from the clear itself — AC-014-11. A normal user
  keystroke in the field afterwards still calls `filter` (control assertion).
- Deviation: PASS. Notes: Round 2 — dedicated case for the AC-014-11 "signals blocked" clause,
  previously only asserted indirectly via TC-OPEN-11. Closes that GAP entry. Round 3 (Round 2
  finding 2) — relabelled Widget → Integration by the same criterion that moved TC-TREE-22 in
  Round 1: it exercises the main-window toolbar filter widget through `DicomViewerApp.load_file`,
  not `DicomTagTree` in isolation.

**TC-TREE-24 — `filter()` with a string that matches nothing hides every row and does not raise**
- Level Widget · Priority P2 · Traces SRS-014 AC-014-2, AC-014-9
- Fixtures: `ds_flat_multivr()` populated.
- Steps: 1) `populate(ds)`; 2) `filter("zznomatch_qqq")`; 3) walk every row (top-level and nested)
  reading `isHidden()`; 4) `filter("")` again.
- Expected: 2/3) every row is hidden, no placeholder row is injected, `filter` does not raise, the
  tree is simply empty of visible rows — AC-014-2; 4) clearing restores all rows — AC-014-9,
  AC-014-10.
- Deviation: PASS. Notes: Round 2 — the empty-result filter boundary was uncovered in Round 1.

---

## 3.6 `DicomImagePanel` (Widget)

Headless `QApplication`. `load_dataset` driven with synthetic datasets; display geometry read
from the label pixmap / scroll-area viewport.

**TC-IMG-01 — Grayscale MONOCHROME2, single frame: renders, label cleared, controls right**
- Level Widget · Priority P1 · Traces SRS-023 AC-023-1, AC-023-2, SRS-024 AC-024-2, SRS-026 AC-026-1
- Fixtures: `ds_monochrome2(frames=1, bits=16)`.
- Steps: 1) `panel.load_dataset(ds)`; 2) inspect the display label; 3) inspect nav-control and W/L-control visibility.
- Expected: 1) a pixmap is shown (placeholder text gone) — AC-023-1, AC-023-2; 2) frame nav hidden (1 frame) — AC-025-6; 3) Center/Width controls visible — AC-024-2, AC-026-1.
- Deviation: PASS.

**TC-IMG-02 — MONOCHROME1 inversion direction: minimum stored value renders bright**
- Level Widget · Priority P1 · Traces SRS-024 AC-024-4
- Fixtures: `ds_monochrome1(frames=1)` with a stored ramp `0..4095`, no `WindowCenter`/`WindowWidth`.
- Steps: 1) `load_dataset(ds)`; 2) read the rendered 8-bit value at the pixel whose stored value is `0` and at the pixel whose stored value is `4095`.
- Expected: 2) stored `0` renders near `255` (bright); stored `4095` renders near `0` (dark) — AC-024-4. Assert against the corrected direction, not the code's own comment.
- Deviation: PASS. Notes: the *window-order* fault (M5, SRS-027 Known deviation 1) is TC-IMG-08;
  the whole-array inversion *reference* is TC-IMG-09 (PASS — AC-024-4 mandates it) — not this case.
  This case asserts only inversion *direction*.

**TC-IMG-03 — RGB colour dataset renders on the colour branch, W/L hidden**
- Level Widget · Priority P1 · Traces SRS-023 AC-023-3, SRS-024 AC-024-3, SRS-026 AC-026-1
- Fixtures: `ds_rgb(frames=1)` (PhotometricInterpretation `RGB`, 3 samples/pixel).
- Steps: 1) `load_dataset(ds)`; 2) inspect the pixmap; 3) inspect W/L control visibility.
- Expected: 1) image shown via the colour branch (`Format_RGB888`) — AC-023-3; 3) Center/Width controls hidden — AC-024-3, AC-026-1.
- Deviation: PASS.

**TC-IMG-04 — Photometric Interpretation read defensively**
- Level Widget · Priority P2 · Traces SRS-024 AC-024-1, AC-024-6
- Fixtures: three variants — attribute absent; value `b"MONOCHROME2"` (bytes); value `" MONOCHROME2 "` (whitespace).
- Steps: 1) `load_dataset(ds)` for each.
- Expected: 1) all three treated as grayscale MONOCHROME2; no exception — AC-024-1, AC-024-6.
- Deviation: PASS.

**TC-IMG-05 — Pixel data that raises on decode: in-place message, panel does not raise**
- Level Widget · Priority P1 · Traces SRS-023 AC-023-4, AC-023-7
- Fixtures: dataset whose `pixel_array` raises (`ds_bad_element` style — declared `PixelData` present but undecodable).
- Steps: 1) `load_dataset(ds)`; 2) read the display label text.
- Expected: 1) `load_dataset` does not raise — AC-023-7; 2) label shows `Cannot render image:` followed by the underlying error text — AC-023-4.
- Deviation: PASS.

**TC-IMG-06 — No pixel data: `Cannot render image:` (absent data raises during decode)**
- Level Widget · Priority P2 · Traces SRS-023 AC-023-5
- Fixtures: `ds_min()` (no `PixelData`).
- Steps: 1) `load_dataset(ds)`; 2) read label text.
- Expected: 2) label shows `Cannot render image:` + error; the string `No image data` never appears — AC-023-5.
- Deviation: PASS.

**TC-IMG-07 — Placeholder before any load**
- Level Widget · Priority P2 · Traces SRS-023 AC-023-8
- Steps: 1) construct panel, load nothing; 2) read label text and style.
- Expected: 1) two grey lines: `Open a DICOM file` and `to view its image` — AC-023-8.
- Deviation: PASS.

**TC-IMG-08 — MONOCHROME1 + explicit dataset window: window applied to inverted data**
- Level Widget · Priority P1 · medical-correctness · Traces [SRS-027](requirements/SRS-027-derive-default-window-settings.md) Known deviation 1 · finding M5
- Fixtures: `ds_monochrome1()` with explicit `WindowCenter=2000`, `WindowWidth=1000` recorded against stored values.
- Steps: 1) `load_dataset(ds)`; 2) read the initial `wc`/`ww` used and the rendered output for a known stored value.
- Expected (baseline): 1) inversion (`arr = arr.max() - arr`) runs *before* the window attributes are read, so the device window is applied to inverted values and the image opens visibly mis-windowed.
- Deviation: **EXPECTED-FAIL (M5)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-027 Known deviation 1. *Target after fix:* window values are read before inversion
  (or inverted alongside the data); a MONOCHROME1 file that supplies a window renders the same as
  the acquiring device intended. `xfail(strict=True)`.

**TC-IMG-09 — Multi-frame MONOCHROME1: inversion reference is the whole-array maximum taken before frame splitting**
- Level Widget · Priority P1 · Traces SRS-024 AC-024-4
- Fixtures: `ds_multiframe_gray(3)` as MONOCHROME1 with per-frame distinguishable ramps (frame 0
  stored range `[0, 1000]`, frame 2 stored range `[0, 4000]`), no `WindowCenter`/`WindowWidth`.
- Steps: 1) `load_dataset(ds)`; 2) determine the scalar subtracted from every frame during
  inversion — spy on the array op, or compare frame 0's rendered output against the value predicted
  by a whole-volume-max inversion (`4000 - value`) versus a per-frame-max inversion
  (`1000 - value`).
- Expected: 2) every frame is inverted as `WHOLE_MAX - value`, where `WHOLE_MAX` is the maximum of
  the **entire decoded array** (4000 here) taken **before** the array is split into frames — the
  behaviour AC-024-4 specifies verbatim ("subtracting each value from the maximum of the whole
  decoded array, taken before any frame splitting"). Frame 0, whose own maximum is 1000, is
  therefore inverted against 4000 and its rendered contrast is compressed relative to a per-frame
  inversion; per the spec as written this is **conforming** — AC-024-4.
- Deviation: PASS. Notes: **recast from EXPECTED-FAIL to PASS in Round 3 (Round 2 finding 1).**
  Round 2 grounded this case on a "SRS-024 Known deviation" that does not exist — SRS-024's three
  Known deviations are YBR-silent (M3), PALETTE COLOR (M2) and Modality-LUT (M1), and AC-024-4 as
  written at `e10dfd5` *mandates* the whole-array reference. Code-review finding M5's "second
  fault" argues a per-displayed-frame maximum is medically correct (it avoids compressing contrast
  on mixed-range series); adopting it is a **spec change**, not a bug fix — it would add an SRS-024
  Known deviation and move this case to EXPECTED-FAIL. That divergence is logged for the
  requirements owner under "Coverage gaps & open questions". The `medical-correctness` tag was
  dropped here because the failure mode of this PASS assertion *is* the M5-preferred behaviour.
  Inversion *direction* (independent of the reference value) is covered by TC-IMG-02 and TC-IMG-55.

**TC-IMG-55 — Multi-frame MONOCHROME1: inversion direction is correct in every frame (PASS split from TC-IMG-09)**
- Level Widget · Priority P1 · medical-correctness · Traces SRS-024 AC-024-4
- Fixtures: `ds_multiframe_gray(3)` as MONOCHROME1 with per-frame distinguishable ramps (frame 0
  stored range `[0, 1000]`, frame 2 stored range `[0, 4000]`), no `WindowCenter`/`WindowWidth`.
- Steps: 1) `load_dataset(ds)`; 2) for each frame, read the rendered 8-bit value at the pixel with
  that frame's **minimum** stored value and at the pixel with its **maximum** stored value.
- Expected: 2) in every frame the stored-minimum pixel renders **brighter** than the
  stored-maximum pixel (MONOCHROME1: low stored value → bright) — AC-024-4. This holds today: the
  whole-array inversion reference (TC-IMG-09) compresses contrast but does not reverse the
  ordering.
- Deviation: PASS. Notes: Round 2 split — un-entangles AC-024-4's positive verification of
  inversion *direction* from the M5 concern. `medical-correctness` tag retained (Round 2 finding 4):
  a direction flip is a genuine wrong-image fault. If a fix accidentally flips the direction this
  PASS case fails independently of TC-IMG-09 (which, since Round 3, verifies only the reference
  value, also as PASS).

**TC-IMG-10 — Absent window attributes: auto-window from first frame min/max**
- Level Widget · Priority P1 · Traces SRS-027 AC-027-3, AC-027-5, AC-027-6
- Fixtures: `ds_monochrome2()` with pixel range `[200, 1200]`, no `WindowCenter`/`WindowWidth`.
- Steps: 1) `load_dataset(ds)`; 2) read the initial `wc`/`ww`.
- Expected: 2) `wc == 700` (midway), `ww == 1000` (max − min, floored at 1) — AC-027-3, AC-027-5, AC-027-6.
- Deviation: PASS.

**TC-IMG-11 — Both window attributes present and numeric: used as initial values**
- Level Widget · Priority P2 · Traces SRS-027 AC-027-1
- Fixtures: `ds_wl(center=40, width=400)` (MONOCHROME2).
- Steps: 1) `load_dataset(ds)`; 2) read initial `wc`/`ww`.
- Expected: 2) `wc == 40`, `ww == 400` — AC-027-1.
- Deviation: PASS. Notes: for CT-like data these are wrong-space values — that is TC-IMG-53 (M1),
  not this case.

**TC-IMG-12 — Multi-valued window attributes: first value of each is used**
- Level Widget · Priority P2 · Traces SRS-027 AC-027-2
- Fixtures: `ds_wl(center=[40, 60], width=[400, 1500], multi=True)`.
- Steps: 1) `load_dataset(ds)`; 2) read initial `wc`/`ww`.
- Expected: 2) `wc == 40`, `ww == 400` — AC-027-2.
- Deviation: PASS.

**TC-IMG-13 — Non-numeric window attribute: fall back to derived values**
- Level Widget · Priority P2 · Traces SRS-027 AC-027-4
- Fixtures: `ds_monochrome2()` range `[0, 100]`, `WindowCenter="AUTO"`, `WindowWidth="AUTO"`.
- Steps: 1) `load_dataset(ds)`; 2) read initial `wc`/`ww`.
- Expected: 2) derived: `wc == 50`, `ww == 100` — AC-027-4.
- Deviation: PASS.

**TC-IMG-14 — `WindowCenter` as a plain string takes the multi-value path**
- Level Widget · Priority P1 · medical-correctness · Traces SRS-027 Robustness note · finding M5 (third fault)
- Fixtures: `ds_wl(center="128.0", width="256.0", as_str=True)` (plain `str`, not `MultiValue`).
- Steps: 1) `load_dataset(ds)`; 2) read initial `wc`.
- Expected (baseline): 2) `hasattr(wc, "__iter__")` is `True` for a `str`, so the first character
  is taken → `wc == float("1") == 1.0`, no exception, no fallback.
- Deviation: **EXPECTED-FAIL (M5)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing the SRS-027 robustness note. *Target after fix:* multi-value is detected with an explicit
  `MultiValue`/`list` check; a bare `str` triggers the AC-027-4 fallback and yields a sensible
  derived window. `xfail(strict=True)`.

**TC-IMG-15 — Defaults computed only for grayscale**
- Level Widget · Priority P2 · Traces SRS-027 AC-027-7
- Fixtures: `ds_rgb()`.
- Steps: 1) `load_dataset(ds)`; 2) inspect whether `_auto_window` ran / W/L state.
- Expected: 2) no window values computed or displayed for the colour dataset — AC-027-7.
- Deviation: PASS.

**TC-IMG-16 — 3-D grayscale array + NumberOfFrames>1 → split along first axis**
- Level Widget · Priority P1 · Traces [SRS-025](requirements/SRS-025-navigate-multi-frame-images.md) AC-025-2
- Fixtures: `ds_multiframe_gray(5)` — array shape `(5, 64, 64)`, `NumberOfFrames=5`.
- Steps: 1) `load_dataset(ds)`; 2) count frames.
- Expected: 2) 5 frames, one per element of axis 0 — AC-025-2.
- Deviation: PASS.

**TC-IMG-17 — 4-D array + NumberOfFrames>1 → split unconditionally (not gated on colour)**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-3
- Fixtures: grayscale dataset whose decoded array is `(4, 64, 64, 3)`, `NumberOfFrames=4`, PhotometricInterpretation MONOCHROME2.
- Steps: 1) `load_dataset(ds)`; 2) count frames.
- Expected: 2) 4 frames, split along axis 0 even though the dataset is not classed colour — AC-025-3.
- Deviation: PASS.

**TC-IMG-18 — Missing / non-numeric NumberOfFrames treated as 1**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-1
- Fixtures: two variants — no `NumberOfFrames`; `NumberOfFrames="X"`.
- Steps: 1) `load_dataset(ds)` for each; 2) count frames.
- Expected: 2) 1 frame for both — AC-025-1.
- Deviation: PASS.

**TC-IMG-19 — NumberOfFrames == 1 → single frame**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-4
- Fixtures: `ds_monochrome2(frames=1)` with `NumberOfFrames=1`.
- Steps: 1) `load_dataset(ds)`; 2) count frames.
- Expected: 2) exactly 1 frame — AC-025-4.
- Deviation: PASS.

**TC-IMG-20 — >1 declared frame, unexpected array rank → fall back to single frame**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-5
- Fixtures: `NumberOfFrames=3` but decoded array is 2-D `(64,64)`.
- Steps: 1) `load_dataset(ds)`; 2) count frames.
- Expected: 2) 1 frame; no exception — AC-025-5.
- Deviation: PASS.

**TC-IMG-21 — 1 declared frame but a 3-D grayscale array → raises during render**
- Level Widget · Priority P1 · Traces SRS-025 Known deviation · finding S1
- Fixtures: `NumberOfFrames=1`, decoded array 3-D `(8, 64, 64)`, grayscale.
- Steps: 1) `load_dataset(ds)`.
- Expected (baseline): 1) not detected as multi-frame; passed on as one frame; the renderer
  unpacks exactly two dimensions and raises; the exception is unguarded and escapes the panel.
- Deviation: **EXPECTED-FAIL (S1)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing the SRS-025 Known deviation (the conforming >1-declared-frame path is TC-IMG-20).
  *Target after fix:* the rank mismatch is detected (as in the >1-declared case) or the render is
  guarded so the panel shows `Cannot render image:` and the rest of the load proceeds.
  `xfail(strict=True)`.

**TC-IMG-22 — Nav controls visible only when more than one frame**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-6
- Fixtures: `ds_monochrome2(frames=1)`; `ds_multiframe_gray(3)`.
- Steps: 1) `load_dataset` each; 2) read nav-control visibility.
- Expected: 2) hidden for 1 frame, visible for 3 — AC-025-6.
- Deviation: PASS.

**TC-IMG-23 — Frame indicator text is `Frame n / N`, 1-based**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-7
- Fixtures: `ds_multiframe_gray(4)`.
- Steps: 1) `load_dataset(ds)`; 2) read indicator; 3) next frame; 4) read indicator.
- Expected: 2) `Frame 1 / 4`; 4) `Frame 2 / 4` — AC-025-7.
- Deviation: PASS.

**TC-IMG-24 — Prev disabled on first frame, next disabled on last**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-8
- Fixtures: `ds_multiframe_gray(3)`.
- Steps: 1) `load_dataset(ds)`; 2) read prev/next `isEnabled()`; 3) go to last frame; 4) read again.
- Expected: 2) prev disabled, next enabled; 4) prev enabled, next disabled — AC-025-8.
- Deviation: PASS.

**TC-IMG-25 — Prev/next shows the adjacent frame and updates the indicator**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-9
- Fixtures: `ds_multiframe_gray(3)` with per-frame distinguishable content (each frame a distinct
  constant value).
- Steps: 1) `load_dataset(ds)`; 2) record `hash(label.pixmap().toImage().bits().tobytes())` (or
  `QImage.cacheKey()` after `toImage()`) as `H0`; 3) `_next_frame()`; 4) record the hash again as
  `H1` and read the indicator; 5) `_prev_frame()`; 6) record the hash as `H2` and read the
  indicator.
- Expected: 3/4) `H1 != H0`, indicator `Frame 2 / 3`, and the read-back mean pixel value matches
  frame 1's constant; 5/6) `H2 == H0` (byte-for-byte), indicator `Frame 1 / 3` — AC-025-9.
- Deviation: PASS. Notes: Round 2 — "compare displayed pixmap" made objective as a `toImage()`
  byte-hash comparison; `SmoothTransformation` etc. are not read back off a `QPixmap`.

**TC-IMG-25b — The frame slider runs through the frames**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-12
- Fixtures: `ds_multiframe_gray(200)`; then `ds_multiframe_gray(3)`.
- Steps: 1) `load_dataset(ds)`; 2) read the slider's range, value and focus policy; 3) set it to
  120; 4) `_next_frame()`; 5) send the slider a wheel notch towards the user, then two to the
  right; 6) load the 3-frame dataset.
- Expected: 2) 0 … 199 at 0, no focus; 3) frame 120 shown, `Frame 121 / 200`; 4) the slider at
  121; 5) frames 122, then 124; 6) 0 … 2 at 0 — AC-025-12.
- Deviation: PASS.

**TC-IMG-26 — Out-of-range frame index is clamped**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-10
- Fixtures: `ds_multiframe_gray(3)`.
- Steps: 1) `load_dataset(ds)`; 2) call `_show_frame(99)`; 3) call `_show_frame(-5)`.
- Expected: 2) clamps to frame index 2; 3) clamps to 0; no exception — AC-025-10.
- Deviation: PASS.

**TC-IMG-27 — First frame displayed automatically on load**
- Level Widget · Priority P2 · Traces SRS-025 AC-025-11
- Fixtures: `ds_multiframe_gray(3)`.
- Steps: 1) `load_dataset(ds)`; 2) read the indicator and pixmap without any navigation.
- Expected: 2) `Frame 1 / 3` and frame-0 content shown — AC-025-11.
- Deviation: PASS.

**TC-IMG-28 — Loading a new file clears prior image/frames and hides controls first**
- Level Widget · Priority P2 · Traces SRS-023 AC-023-6
- Fixtures: `ds_multiframe_gray(4)` then `ds_rgb()`.
- Steps: 1) `load_dataset(multiframe)`; 2) `load_dataset(rgb)`; 3) inspect frame list, controls, W/L.
- Expected: 3) previous image and frame list cleared; frame + W/L controls hidden before the new render; `wc`/`ww` not reset to fixed constants (recomputed for grayscale loads) — AC-023-6.
- Deviation: PASS.

**TC-IMG-29 — Two labelled sliders with numeric read-outs**
- Level Widget · Priority P2 · Traces SRS-026 AC-026-2
- Fixtures: `ds_monochrome2()`.
- Steps: 1) `load_dataset(ds)`; 2) inspect the W/L widgets.
- Expected: 2) two horizontal `QSlider`s labelled `Center:` and `Width:`, each with a numeric label showing the current value — AC-026-2.
- Deviation: PASS.

**TC-IMG-30 — Moving a slider re-renders and updates its read-out**
- Level Widget · Priority P1 · Traces SRS-026 AC-026-5
- Fixtures: `ds_monochrome2()` with a wide value range.
- Steps: 1) `load_dataset(ds)`; 2) capture `H0 = hash(label.pixmap().toImage().bits().tobytes())`;
  3) set the Center slider to a new value; 4) capture `H1`, read the Center numeric read-out label;
  5) set the Width slider to a new value; 6) capture `H2`, read the Width read-out label.
- Expected: 4) `H1 != H0` (the rendered image bytes changed), Center read-out string equals the new
  slider value; 6) `H2 != H1`, Width read-out equals its new value — AC-026-5.
- Deviation: PASS. Notes: Round 2 — "displayed pixmap changed" specified as a `toImage()` byte-hash
  inequality.

**TC-IMG-31 — Setting the initial slider positions does not itself re-render**
- Level Widget · Priority P2 · Traces SRS-026 AC-026-9
- Fixtures: `ds_monochrome2()`.
- Steps: 1) spy on `_rebuild_pixmaps` / `_update_display`; 2) `load_dataset(ds)`.
- Expected: 2) the initial `setValue` calls that position the sliders are made with signals blocked / before wiring, so they do not trigger an extra re-render beyond the initial display — AC-026-9.
- Deviation: PASS.

**TC-IMG-32 — Centre slider span**
- Level Widget · Priority P2 · Traces SRS-026 AC-026-7
- Fixtures: `ds_wl(center=40, width=400)`.
- Steps: 1) `load_dataset(ds)`; 2) read the Center slider min/max.
- Expected: 2) span is centre ± max(1000, 3×400) = ± 1200 → `[-1160, 1240]` — AC-026-7.
- Deviation: PASS.

**TC-IMG-33 — Width slider span**
- Level Widget · Priority P2 · Traces SRS-026 AC-026-8
- Fixtures: `ds_wl(center=40, width=400)`.
- Steps: 1) `load_dataset(ds)`; 2) read the Width slider min/max.
- Expected: 2) `[1, 1600]` (1 to 4×400) — AC-026-8.
- Deviation: PASS.

**TC-IMG-34 — Slider width floored at 1; dataset width not floored**
- Level Widget · Priority P2 · Traces SRS-026 AC-026-6
- Fixtures: `ds_wl(center=500, width=0)`.
- Steps: 1) `load_dataset(ds)`; 2) inspect the width actually passed to `array_to_qpixmap`; 3) move the Width slider to its minimum.
- Expected: 2) the dataset width 0 is passed unfloored (only the `array_to_qpixmap` divisor guard, AC-026-4, prevents a crash); 3) a width from the slider is floored at 1 before use — AC-026-6.
- Deviation: PASS. Notes: cross-ref TC-A2P-02.

**TC-IMG-35 — Window/level change re-windows every frame, not just the visible one**
- Level Widget · Priority P1 · Traces SRS-026 limitation · finding P1
- Fixtures: `ds_multiframe_gray(20)`.
- Steps: 1) `load_dataset(ds)`; 2) spy on the per-frame `array_to_qpixmap` call count; 3) move the Center slider once.
- Expected (baseline): 3) `array_to_qpixmap` invoked ~20 times (once per frame) for a single slider tick.
- Deviation: **EXPECTED-FAIL (P1)**. Asserts no AC as satisfied today — pure performance baseline
  citing the SRS-026 limitation (no functional AC). *Target after fix:* the pixmap cache is lazy
  and per-frame; one slider tick triggers exactly **1** windowing pass (the displayed frame).
  `xfail(strict=True)`; this case is the machine check for whether P1 is fixed.

**TC-IMG-36 — Encapsulated PDF detected by SOP Class UID**
- Level Widget · Priority P1 · Traces [SRS-029](requirements/SRS-029-render-encapsulated-pdf.md) AC-029-1
- Fixtures: `ds_encap_pdf(pages=1)` with `SOPClassUID == "1.2.840.10008.5.1.4.1.1.104.1"`.
- Steps: 1) call `panel._is_encapsulated_pdf(ds)`.
- Expected: 1) returns `True` — AC-029-1.
- Deviation: PASS.

**TC-IMG-37 — Encapsulated PDF detected by MIME type substring**
- Level Widget · Priority P2 · Traces SRS-029 AC-029-2
- Fixtures: dataset with `MIMETypeOfEncapsulatedDocument == "Application/PDF"` (mixed case), no matching SOP Class.
- Steps: 1) call `_is_encapsulated_pdf(ds)`.
- Expected: 1) `True` (substring `pdf` matched case-insensitively) — AC-029-2.
- Deviation: PASS.

**TC-IMG-38 — Encapsulated PDF detected by `%PDF` magic bytes**
- Level Widget · Priority P2 · Traces SRS-029 AC-029-3
- Fixtures: dataset with neither SOP Class nor MIME match, but `EncapsulatedDocument` starting `b"%PDF-1.7"`.
- Steps: 1) call `_is_encapsulated_pdf(ds)`.
- Expected: 1) `True` — AC-029-3.
- Deviation: PASS.

**TC-IMG-39 — Detection precedes pixel-data decode**
- Level Widget · Priority P1 · Traces SRS-029 AC-029-4
- Fixtures: `ds_encap_pdf(pages=2, with_pixels=True)` — both a valid encapsulated PDF and a valid `PixelData`.
- Steps: 1) `load_dataset(ds)`; 2) count frames and inspect content.
- Expected: 2) the 2 PDF pages are shown, the pixel data is ignored — AC-029-4.
- Deviation: PASS.

**TC-IMG-40 — Multi-page PDF renders one frame per page, in order, at 2x, navigable**
- Level Widget · Priority P1 · Traces SRS-029 AC-029-5, AC-029-6
- Fixtures: `ds_encap_pdf(pages=3)` — generated 3-page PDF with distinguishable page content.
- Steps: 1) `load_dataset(ds)`; 2) count frames; 3) read the indicator; 4) step through pages.
- Expected: 2) 3 frames in document order; 3) `Frame 1 / 3`; 4) frame controls of SRS-025 navigate the pages — AC-029-5, AC-029-6.
- Deviation: PASS. Notes: 2x scale asserted by comparing rendered frame pixel size to the PDF page
  point size × 2 (± rounding).

**TC-IMG-41 — PDF pages treated as colour → W/L hidden**
- Level Widget · Priority P2 · Traces SRS-029 AC-029-10
- Fixtures: `ds_encap_pdf(pages=1)`.
- Steps: 1) `load_dataset(ds)`; 2) read W/L control visibility.
- Expected: 2) Center/Width controls hidden — AC-029-10.
- Deviation: PASS.

**TC-IMG-42 — Unextractable encapsulated document → `Cannot extract PDF data:`**
- Level Widget · Priority P2 · Traces SRS-029 AC-029-7
- Fixtures: `ds_encap_pdf(payload="empty")` — detected as PDF (SOP Class) but `EncapsulatedDocument` access raises.
- Steps: 1) `load_dataset(ds)`; 2) read label text.
- Expected: 2) `Cannot extract PDF data:` + error — AC-029-7.
- Deviation: PASS.

**TC-IMG-43 — Non-PDF data not openable → `Cannot open PDF:`**
- Level Widget · Priority P2 · Traces SRS-029 AC-029-8
- Fixtures: `ds_encap_pdf(payload="not_pdf")` — SOP Class matches, payload is `b"%PDF" + b"garbage"` that PyMuPDF rejects.
- Steps: 1) `load_dataset(ds)`; 2) read label text.
- Expected: 2) `Cannot open PDF:` + error — AC-029-8.
- Deviation: PASS.

**TC-IMG-44 — PDF opens but yields no renderable pages**
- Level Widget · Priority P2 · Traces SRS-029 AC-029-9
- Fixtures: `ds_encap_pdf(payload="valid", pages=0)`. **Fixture-feasibility note (Round 2):** a
  hand-built raw-bytes "valid PDF with zero pages" is rejected by most parsers including PyMuPDF.
  Build this fixture as **either** (a) a captured byte blob checked into the test-data module that
  `fitz.open()` accepts but reports `page_count == 0`, **or** (b) a PyMuPDF-generated document
  (`fitz.open()`, add nothing, `doc.tobytes()`). If neither yields `page_count == 0` on the CI
  PyMuPDF version, drive the case by monkeypatching the opened document's `page_count` / iteration
  to be empty and mark the note. Confirm during Phase 0.
- Steps: 1) `load_dataset(ds)`; 2) read label text.
- Expected: 2) exactly `PDF contains no renderable pages.` — AC-029-9.
- Deviation: PASS.

**TC-IMG-45 — Rendering failure mid-loop escapes the load and leaks the document**
- Level Widget · Priority P1 · Traces SRS-029 Known deviation · finding S1
- Fixtures: `ds_encap_pdf(pages=3)`; monkeypatch the page-rasterise call to raise on page index 1.
- Steps: 1) `load_dataset(ds)`; 2) observe the exception path; 3) check whether `doc.close()` ran.
- Expected (baseline): 1) the exception propagates out of `load_dataset`/`load_file` (loop is
  outside any `try`); 3) `doc.close()` is skipped, leaking the MuPDF document; subsequent load
  steps (sector detection, status bar, recent files) do not run.
- Deviation: **EXPECTED-FAIL (S1)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing the SRS-029 Known deviation (the happy-path multi-page render is TC-IMG-40). *Target after
  fix:* per-page failures are caught so one bad page does not lose the document; the document is
  closed on every path (`with fitz.open(...)`); the panel shows an in-place message and the rest of
  the load proceeds. `xfail(strict=True)`.

**TC-IMG-46 — Viewport fit: aspect ratio preserved, smooth, centred**
- Level Widget · Priority P2 · Traces [SRS-028](requirements/SRS-028-fit-image-to-viewport.md) AC-028-1, AC-028-2, AC-028-3, AC-028-6
- Fixtures: `ds_monochrome2()` with a non-square frame (e.g. 100×200); panel given a fixed viewport size.
- Steps: 1) spy on `QPixmap.scaled` (wrap it, record the positional/keyword args of every call);
  2) `load_dataset(ds)`; 3) read the displayed pixmap size; 4) inspect the display label alignment.
- Expected: 2/3) the recorded `scaled(...)` call passes `Qt.AspectRatioMode.KeepAspectRatio` and
  `Qt.TransformationMode.SmoothTransformation`, and the target size fits inside the viewport;
  the resulting pixmap keeps the source 1:2 ratio and is never larger than the viewport in either
  axis — AC-028-1, AC-028-2, AC-028-3; 4) the label's `alignment()` is `Qt.AlignmentFlag.AlignCenter`
  (or the pixmap is centred in the scroll area viewport) — AC-028-6.
- Deviation: PASS. Notes: Round 2 — `SmoothTransformation` is not stored on the resulting
  `QPixmap` and cannot be read back; the case now asserts the **arguments to the `scaled(...)`
  call** via a spy.

**TC-IMG-47 — Resize / splitter move rescales the displayed frame**
- Level Widget · Priority P2 · Traces SRS-028 AC-028-4
- Fixtures: `ds_monochrome2()`.
- Steps: 1) `load_dataset(ds)`; 2) record displayed pixmap size; 3) resize the panel larger; 4) trigger `resizeEvent`; 5) record size again.
- Expected: 5) displayed pixmap rescaled to the new viewport — AC-028-4.
- Deviation: PASS.

**TC-IMG-48 — Frame / window change redisplays at the current viewport size**
- Level Widget · Priority P2 · Traces SRS-028 AC-028-5
- Fixtures: `ds_multiframe_gray(3)`; resize panel after load.
- Steps: 1) `load_dataset(ds)`; 2) resize; 3) `_next_frame()`; 4) read displayed size.
- Expected: 4) new frame displayed scaled to the current (resized) viewport, not the original — AC-028-5.
- Deviation: PASS.

**TC-IMG-49 — Resize with no frame loaded does not raise**
- Level Widget · Priority P2 · Traces SRS-028 AC-028-7
- Steps: 1) construct panel, load nothing; 2) trigger `resizeEvent`.
- Expected: 2) no exception — AC-028-7.
- Deviation: PASS.

**TC-IMG-50 — Placeholder styling removed once a frame is shown**
- Level Widget · Priority P2 · Traces SRS-028 AC-028-8
- Fixtures: `ds_monochrome2()`.
- Steps: 1) construct panel (grey placeholder text visible); 2) `load_dataset(ds)`; 3) inspect the label stylesheet / palette.
- Expected: 3) the grey helper-text styling is cleared so it does not persist over the image — AC-028-8.
- Deviation: PASS.

**TC-IMG-56 — YBR_FULL classed as colour, W/L hidden, renders without raising (PASS split from TC-IMG-51)**
- Level Widget · Priority P1 · Traces SRS-024 AC-024-3, SRS-023 AC-023-1, SRS-026 AC-026-1
- Fixtures: `ds_ybr()` — PhotometricInterpretation `YBR_FULL`, 3 samples/pixel.
- Steps: 1) `load_dataset(ds)`; 2) inspect the grayscale-vs-colour classification and W/L control
  visibility; 3) confirm a pixmap is shown and `load_dataset` did not raise.
- Expected: 1/2) the dataset is classed as **colour**, the Center/Width controls are **hidden** —
  AC-024-3, AC-026-1; 3) an image is displayed (placeholder gone), no exception escapes
  `load_dataset` — AC-023-1. This holds today regardless of pydicom version **because** the bare
  `except: pass` at `main.py:517-522` swallows the conversion error (code-review M3) and a —
  wrongly coloured — image still renders; "renders without raising" here is not clean behaviour.
- Deviation: PASS. Notes: Round 2 split — the *correctness* of the YBR→RGB conversion (AC-024-5)
  is the deviation and lives in TC-IMG-51; this case keeps only the classification/robustness part
  that conforms today, so it is not lost when M3 is fixed.

**TC-IMG-51 — YBR→RGB conversion silently fails on the pydicom-3 path (deviation only)**
- Level Widget · Priority P1 · medical-correctness · Traces SRS-024 Known deviation 1 · finding M3
- Fixtures: `ds_ybr()` — PhotometricInterpretation `YBR_FULL`, known YBR triples with known RGB
  equivalents (e.g. YBR for pure red / green / blue / mid-grey).
- Steps: 1) `load_dataset(ds)`; 2) `pixmap.toImage()` and read back the pixel colours at the known
  positions; 3) capture whether the conversion path raised internally and whether any message was
  shown in the label.
- Expected (baseline): on the pydicom-3 path the `pydicom.pixel_data_handlers.util` import fails
  (or `convert_color_space` raises), the bare `except: pass` swallows it, and step 2's read-back
  pixels **do not** match the RGB equivalents of the YBR input — false colour is shown with **no**
  error message.
- Deviation: **EXPECTED-FAIL (M3)**, `xfail(strict=False)` — outcome depends on the installed
  pydicom major version (v2: conversion path present, may pass; v3: relocated to `pydicom.pixels`,
  fails). Asserts no AC as satisfied today. *Target after fix:* module-scope import with a
  `pydicom.pixels` fallback; on conversion failure the error is shown in the label; and the
  read-back pixels in step 2 match the known RGB equivalents (a broken YBR→RGB matrix fails the
  case) — AC-024-5. See the CI matrix note in TEST_PLAN §6 / finding S2.

**TC-IMG-54 — PALETTE COLOR classed as colour, W/L hidden (PASS split from TC-IMG-52)**
- Level Widget · Priority P1 · Traces SRS-024 AC-024-3, SRS-026 AC-026-1
- Fixtures: `ds_palette()` — PhotometricInterpretation `PALETTE COLOR` with RGB LUT descriptors and
  2-D index data.
- Steps: 1) `load_dataset(ds)`; 2) inspect the grayscale-vs-colour classification; 3) read the
  Center/Width control visibility; 4) confirm `load_dataset` did not raise.
- Expected: 2) `PALETTE COLOR` is classed as **colour** — AC-024-3; 3) Center/Width controls are
  **hidden** — AC-024-3, AC-026-1; 4) no exception escapes `load_dataset`.
- Deviation: PASS. Notes: Round 2 split — the classification conforms today; only the LUT
  application is broken (TC-IMG-52). This PASS assertion survives the M2 fix.

**TC-IMG-52 — PALETTE COLOR colour LUT never applied (deviation only)**
- Level Widget · Priority P1 · medical-correctness · Traces SRS-024 Known deviation 2 · finding M2
- Fixtures: `ds_palette()` — RGB LUT descriptors chosen so a known index maps to a known, distinct
  RGB colour (e.g. index 1 → pure red via the red LUT), 2-D index data.
- Steps: 1) `load_dataset(ds)`; 2) `pixmap.toImage()` and read back the colour at a pixel whose
  palette index has a known LUT colour.
- Expected (baseline): 2) the colour LUT is never applied — the 2-D index array falls through
  `array_to_qpixmap` to `Format_Grayscale8`, so the read-back pixel is a **grey** whose value is
  the raw palette index, **not** the LUT colour; nothing raises.
- Deviation: **EXPECTED-FAIL (M2)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-024 Known deviation 2. *Target after fix:* `apply_color_lut(arr, ds)` runs for
  PALETTE COLOR before the renderer, the result is treated as RGB, and step 2's read-back pixel
  equals the known LUT colour. `xfail(strict=True)`.

**TC-IMG-53 — Rescale Slope/Intercept never applied: CT window in the wrong value space**
- Level Widget · Priority P1 · medical-correctness · Traces SRS-024 Known deviation 3, SRS-027 deviation 2 · finding M1
- Fixtures: `ds_monochrome2()` shaped like CT — stored values ~`[0, 2048]`, `RescaleIntercept=-1024`,
  `RescaleSlope=1`, `WindowCenter=40`, `WindowWidth=400` (Hounsfield soft-tissue window).
- Steps: 1) `load_dataset(ds)`; 2) inspect the array values the window is applied to.
- Expected (baseline): 2) `RescaleSlope`/`RescaleIntercept` do not appear anywhere; the window
  `center 40, width 400` is applied to raw stored values (~1064), landing far outside the intended
  range; the image renders and is wrong.
- Deviation: **EXPECTED-FAIL (M1)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-024 Known deviation 3. *Target after fix:* `slope * arr + intercept` (or
  `apply_modality_lut`) is applied once at load, before `_raw_frames`, so the dataset window and
  the sliders both operate in rescaled units. `xfail(strict=True)`.

---

## 3.7 Sector wheels — `RNFL12Widget`, `Macula6Widget` (Widget)

Headless `QApplication`. Wheels sized to a fixed geometry; hit-testing driven with synthesised
`QMouseEvent`s at computed coordinates. Round-trip angle arithmetic is treated as already
verified — these cases *lock it in* as a regression, they do not re-derive it.

**TC-WHEEL-01 — `set_values()` / `clear()`: array sized to N, colour by populated-vs-empty**
- Level Widget · Priority P2 · Traces SRS-030 AC-030-6, SRS-031 AC-031-4
- Fixtures: `RNFL12Widget` (N=12), `Macula6Widget` (N=6).
- Steps: 1) `set_values([1,2,3])` (short); 2) `set_values(list(range(20)))` (long); 3) `set_values` with some `None` entries; 4) `clear()`.
- Expected: 1) padded to N, missing entries empty; 2) truncated to N; 3) populated sectors drawn in the filled colour, `None` sectors in the empty colour — AC-030-6, AC-031-4; 4) all sectors empty.
- Deviation: PASS.

**TC-WHEEL-02 — RNFL sector geometry: sector 0 centred at 12 o'clock, 30° each, boundaries on half-hours**
- Level Widget · Priority P2 · Traces SRS-030 AC-030-5
- Fixtures: `RNFL12Widget` at radius 150.
- Steps: 1) compute the angular span of each of the 12 sectors from the widget's geometry helper (or via hit-testing sweeps).
- Expected: 1) sector 0 spans −15°…+15° about the 12 o'clock axis; every sector spans 30°; boundaries fall on the half-hour marks — AC-030-5.
- Deviation: PASS.

**TC-WHEEL-03 — RNFL hit-testing: each of the 12 sectors emits `sector_clicked` with its index**
- Level Widget · Priority P1 · Traces SRS-030 AC-030-5, [SRS-032](requirements/SRS-032-edit-sector-value-by-clicking-wheel.md) AC-032-1
- Fixtures: `RNFL12Widget`, fixed size; `sector_clicked` connected to a spy.
- Steps: 1) for i in 0..11, synthesise a left-button `mousePressEvent` at a point at ~0.7·radius along the angular centre of sector i; 2) record the emitted index.
- Expected: 1) each click emits `sector_clicked` exactly once with argument `i` — all 12 verified individually — AC-032-1.
- Deviation: PASS.

**TC-WHEEL-04 — RNFL wrap-around boundary sectors (index 11 ↔ 0)**
- Level Widget · Priority P1 · Traces SRS-030 AC-030-5, AC-032-1
- Fixtures: `RNFL12Widget`.
- Steps: 1) click just clockwise of the 12 o'clock axis (should be sector 0); 2) click just anticlockwise of it (should be sector 11).
- Expected: 1) emits index 0; 2) emits index 11 — the arithmetic across the 0°/360° seam is correct — AC-030-5, AC-032-1.
- Deviation: PASS.

**TC-WHEEL-05 — RNFL click outside the wheel radius is ignored**
- Level Widget · Priority P1 · Traces SRS-032 AC-032-1
- Steps: 1) connect spy; 2) click at 1.3·radius from centre.
- Expected: 2) `sector_clicked` not emitted — AC-032-1.
- Deviation: PASS.

**TC-WHEEL-06 — RNFL non-left-button click is ignored**
- Level Widget · Priority P1 · Traces SRS-032 AC-032-3
- Steps: 1) connect spy; 2) synthesise a right-button and a middle-button press inside a sector.
- Expected: 2) `sector_clicked` not emitted for either — AC-032-3.
- Deviation: PASS.

**TC-WHEEL-07 — Macula hit-testing: each of the 6 sectors emits `sector_clicked` with its index**
- Level Widget · Priority P1 · Traces SRS-031 AC-031-3, SRS-032 AC-032-1
- Fixtures: `Macula6Widget`, fixed size; spy connected.
- Steps: 1) for i in 0..5, click at ~0.6·radius along the centre of sector i (S centred at 12 o'clock, then clockwise); 2) record the emitted index.
- Expected: 1) each click emits `sector_clicked` once with `i`; sectors are 60° segments — AC-031-3, AC-032-1.
- Deviation: PASS.

**TC-WHEEL-08 — Macula click inside the fovea circle is ignored**
- Level Widget · Priority P1 · Traces SRS-031 AC-031-6, SRS-032 AC-032-2
- Steps: 1) connect spy; 2) click at the centre and at 0.1·radius (inside the fovea circle, which is 1/5·radius).
- Expected: 2) `sector_clicked` not emitted for either — AC-032-2.
- Deviation: PASS.

**TC-WHEEL-09 — Macula click outside radius / non-left button ignored**
- Level Widget · Priority P2 · Traces SRS-032 AC-032-1, AC-032-3
- Steps: 1) connect spy; 2) left-click at 1.2·radius; 3) right-click inside a sector.
- Expected: 2/3) `sector_clicked` not emitted — AC-032-1, AC-032-3.
- Deviation: PASS.

**TC-WHEEL-10 — RNFL value display: whole number, `n/a` for marker, radius thresholds**
- Level Widget · Priority P2 · Traces SRS-030 AC-030-7
- Fixtures: `RNFL12Widget` with values `[70.4, 70.6, "n/a", ...]`.
- Steps: 1) render at radius 150; 2) render at radius 20 (below 30 px); 3) render at radius 8 (below 10 px).
- Expected: 1) sector labels show `70`, `71`, `n/a` (rounded to whole number; marker text) — AC-030-7; 2) sector labels and values not drawn (radius < 30 px); 3) only the title drawn (radius < 10 px); no exception in any case — AC-030-7.
- Deviation: PASS.

**TC-WHEEL-11 — RNFL total caption formatting**
- Level Widget · Priority P2 · Traces SRS-030 AC-030-8
- Steps: 1) set total 95 → read caption; 2) set total `"n/a"` → read caption; 3) unset total → read caption.
- Expected: 1) caption ends `  ·  Total: 95 µm` (micro sign U+00B5, two spaces + middot + two spaces); 2) `  ·  Total: n/a`; 3) no `Total` fragment — AC-030-8.
- Deviation: PASS.

**TC-WHEEL-12 — Macula value display: one decimal place, `n/a` for marker**
- Level Widget · Priority P2 · Traces SRS-031 AC-031-5
- Fixtures: `Macula6Widget` values `[30.25, 31.0, "n/a", 28.9, 27.44, 26.0]`.
- Steps: 1) render at radius 150; 2) read the sector value strings.
- Expected: 2) `30.2`/`30.3`, `31.0`, `n/a`, `28.9`, `27.4`, `26.0` (one decimal; marker text) — AC-031-5.
- Deviation: PASS.

**TC-WHEEL-13 — Macula fovea circle geometry and total display**
- Level Widget · Priority P2 · Traces SRS-031 AC-031-6, AC-031-7
- Steps: 1) render at radius 150 → read fovea circle radius; 2) render at radius 20 → read fovea circle radius; 3) set total 280 → read fovea text; 4) set total `"n/a"` → read fovea text.
- Expected: 1) fovea radius = 30 (1/5·150); 2) fovea radius = 6 (floor); 3) fovea shows `280` (rounded whole); 4) shows `n/a` — AC-031-6, AC-031-7.
- Deviation: PASS.

**TC-WHEEL-14 — Macula caption: layer name + total**
- Level Widget · Priority P2 · Traces SRS-031 AC-031-8
- Steps: 1) caption with layer `"GCL+"` and total 280; 2) caption with no layer name and total `"n/a"`.
- Expected: 1) `GCL+  ·  Total: 280 µm` (U+00B5); 2) `Macula6  ·  Total: n/a` — AC-031-8.
- Deviation: PASS.

**TC-WHEEL-15 — Painting at degenerate sizes does not raise**
- Level Widget · Priority P2 · Traces SRS-030 AC-030-7, SRS-031 AC-031-5 (protective)
- Fixtures: both wheels, populated with values including a marker.
- Steps: 1) resize to a radius of 9 px; 2) force a repaint; 3) resize to a radius of 4 px; 4) force a repaint.
- Expected: 2/4) no exception; below 10 px only the title is drawn — geometry robustness protecting AC-030-7 / AC-031-5.
- Deviation: PASS. Notes: also exercises the Q5 painter-lifetime concern — a malformed value inside
  a paint pass must not leave a `QPainter` attached; assert no `QPainter::begin` warning is logged.

**TC-WHEEL-16 — RNFL sector labels are the keys stripped of the `12_` prefix**
- Level Widget · Priority P2 · Traces SRS-030 AC-030-4
- Fixtures: `RNFL12Widget` populated via `SectorPanel._try_auto_rnfl` result (or `set_labels`).
- Steps: 1) render; 2) read the 12 label strings.
- Expected: 2) `["S","SN","NS","N","NI","IN","I","IT","TI","T","TS","ST"]` — AC-030-4.
- Deviation: PASS.

---

## 3.8 `SectorPanel` (Widget)

Headless `QApplication`. `SectorPanel` constructed standalone; `QInputDialog.getText` and
`QMessageBox.warning` monkeypatched; `data_modified` connected to a spy.

> **Round 2 relabel:** every `TC-SPANEL-*` case constructs `SectorPanel` standalone and drives its
> methods directly, which is **Widget** per TEST_PLAN §2 (`TC-SPANEL-04..12` were mislabelled
> Integration in Round 1). The genuine main-window integration coverage for sector editing is
> `TC-EDIT-06` and `TC-E2E-03`.

**TC-SPANEL-01 — `load_dataset()`: both wheels populate independently; either → "found"**
- Level Widget · Priority P1 · Traces SRS-033 AC-033-4, SRS-030, SRS-031
- Fixtures: `ds_topcon("both")`; `ds_topcon("rnfl")` (RNFL only); `ds_topcon("macula")` (Macula only).
- Steps: 1) `panel.load_dataset(ds)` for each; 2) inspect each wheel's populated state and the returned boolean.
- Expected: 1) `both` → both wheels populated, returns `True`; `rnfl` → RNFL populated, Macula empty, returns `True`; `macula` → Macula populated, RNFL empty, returns `True` — AC-033-4.
- Deviation: PASS.

**TC-SPANEL-02 — Neither wheel finds data → both cleared, returns `False`**
- Level Widget · Priority P1 · Traces SRS-030 AC-030-10, SRS-031 AC-031-10, SRS-033 AC-033-3
- Fixtures: `ds_min()` (no private sequence).
- Steps: 1) `panel.load_dataset(ds)`; 2) inspect wheels and return value.
- Expected: 2) both wheels empty, no caption, no error; returns `False` — AC-030-10, AC-031-10.
- Deviation: PASS.

**TC-SPANEL-03 — Loading a new file clears wheels/totals/captions first**
- Level Widget · Priority P2 · Traces SRS-030 AC-030-11, SRS-031 AC-031-11
- Fixtures: `ds_topcon("both")` then `ds_min()`.
- Steps: 1) `load_dataset(both)`; 2) `load_dataset(ds_min())`; 3) inspect wheels.
- Expected: 3) both wheels, their totals and captions cleared before the second dataset is examined — AC-030-11, AC-031-11.
- Deviation: PASS.

**TC-SPANEL-04 — `_edit_sector()`: numeric entry updates display and writes back to JSON**
- Level Widget · Priority P1 · Traces SRS-032 AC-032-6, AC-032-9, AC-032-10, AC-022-3
- Fixtures: `ds_topcon("rnfl")` loaded; `QInputDialog.getText` → `("88", True)`; `data_modified` spy.
- Steps: 1) `load_dataset(ds)`; 2) invoke `_edit_sector` for RNFL sector index 3 (label `N`); 3) read the wheel value; 4) re-parse `(3F93,1023)` JSON from the originating item; 5) check the `data_modified` spy.
- Expected: 3) sector 3 shows `88` — AC-032-6; 4) key `12_N` in the JSON payload of `(3F93,1023)` in the originating item is `88`, and the payload has been re-serialised — AC-032-9; 5) `data_modified` emitted once — AC-032-10, AC-022-3.
- Deviation: PASS. Notes: for AC-022-3 this case verifies the `data_modified` **signal** only. The
  title-bar bullet that the signal ultimately drives is asserted at integration level in
  `TC-EDIT-06`; the matrix cites both accordingly.

**TC-SPANEL-05 — `_edit_sector()`: `n/a` entry accepted, written as the marker**
- Level Widget · Priority P1 · Traces SRS-032 AC-032-7, SRS-020 AC-020-6
- Fixtures: `ds_topcon("rnfl")`; `QInputDialog.getText` → `("n/a", True)`.
- Steps: 1) `load_dataset(ds)`; 2) `_edit_sector` for sector 0; 3) read wheel value; 4) re-parse JSON.
- Expected: 3) sector 0 shows `n/a`; 4) key `12_S` in the payload is the string `"n/a"`, not a number — AC-032-7, AC-020-6.
- Deviation: PASS.

**TC-SPANEL-06 — `_edit_sector()`: invalid entry warns and does not write**
- Level Widget · Priority P1 · Traces SRS-032 AC-032-8
- Fixtures: `ds_topcon("rnfl")`; `QInputDialog.getText` → `("eight", True)`; `QMessageBox.warning` spy; `data_modified` spy.
- Steps: 1) `load_dataset(ds)`; 2) `_edit_sector` for sector 1; 3) inspect warning, wheel value, JSON payload, `data_modified`.
- Expected: 3) `QMessageBox.warning` shown with message `Please enter a number or n/a.`; wheel value unchanged; JSON payload unchanged; `data_modified` not emitted — AC-032-8.
- Deviation: PASS.

**TC-SPANEL-07 — `_edit_sector()`: cancel or empty text → no change**
- Level Widget · Priority P1 · Traces SRS-032 AC-032-5
- Fixtures: `ds_topcon("rnfl")`; two cases — `getText` → `("", False)` (cancel); `getText` → `("", True)` (empty accepted).
- Steps: 1) `load_dataset(ds)`; 2) `_edit_sector` for sector 2 in each case; 3) inspect wheel and JSON.
- Expected: 3) wheel value and JSON payload unchanged in both cases; `data_modified` not emitted — AC-032-5.
- Deviation: PASS.

**TC-SPANEL-08 — `_edit_sector()`: prompt title and pre-filled current value**
- Level Widget · Priority P2 · Traces SRS-032 AC-032-4
- Fixtures: `ds_topcon("rnfl")` with sector 4 value `72.5`, sector 5 `"n/a"`, sector 6 unset; capture the `QInputDialog.getText` args.
- Steps: 1) `load_dataset(ds)`; 2) `_edit_sector` for sectors 4, 5, 6; 3) inspect the captured title and default text.
- Expected: 3) title `Edit NI` (label of sector 4) etc.; default text `72.50` for sector 4 (2 dp), `n/a` for sector 5, empty for sector 6 — AC-032-4.
- Deviation: PASS.

**TC-SPANEL-09 — Wheel with no originating tag: silent no-op (D3 deviation 1)**
- Level Widget · Priority P0 · Traces SRS-032 Known deviation 1 · finding D3
- Fixtures: a `SectorPanel` whose wheel was populated with values but **no `item_idx` / `json_keys`
  recorded** (e.g. values set directly, or a detection result missing the originating tag);
  `getText` → `("77", True)`; `data_modified` spy; `QMessageBox` spy.
- Steps: 1) invoke `_edit_sector` for a sector; 2) inspect wheel value, `data_modified`, any dialog.
- Expected (baseline): 1) the wheel display updates to `77`; 2) no write-back, `data_modified` **not**
  emitted, **no** message shown — the user believes an edit was saved that was not.
- Deviation: **EXPECTED-FAIL (D3)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-032 Known deviation 1. *Target after fix:* the early return shows an explicit "this
  wheel is not backed by an editable tag" message and does **not** repaint the sector.
  `xfail(strict=True)`.

**TC-SPANEL-13 — Write-back failure shows a *Save Failed* warning naming the error (PASS split from TC-SPANEL-10)**
- Level Widget · Priority P0 · Traces SRS-032 AC-032-11
- Fixtures: `ds_topcon("rnfl")` loaded with a real originating tag; monkeypatch the JSON
  write / re-serialise step to raise a distinctive exception; `getText` → `("81", True)`;
  `QMessageBox.warning` spy.
- Steps: 1) `load_dataset(ds)`; 2) `_edit_sector` for sector 7; 3) inspect the `QMessageBox.warning`
  spy.
- Expected: 3) `QMessageBox.warning` is called exactly once, titled `Save Failed`, and its message
  text contains the raised exception's string — AC-032-11. (This dialog fires **today**; SRS-032
  Known deviation 2 is only about the *order* — the wheel is repainted before the write is
  attempted — not about the dialog being absent.)
- Deviation: PASS. Notes: Round 2 split — un-entangles AC-032-11's positive verification from the
  D3 ordering xfail (TC-SPANEL-10). When D3 is fixed and TC-SPANEL-10 flips, this case still holds.
  Round 3 (Round 2 finding 4) — `medical-correctness` tag removed: this case asserts an *error
  dialog appears*, not a wrong stored value, so its failure means a missing dialog, not a
  convincing wrong value. **P0 retained** — the D3 cluster / data-loss path already prevents its
  scheduling being deferred behind string checks.

**TC-SPANEL-10 — Write-back raises but the wheel was already repainted (D3 deviation 2, deviation only)**
- Level Widget · Priority P0 · medical-correctness · Traces SRS-032 Known deviation 2 · finding D3
- Fixtures: `ds_topcon("rnfl")`; monkeypatch the JSON write / re-serialise step to raise;
  `getText` → `("81", True)`.
- Steps: 1) `load_dataset(ds)`; 2) `_edit_sector` for sector 7; 3) inspect the wheel value and the
  JSON payload in the dataset.
- Expected (baseline): 3) the wheel already shows `81` while the `(3F93,1023)` JSON payload still
  holds the old value — display and dataset diverge, and the next save would write the old value.
- Deviation: **EXPECTED-FAIL (D3)**. Asserts no AC as satisfied today — the *Save Failed* dialog
  (AC-032-11) is verified positively by **TC-SPANEL-13**; this case locks in only the
  repaint-before-write ordering deviation. *Target after fix:* the write-back is attempted first
  and the sector is repainted only on success, so a failed write leaves the wheel showing the
  dataset's actual value. `xfail(strict=True)`.

**TC-SPANEL-11 — Payload type not round-tripped: `str` written into a `UN` element (S3)**
- Level Widget · Priority P0 · medical-correctness · Traces SRS-032 Known deviation 3 · finding S3
- Fixtures: `ds_topcon("un_vr")` — `(3F93,1023)` read with VR `UN`, value is `bytes`; `getText` → `("80", True)`.
- Steps: 1) `load_dataset(ds)`; 2) `_edit_sector` for a sector; 3) inspect the element's post-edit `.value` type; 4) attempt `save_as` to a temp path and observe.
- Expected (baseline): 3) `(3F93,1023).value` is now a `str` (`json.dumps(...)`), regardless of the
  original `bytes`/`UN`; 4) `save_as` is liable to raise at encode time (contributes to the D2
  original-file-destruction path).
- Deviation: **EXPECTED-FAIL (S3)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-032 Known deviation 3. *Target after fix:* the read captures
  `was_bytes = isinstance(raw, bytes)` and the write does `payload.encode()` when it was, so the
  element keeps its original type and `save_as` succeeds. `xfail(strict=True)`.
- Priority note: **P0 (Round 2)** — bumped from P1. The `str`→`UN` write is a named trigger of the
  D2 original-file-destruction path (`save_as` raising mid-write); treated as a data-loss path.

**TC-SPANEL-12 — Wheel total is not recomputed when a sector is edited**
- Level Widget · Priority P2 · Traces SRS-032 Traceability note
- Fixtures: `ds_topcon("rnfl")` with `Total=900`.
- Steps: 1) `load_dataset(ds)`; 2) edit one sector to a very different value; 3) read the caption total.
- Expected: 3) caption still shows `Total: 900 µm` — the total is not recomputed from the edited sectors.
- Deviation: PASS (documented behaviour lock-in — this is intended, not a bug; recorded so a future
  "auto-recompute total" change is a deliberate spec change).

---

## 3.9 `DicomViewerApp` — file opening (Integration)

Headless `QApplication`; full main window; `QFileDialog` / `QMessageBox` / `QInputDialog` static
methods monkeypatched; isolated `QSettings` scope. Temp files via `tmp_path`.

**TC-OPEN-01 — Open via dialog invokes `load_file` with the chosen path**
- Level Integration · Priority P2 · Traces [SRS-001](requirements/SRS-001-open-file-via-dialog.md) AC-001-1, AC-001-2, AC-001-4
- Fixtures: a synthetic DICOM written to `tmp_path/a.dcm`; `qfd(monkeypatch, str(tmp_path/"a.dcm"))`; spy on `load_file`.
- Steps: 1) trigger the File → Open action; 2) trigger the Open toolbar button.
- Expected: 1) `load_file` called once with the chosen path; the file becomes current — AC-001-1, AC-001-4; 2) the toolbar button opens the same dialog and produces the same result — AC-001-2.
- Deviation: PASS.

**TC-OPEN-02 — Open dialog cancelled: nothing changes**
- Level Integration · Priority P2 · Traces SRS-001 AC-001-5
- Fixtures: a file already loaded; `qfd(monkeypatch, "")` (empty return = cancel).
- Steps: 1) trigger File → Open.
- Expected: 1) `load_file` not called; current file, tag tree and image unchanged — AC-001-5.
- Deviation: PASS.

**TC-OPEN-03 — Open dialog title and filters**
- Level Integration · Priority P2 · Traces SRS-001 AC-001-1, AC-001-3
- Fixtures: monkeypatch `QFileDialog.getOpenFileName` to capture its `caption` and `filter` args.
- Steps: 1) trigger File → Open.
- Expected: 1) caption `Open DICOM File`; filter string contains a `DICOM Files` entry matching `*.dcm *.DCM *.dicom *.DICOM` and an `All Files` entry matching `*` — AC-001-1, AC-001-3.
- Deviation: PASS.

**TC-OPEN-04 — Drag-and-drop: first local file loaded, extras ignored**
- Level Integration · Priority P2 · Traces [SRS-002](requirements/SRS-002-open-file-by-drag-and-drop.md) AC-002-3, AC-002-4
- Fixtures: two synthetic files `a.dcm`, `b.dcm`; a `QDropEvent` carrying `[QUrl.fromLocalFile(a), QUrl.fromLocalFile(b)]`.
- Steps: 1) call `dropEvent(event)`.
- Expected: 1) `a.dcm` loaded, `b.dcm` ignored, no error — AC-002-3, AC-002-4.
- Deviation: PASS.

**TC-OPEN-05 — `dragEnterEvent`: acceptance policy**
- Level Integration · Priority P2 · Traces SRS-002 AC-002-1, AC-002-2
- Fixtures: three `QDragEnterEvent`s — one local-file URL list; one with no URLs; one whose first URL is `http://example/x`.
- Steps: 1) call `dragEnterEvent(event)` for each; 2) read `event.isAccepted()`.
- Expected: 1) accepted for the local-file list — AC-002-1; not accepted for the no-URL and non-local cases — AC-002-2.
- Deviation: PASS.

**TC-OPEN-06 — `load_file` on a non-existent path: "File Not Found", state intact, not recorded**
- Level Integration · Priority P1 · Traces [SRS-007](requirements/SRS-007-report-unreadable-files.md) AC-007-1, AC-007-3, AC-007-4, AC-007-5
- Fixtures: a file already loaded; `QMessageBox.warning` spy; path `tmp_path/"missing.dcm"` (absent).
- Steps: 1) `app.load_file(str(tmp_path/"missing.dcm"))`; 2) inspect the warning, current dataset, tag tree, recent list, `_modified`.
- Expected: 1) `QMessageBox.warning` titled `File Not Found` containing the **resolved absolute** form of the path — AC-007-1; 2) previously loaded file still displayed; dataset/tree/image/`_modified` unchanged — AC-007-3, AC-007-5; path **not** added to recent files — AC-007-4.
- Deviation: PASS.

**TC-OPEN-07 — `load_file` where `dcmread` raises: "Error Reading File", state intact**
- Level Integration · Priority P1 · Traces SRS-007 AC-007-2, AC-007-3, AC-007-4, AC-007-5
- Fixtures: a file already loaded; a target file that exists but is not readable as DICOM even with `force=True` (or monkeypatch `pydicom.dcmread` to raise); `QMessageBox.critical` spy.
- Steps: 1) `app.load_file(bad_path)`; 2) inspect the dialog and state.
- Expected: 1) `QMessageBox.critical` titled `Error Reading File` containing the underlying exception text — AC-007-2; 2) prior file still displayed; dataset/tree/image/`_modified` unchanged — AC-007-3, AC-007-5; not added to recent — AC-007-4.
- Deviation: PASS.

**TC-OPEN-08 — Lenient read: Part 10 file with preamble + `DICM` loads**
- Level Integration · Priority P2 · Traces [SRS-006](requirements/SRS-006-lenient-dicom-reading.md) AC-006-1
- Fixtures: `ds_min()` written with `write_like_original=False` (128-byte preamble + `DICM`).
- Steps: 1) `app.load_file(path)`; 2) inspect the tag tree.
- Expected: 2) file loads, its tags are displayed — AC-006-1.
- Deviation: PASS.

**TC-OPEN-09 — Lenient read: raw dataset, no preamble, no file-meta group**
- Level Integration · Priority P1 · Traces SRS-006 AC-006-2, AC-006-4
- Fixtures: `ds_malformed("no_preamble")` — dataset bytes written with no preamble and no `file_meta`.
- Steps: 1) `app.load_file(path)`; 2) inspect the tag tree.
- Expected: 1) loads via `dcmread(path, force=True)`; no exception raised for the missing preamble — AC-006-4; 2) decodable tags displayed — AC-006-2.
- Deviation: PASS.

**TC-OPEN-10 — Lenient read: incomplete file-meta group**
- Level Integration · Priority P2 · Traces SRS-006 AC-006-3
- Fixtures: a file whose meta group is present but truncated (missing `TransferSyntaxUID`).
- Steps: 1) `app.load_file(path)`; 2) inspect the tree.
- Expected: 2) file loads; elements that can be decoded are displayed — AC-006-3.
- Deviation: PASS.

**TC-OPEN-11 — Successful load updates title, status bar, tree, panels, tab consistently**
- Level Integration · Priority P1 · Traces SRS-010, [SRS-016](requirements/SRS-016-report-file-identity-in-status-bar.md) AC-016-1, AC-016-2, AC-016-3, [SRS-022](requirements/SRS-022-indicate-unsaved-modifications.md) AC-022-1, AC-022-6, SRS-033
- Fixtures: `ds_flat_multivr()` with a known top-level element count `K` (plus a `file_meta` group that must be excluded), written to `tmp_path/study.dcm` of known byte size `S`.
- Steps: 1) `app.load_file(path)`; 2) read the window title; 3) read the status bar; 4) inspect tree / image panel / sector panel / current tab.
- Expected: 2) title `study.dcm — DICOM Viewer`, em dash, no bullet — AC-022-1; 3) status bar reads `<abs-path>   |   <S with thousands separators> bytes   |   <K> top-level tags`, where `K` excludes `(0002,xxxx)` and excludes nested elements — AC-016-1, AC-016-2, AC-016-3; 4) tree populated, image panel rendered/attempted, sector panel loaded, tab chosen per SRS-033; `_modified` is `False` — AC-022-6.
- Deviation: PASS.

**TC-OPEN-12 — Recent files: successful load prepends the absolute path**
- Level Integration · Priority P2 · Traces [SRS-005](requirements/SRS-005-recent-files-list.md) AC-005-1
- Fixtures: isolated `QSettings`; a synthetic file.
- Steps: 1) `app.load_file(path)`; 2) read `_get_recent()`.
- Expected: 2) first entry is the absolute path of the loaded file — AC-005-1.
- Deviation: PASS.

**TC-OPEN-13 — Recent files: save prepends the path**
- Level Integration · Priority P2 · Traces SRS-005 AC-005-2
- Fixtures: a loaded, modified dataset; `qfd` for Save As returning `tmp_path/out.dcm`.
- Steps: 1) trigger Save As; 2) read `_get_recent()`.
- Expected: 2) first entry is `tmp_path/out.dcm` — AC-005-2.
- Deviation: PASS.

**TC-OPEN-14 — Recent files: re-opening an entry moves it to front, no duplicate**
- Level Integration · Priority P2 · Traces SRS-005 AC-005-3
- Fixtures: three files loaded in order A, B, C (recent = [C, B, A]).
- Steps: 1) `app.load_file(A)`; 2) read `_get_recent()`.
- Expected: 2) `[A, C, B]` — A moved to front, list length still 3, no duplicate A — AC-005-3.
- Deviation: PASS.

**TC-OPEN-15 — Recent files: capped at 10**
- Level Integration · Priority P2 · Traces SRS-005 AC-005-4
- Fixtures: 11 synthetic files.
- Steps: 1) load all 11 in sequence; 2) read `_get_recent()`.
- Expected: 2) length 10; the first-loaded file has been dropped; most-recent first — AC-005-4.
- Deviation: PASS.

**TC-OPEN-16 — Recent files: stale entries pruned on next add**
- Level Integration · Priority P2 · Traces SRS-005 AC-005-5
- Fixtures: files A, B loaded (recent = [B, A]); delete A from disk; load C.
- Steps: 1) after loading C, read `_get_recent()`; 2) separately, before loading C, open the Recent menu.
- Expected: 1) `[C, B]` — A pruned because its file no longer exists — AC-005-5; 2) before the prune, A is still shown in the menu and activating it triggers the SRS-007 "File Not Found" path — AC-005-5.
- Deviation: PASS.

**TC-OPEN-17 — Recent menu: empty-state placeholder**
- Level Integration · Priority P2 · Traces SRS-005 AC-005-8
- Fixtures: isolated `QSettings` with no `recent_files` key.
- Steps: 1) build/open the Open Recent submenu.
- Expected: 1) exactly one item, disabled, reading `(No recent files)` — AC-005-8.
- Deviation: PASS.

**TC-OPEN-18 — Recent menu: base name shown, full path as tooltip**
- Level Integration · Priority P2 · Traces SRS-005 AC-005-6
- Fixtures: recent list holding `/some/deep/dir/scan001.dcm`.
- Steps: 1) build the submenu; 2) read the action text and tooltip.
- Expected: 2) text is `scan001.dcm`; tooltip is the full absolute path — AC-005-6.
- Deviation: PASS.

**TC-OPEN-19 — Recent menu: activating an entry loads it**
- Level Integration · Priority P2 · Traces SRS-005 AC-005-7
- Fixtures: recent list holding a valid synthetic file path; spy on `load_file`.
- Steps: 1) build the submenu; 2) trigger the entry's action.
- Expected: 2) `load_file` called with that path — AC-005-7.
- Deviation: PASS.

**TC-OPEN-20 — Recent menu: "Clear Recent Files" empties and persists**
- Level Integration · Priority P2 · Traces SRS-005 AC-005-9
- Fixtures: recent list with 3 entries; isolated `QSettings`.
- Steps: 1) trigger File → Clear Recent Files; 2) read `_get_recent()`; 3) re-read the `QSettings` key directly; 4) rebuild the submenu.
- Expected: 2) empty; 3) persisted as empty; 4) submenu shows `(No recent files)` — AC-005-9.
- Deviation: PASS.

**TC-OPEN-21 — Recent files restored on next launch**
- Level Integration/E2E · Priority P2 · Traces SRS-005 AC-005-10
- Fixtures: isolated `QSettings` scope shared across two `DicomViewerApp` instances.
- Steps: 1) construct app 1, load files A then B; 2) destroy app 1; 3) construct app 2 against the same scope; 4) read `_get_recent()`.
- Expected: 4) `[B, A]` — the list survived — AC-005-10.
- Deviation: PASS. Notes: see TC-E2E-07.

**TC-OPEN-22 — macOS `FileOpen` event loads the file into the existing window**
- Level Integration · Priority P2 · Traces [SRS-004](requirements/SRS-004-open-file-from-os-request.md) AC-004-2
- Fixtures: `DicomApplication` + a window already set; synthesise a `QFileOpenEvent` for a synthetic file.
- Steps: 1) spy on `QMainWindow.raise_` / `activateWindow` (wrap them on the window instance);
  2) deliver the event via `DicomApplication.event(evt)`; 3) inspect the loaded file and the spies.
- Expected: 2/3) `load_file` invoked with the event's path; file loads into the existing window —
  AC-004-2; the window's `raise_` (and, where the handler calls it, `activateWindow`) was invoked
  — asserted via the **call spies**, since actual raised/focused window state is not observable
  under `QT_QPA_PLATFORM=offscreen`.
- Deviation: PASS. Notes: Round 2 — the raise/focus half is verified by spying on the calls, not by
  reading window state. Platform-conditional — see TEST_PLAN §6; on non-macOS the event class may
  still be delivered synthetically to exercise the handler.

**TC-OPEN-23 — `FileOpen` event before a window exists is a harmless no-op**
- Level Integration · Priority P2 · Traces SRS-004 AC-004-3
- Fixtures: `DicomApplication` with no window set.
- Steps: 1) deliver a `QFileOpenEvent`.
- Expected: 1) no exception; nothing loaded — AC-004-3.
- Deviation: PASS.

**TC-OPEN-24 — Non-macOS: the OS-open path is inert, not errored**
- Level Integration · Priority P2 · Traces SRS-004 AC-004-3, SRS-037 AC-037-8
- Fixtures: run on a non-darwin platform.
- Steps: 1) exercise `DicomApplication.event` with a non-file event; 2) confirm the file-open branch simply does not fire.
- Expected: 1) handler returns control to the base `event()`; no crash — AC-004-3.
- Deviation: PASS. Notes: platform-conditional assertion per TEST_PLAN §6.

**TC-OPEN-25 — macOS bundle declares document types (static inspection)**
- Level Unit (static data assertion) · Priority P2 · Traces SRS-004 AC-004-4
- Fixtures: none — no `QApplication`, no app instance. Parse the `PLIST` dict literal in `setup.py`
  (read-only; no build run) with `ast.literal_eval` / attribute access on the imported module
  constant.
- Steps: 1) read `setup.py`'s `PLIST` / `CFBundleDocumentTypes` structure; 2) inspect extensions and MIME type.
- Expected: 2) `CFBundleDocumentTypes` covers `dcm`, `DCM`, `dicom`, `DICOM` and declares the `application/dicom` MIME type — AC-004-4.
- Deviation: PASS. Notes: **Round 2 relabel — Unit/static, not Integration** (it needs neither Qt
  nor the app). Per the Round 2 ruling this is the **single permitted packaging-data check**,
  allowed only because AC-004-4 explicitly names the bundle document-type declaration; TEST_PLAN §8
  keeps build/packaging *execution* out of scope.

**TC-OPEN-26 — Command-line first argument: conforming behaviour (see also TC-E2E-10)**
- Level E2E · Priority P1 · Traces [SRS-003](requirements/SRS-003-open-file-from-command-line.md) AC-003-1, AC-003-2, AC-003-3, AC-003-5
- Fixtures: subprocess launch of `python main.py <arg>` with `QT_QPA_PLATFORM=offscreen` **and**
  `DICOMVIEWER_SELFTEST=1` (Round 2 ruling — the env-var self-test seam: `main()` calls
  `window.show()` then `QTimer.singleShot(0, app.quit)` when the var is set, so the subprocess
  reports title / tree placeholder and exits without a hung event loop). No `--selftest` CLI flag.
- Steps: 1) launch with a valid file path; 2) launch with no arguments; 3) launch with two paths.
- Expected: 1) window shown with the file loaded, title reflects it — AC-003-1; 2) window shown
  with tree placeholder `Open a DICOM file to view its tags` — AC-003-2; the window is shown
  before the load is attempted and the event loop starts only after the load returns — AC-003-3;
  3) the second path is ignored — AC-003-5.
- Deviation: PASS. Notes: Round 2 — the non-path-token deviation moved out to **TC-OPEN-27** so
  this case no longer entangles a passing AC with a strict-xfail step. Intentional duplicate of
  **TC-E2E-10** (kept deliberately — do not dedupe).

**TC-OPEN-27 — Command-line first argument: non-path token pops a dialog at startup (Q7, deviation only)**
- Level E2E · Priority P1 · Traces SRS-003 Known deviation · finding Q7
- Fixtures: subprocess launch of `python main.py -psn_0_123` (a bogus non-path token) with
  `QT_QPA_PLATFORM=offscreen` and `DICOMVIEWER_SELFTEST=1`; capture stderr / a dialog-spy hook.
- Steps: 1) launch with the non-path token as the sole argument; 2) observe whether a `File Not
  Found` dialog / warning is raised during startup.
- Expected (baseline): 1) the token is passed straight to `load_file`, which pops a `File Not
  Found` warning at startup before the window is usable.
- Deviation: **EXPECTED-FAIL (Q7)**, `xfail(strict=True)`. Asserts no AC as satisfied today — pure
  known-bad baseline citing SRS-003 Known deviation. *Target after fix:* a non-path first argument
  is ignored (guard the first `sys.argv` entry with `os.path.isfile`); the app opens to the empty
  placeholder state with no dialog.
- Notes: Round 2 — split out of TC-OPEN-26 (was "step 4 only").

**TC-OPEN-28 — `load_file` on a path that exists but is a directory: "File Not Found", state intact**
- Level Integration · Priority P1 · Traces SRS-007 AC-007-1, AC-007-3, AC-007-4, AC-007-5
- Fixtures: a file already loaded; `QMessageBox.warning` spy; a real directory path (`tmp_path/"adir"`)
  passed to `load_file`.
- Steps: 1) `app.load_file(str(tmp_path/"adir"))`; 2) inspect the warning, current dataset, tree, recent list, `_modified`.
- Expected: 1) `QMessageBox.warning` titled `File Not Found` — AC-007-1 requires "not an existing
  *regular* file", so a directory is rejected the same way an absent path is; 2) the previously
  loaded file is still displayed; dataset / tree / image / `_modified` unchanged — AC-007-3,
  AC-007-5; the directory path is **not** added to recent files — AC-007-4.
- Deviation: PASS. Notes: Round 2 — Round 1 covered only the absent-path case (TC-OPEN-06). Source
  confirmed: `load_file` guards with `if not os.path.isfile(path)` (`main.py:1549-1552`) after
  `Path(path).resolve()`, so a directory takes the same `File Not Found` branch; the dialog text is
  `Could not find:\n<resolved path>`.

---

## 3.10 `DicomViewerApp` — folder browsing (Integration)

**TC-FOLDER-01 — `_scan_folder()` inclusion / exclusion over a mixed directory**
- Level Integration · Priority P2 · Traces SRS-008 AC-008-1, AC-008-2, AC-008-3, AC-008-4
- Fixtures: `tmp_path` containing `a.dcm`, `b.DICOM`, `c` (no extension), `.hidden.dcm`, `notes.txt`, and a subdirectory `sub/`.
- Steps: 1) `app.load_file(tmp_path/"a.dcm")`; 2) read the scanned sibling list.
- Expected: 2) list contains `a.dcm`, `b.DICOM`, `c`; excludes `.hidden.dcm` (dotfile), `notes.txt` (unrelated extension), `sub/` (directory) — AC-008-1, AC-008-2, AC-008-3, AC-008-4.
- Deviation: PASS.

**TC-FOLDER-02 — `_scan_folder()` natural sort order**
- Level Integration · Priority P2 · Traces SRS-008 AC-008-6
- Fixtures: `tmp_path` with `file1.dcm`, `file2.dcm`, `file10.dcm`, `file20.dcm`.
- Steps: 1) load `file1.dcm`; 2) read the sibling list order.
- Expected: 2) `[file1, file2, file10, file20]` — AC-008-6.
- Deviation: PASS.

**TC-FOLDER-03 — The open file is always in the list, even with an excluded extension**
- Level Integration · Priority P2 · Traces SRS-008 AC-008-5
- Fixtures: `tmp_path` with `report.pdf.dcmref` (an extension `_is_browsable` rejects) plus two `.dcm` files.
- Steps: 1) `app.load_file(tmp_path/"report.pdf.dcmref")`; 2) read the sibling list.
- Expected: 2) `report.pdf.dcmref` is present in the list alongside the two `.dcm` files — AC-008-5.
- Deviation: PASS.

**TC-FOLDER-04 — Unlistable folder degrades to a single-file list, nav disabled**
- Level Integration · Priority P2 · Traces SRS-008 AC-008-11
- Fixtures: load a file, then monkeypatch `os.listdir` to raise `PermissionError` for its folder (or remove the folder after the path is resolved).
- Steps: 1) trigger `_scan_folder`; 2) read the list and the nav-control enabled state.
- Expected: 2) list holds only the open file; previous/next controls disabled — AC-008-11.
- Deviation: PASS.

**TC-FOLDER-05 — Position indicator text `n / N`, 1-based**
- Level Integration · Priority P2 · Traces SRS-008 AC-008-7
- Fixtures: folder of 3 files; open file 2.
- Steps: 1) read the toolbar position indicator.
- Expected: 1) `2 / 3` — AC-008-7.
- Deviation: PASS.

**TC-FOLDER-06 — Prev/next enable state at the ends of the list**
- Level Integration · Priority P2 · Traces SRS-008 AC-008-8
- Fixtures: folder of 3 files.
- Steps: 1) open file 1, read prev/next enabled; 2) open file 3, read prev/next enabled.
- Expected: 1) prev disabled, next enabled; 2) prev enabled, next disabled — AC-008-8.
- Deviation: PASS.

**TC-FOLDER-07 — Activating prev/next loads the adjacent file and updates the indicator**
- Level Integration · Priority P2 · Traces SRS-008 AC-008-9
- Fixtures: folder of 3 files; open file 2; no unsaved edits.
- Steps: 1) trigger next; 2) read current file + indicator; 3) trigger prev twice.
- Expected: 1/2) file 3 loaded, indicator `3 / 3`; 3) back to file 1, indicator `1 / 3` — AC-008-9.
- Deviation: PASS.

**TC-FOLDER-08 — Alt+Left / Alt+Right are bound to prev / next**
- Level Integration · Priority P2 · Traces SRS-008 AC-008-10, [SRS-038](requirements/SRS-038-keyboard-shortcuts.md) AC-038-7
- Steps: 1) inspect the prev/next `QAction` shortcut sequences.
- Expected: 1) prev = `Alt+Left`, next = `Alt+Right` — AC-008-10, AC-038-7.
- Deviation: PASS. Notes: assert via the action objects, not physical key simulation (TEST_PLAN §6).
  **Intentional duplicate** of TC-SHELL-08 (same shortcut asserted at shell level) — keep both, do
  not dedupe.

**TC-FOLDER-09 — Folder list goes stale after Save As to a different directory**
- Level Integration · Priority P1 · Traces SRS-008 Limitation, [SRS-035](requirements/SRS-035-save-dataset-to-new-location.md)
- Fixtures: folder `dirA` of 3 files; open file 2; `qfd` for Save As returns `dirB/renamed.dcm`.
- Steps: 1) trigger Save As to `dirB`; 2) read the sibling list, the position indicator, and the prev/next targets.
- Expected (baseline): 2) `current_file` is now in `dirB` but the sibling list, indicator (`2 / 3`)
  and prev/next targets still point into `dirA` — the list is only rebuilt on `load_file`.
- Deviation: **EXPECTED-FAIL (SRS-008 known deviation)**. Asserts no AC as satisfied today — pure
  known-bad baseline citing the SRS-008 limitation (Save As success itself is covered positively by
  TC-SAVE-12). *Target after fix:* Save As rescans the new containing folder (or the
  indicator/targets are invalidated). `xfail(strict=True)`.

**TC-FOLDER-10 — `_confirm_discard_if_modified()`: Save branch**
- Level Integration · Priority P0 · Traces [SRS-009](requirements/SRS-009-protect-unsaved-edits-on-switch.md) AC-009-2, AC-009-5
- Fixtures: a loaded, modified dataset; `qmb(monkeypatch, QMessageBox.Save)`; spy on `save_file`.
- Steps: 1) call `_confirm_discard_if_modified()`; 2) inspect the return value and whether `save_file` ran.
- Expected: 1) the `Unsaved Changes` question is shown with Save/Discard/Cancel, Save default — AC-009-2; `save_file` invoked; returns "proceed" — AC-009-5.
- Deviation: PASS.

**TC-FOLDER-11 — `_confirm_discard_if_modified()`: Discard branch**
- Level Integration · Priority P0 · Traces SRS-009 AC-009-4
- Fixtures: loaded, modified dataset; `qmb(monkeypatch, QMessageBox.Discard)`.
- Steps: 1) call `_confirm_discard_if_modified()`.
- Expected: 1) returns "proceed"; `save_file` not called; caller will replace the dataset and the edits are lost — AC-009-4.
- Deviation: PASS.

**TC-FOLDER-12 — `_confirm_discard_if_modified()`: Cancel branch**
- Level Integration · Priority P0 · Traces SRS-009 AC-009-3
- Fixtures: loaded, modified dataset; `qmb(monkeypatch, QMessageBox.Cancel)`.
- Steps: 1) call `_confirm_discard_if_modified()`; 2) inspect state.
- Expected: 1) returns "abort"; 2) current file, edits and the modification indicator all remain — AC-009-3.
- Deviation: PASS.

**TC-FOLDER-13 — No modifications: proceeds immediately, no prompt**
- Level Integration · Priority P1 · Traces SRS-009 AC-009-1
- Fixtures: a loaded, unmodified dataset; `QMessageBox.question` spy.
- Steps: 1) call `_confirm_discard_if_modified()`.
- Expected: 1) returns "proceed"; `QMessageBox.question` never called — AC-009-1.
- Deviation: PASS.

**TC-FOLDER-14 — Save chosen but the write fails / is cancelled: switch is abandoned**
- Level Integration · Priority P0 · Traces SRS-009 AC-009-6
- Fixtures: loaded, modified dataset; `qmb(monkeypatch, QMessageBox.Save)`; `save_file` monkeypatched to report failure (or Save As cancelled).
- Steps: 1) call `_confirm_discard_if_modified()`; 2) inspect the return and state.
- Expected: 1) returns "abort"; 2) the edited dataset stays loaded, modification indicator still set — AC-009-6.
- Deviation: PASS.

**TC-FOLDER-15 — "Unsaved Changes" dialog contents**
- Level Integration · Priority P1 · Traces SRS-009 AC-009-2
- Fixtures: capture the `QMessageBox.question` call arguments.
- Steps: 1) trigger the guard with a modified dataset.
- Expected: 1) title `Unsaved Changes`; buttons Save, Discard, Cancel; default button is Save — AC-009-2.
- Deviation: PASS.

**TC-FOLDER-16 — Unsaved-edit guard across all six switch/shutdown paths (parametrised)**
- Level Integration · Priority P0 · Traces SRS-009 Known deviation, AC-009-2..6 · finding D1
- Fixtures: a loaded, modified dataset; `_confirm_discard_if_modified` replaced by a spy that
  records whether it was called and returns "abort". Parametrise over the six paths:
  (a) File → Open dialog, (b) Open Recent entry, (c) drag-and-drop, (d) macOS `FileOpen` event,
  (e) folder previous/next, (f) window close (`closeEvent`).
- Steps: 1) trigger each path with the modified dataset loaded; 2) record whether the guard was consulted and whether the dataset was replaced / the window closed.
- Expected (baseline): only path (e) consults the guard; (a)–(d) call `load_file` directly and
  discard the edits with no prompt; (f) `closeEvent` never checks `_modified` and the window
  closes, losing the edits.
- Deviation: **EXPECTED-FAIL (D1)** for paths (a), (b), (c), (d), (f); **PASS** for (e).
  *Target after fix:* the guard is enforced at the `load_file` entry point and in a `closeEvent`
  override that calls `event.ignore()` when the guard returns "abort" — all six paths then prompt.
  Write as `xfail(strict=True)` on the five failing params so the fix flips each to a real pass.

---

## 3.11 `DicomViewerApp` — tag editing integration (Integration)

`_on_edit_requested` driven through the real signal chain with `TagEditDialog` monkeypatched to
return a fixed `get_result_value()` (or exercised headlessly without `.exec()`).

**TC-EDIT-01 — Double-click → dialog → OK: row value refreshed, modified set, title bullet appears**
- Level Integration · Priority P1 · Traces SRS-017 AC-017-6, AC-017-7, SRS-022 AC-022-2
- Fixtures: `ds_flat_multivr()` loaded; edit a `DS` element (`(0018,1050)` Slice Thickness) to `2.5`.
- Steps: 1) double-click the row; 2) accept the dialog with `2.5`; 3) read the row's Value column; 4) read `app._modified`; 5) read the window title.
- Expected: 3) Value column shows `2.5` (re-formatted per SRS-011) — AC-017-6; 4) `_modified` is `True` — AC-017-7; 5) title is `• <filename> — DICOM Viewer` (U+2022 + space prefix) — AC-022-2.
- Deviation: PASS.

**TC-EDIT-02 — SQ edit: children rebuilt from the new sequence, row left expanded, count refreshed**
- Level Integration · Priority P1 · Traces SRS-021 AC-021-7, AC-021-8, SRS-017 AC-017-9
- Fixtures: dataset with an SQ of 1 item loaded; edit returns a `Sequence` of 3 items.
- Steps: 1) trigger the SQ edit; 2) read the row's Value column; 3) read its child rows; 4) read `isExpanded()`.
- Expected: 2) Value shows `[Sequence: 3 items]` — AC-021-7; 3) exactly 3 `Item i` child rows rebuilt from the new sequence, old children discarded — AC-021-8, AC-017-9; 4) the row is expanded — AC-021-8.
- Deviation: PASS.

**TC-EDIT-03 — Cancelled edit changes nothing**
- Level Integration · Priority P1 · Traces SRS-017 AC-017-5
- Fixtures: `ds_flat_multivr()` loaded; `TagEditDialog` returns `get_result_value() == None`.
- Steps: 1) trigger an edit and cancel; 2) inspect the element, the row, `_modified`, the title.
- Expected: 2) element value unchanged, row Value unchanged, `_modified` still `False`, title has no bullet — AC-017-5.
- Deviation: PASS.

**TC-EDIT-04 — Editing while a tag filter is active does not re-apply the filter**
- Level Integration · Priority P1 · Traces SRS-014 Limitation, SRS-017 Limitation
- Fixtures: dataset loaded; apply `filter("PatientName")`; then edit an SQ element (adds child rows) and edit a visible element to a value that no longer matches the filter.
- Steps: 1) with the filter active, perform both edits; 2) inspect row visibility.
- Expected (baseline): 1) rows created by the SQ edit are visible even though they do not match the
  active filter; the edited value is not re-tested against the filter, so a now-non-matching row
  stays visible.
- Deviation: **EXPECTED-FAIL (SRS-014 / SRS-017 known gap)**. Asserts no AC as satisfied today —
  pure known-bad baseline citing the SRS-014 / SRS-017 limitation. *Target after fix:* the active
  filter is re-applied after every edit. `xfail(strict=True)`.

**TC-EDIT-05 — Title-bar exact string across load / edit / save / failed save**
- Level Integration · Priority P1 · Traces SRS-022 AC-022-1, AC-022-2, AC-022-4, AC-022-5, [SRS-034](requirements/SRS-034-save-dataset-to-original-file.md) AC-034-4, AC-034-8
- Fixtures: a file `scan.dcm` loaded; `_write_dataset` monkeypatchable to force a failure in the last step.
- Steps: 1) read title after load; 2) make a tag edit, read title; 3) save successfully, read title; 4) make another edit, force the save to fail, read title.
- Expected: 1) exactly `scan.dcm — DICOM Viewer` — literal em dash U+2014, no bullet — AC-022-1; 2) exactly `• scan.dcm — DICOM Viewer` — literal bullet U+2022 followed by one space — AC-022-2; 3) back to `scan.dcm — DICOM Viewer` — AC-022-4, AC-034-4; 4) bullet remains: `• scan.dcm — DICOM Viewer` — AC-022-5, AC-034-8. Assert the actual code points, not ASCII approximations.
- Deviation: PASS.

**TC-EDIT-06 — A saved sector value change sets the same bullet marker**
- Level Integration · Priority P1 · Traces SRS-022 AC-022-3
- Fixtures: `ds_topcon("rnfl")` loaded; a successful sector edit via `SectorPanel._edit_sector` (with a real originating tag).
- Steps: 1) perform the sector edit; 2) read the window title.
- Expected: 2) `• <filename> — DICOM Viewer` — the `SectorPanel.data_modified` signal drove `_mark_modified` — AC-022-3.
- Deviation: PASS. Notes: depends on the D3 fix for the write-back to actually run; with the
  current code this passes only when an originating tag is present (see TC-SPANEL-09).

**TC-EDIT-07 — Before any file is loaded the title is bare**
- Level Integration · Priority P2 · Traces SRS-022 AC-022-7
- Steps: 1) construct the app, load nothing; 2) read the title.
- Expected: 2) exactly `DICOM Viewer` — AC-022-7.
- Deviation: PASS.

**TC-EDIT-08 — Loading a different file resets modification state**
- Level Integration · Priority P2 · Traces SRS-022 AC-022-6
- Fixtures: file A loaded and edited (`_modified == True`); then `load_file(B)` (no unsaved-guard
  interference — use an unmodified state or the D1-fixed guard returning "discard").
- Steps: 1) load B; 2) read `_modified` and the title.
- Expected: 2) `_modified` is `False`; title `B — DICOM Viewer` with no bullet — AC-022-6.
- Deviation: PASS.

---

## 3.12 `DicomViewerApp` — saving (Integration)

Temp files via `tmp_path`; written files re-read with a fresh `pydicom.dcmread`. `qfd` for the
save dialogs; `QMessageBox.critical` spy.

**TC-SAVE-01 — `save_file()` with no current path falls through to Save As**
- Level Integration · Priority P2 · Traces SRS-034 AC-034-9
- Fixtures: a dataset present in memory with `current_file is None` (e.g. constructed, not loaded from disk); `qfd` for Save As returns `tmp_path/new.dcm`.
- Steps: 1) call `save_file()`.
- Expected: 1) the Save As dialog is invoked; the dataset is written to `tmp_path/new.dcm`; `current_file` becomes that path — AC-034-9.
- Deviation: PASS.

**TC-SAVE-02 — `save_file()` with no dataset loaded does nothing**
- Level Integration · Priority P2 · Traces SRS-034 AC-034-10
- Fixtures: freshly constructed app, nothing loaded.
- Steps: 1) call `save_file()`.
- Expected: 1) no dialog, no write, no exception — AC-034-10.
- Deviation: PASS.

**TC-SAVE-03 — Save action disabled until a file is loaded**
- Level Integration · Priority P2 · Traces SRS-034 AC-034-2, [SRS-035](requirements/SRS-035-save-dataset-to-new-location.md) AC-035-4
- Steps: 1) construct app; 2) read `save_action.isEnabled()` and `save_as_action.isEnabled()`; 3) load a file; 4) read again.
- Expected: 2) both disabled; 4) both enabled — AC-034-2, AC-035-4.
- Deviation: PASS.

**TC-SAVE-04 — Save is offered on an unmodified file (Q7)**
- Level Integration · Priority P2 · Traces SRS-034 Known deviation 2 · finding Q7
- Fixtures: a file loaded, never edited; spy on `_write_dataset`.
- Steps: 1) read `save_action.isEnabled()`; 2) trigger Save.
- Expected (baseline): 1) enabled even though nothing changed; 2) `_write_dataset` runs and rewrites the original file for no reason.
- Deviation: **EXPECTED-FAIL (Q7)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-034 Known deviation 2 (Save *working* on a loaded file is AC-034-1, covered positively
  by TC-SAVE-05). *Target after fix:* `save_action` is gated on `_modified`; Save on an untouched
  file is a no-op (or the action is disabled). `xfail(strict=True)`.

**TC-SAVE-05 — `save_file()` to an existing path persists both tag-dialog and sector-wheel edits**
- Level Integration · Priority P1 · Traces SRS-034 AC-034-1, AC-034-3
- Fixtures: `ds_topcon("rnfl")` written to `tmp_path/in.dcm`, loaded; make one tag edit (a `PN` element) and one sector edit (RNFL sector 3 → `88`).
- Steps: 1) trigger Save; 2) `pydicom.dcmread(tmp_path/"in.dcm")` fresh; 3) inspect the `PN` element and the `(3F93,1023)` JSON payload.
- Expected: 2/3) the `PN` element holds the new value; the JSON payload's `12_N` key is `88` — both edits present — AC-034-1, AC-034-3.
- Deviation: PASS. Notes: with the current S3 defect this may fail at write time for a `UN` payload
  — see TC-SPANEL-11 / TC-SAVE-15; use a `str`-VR payload fixture here to isolate AC-034-3.

**TC-SAVE-06 — Successful save clears the indicator, refreshes the status bar, updates recent files**
- Level Integration · Priority P1 · Traces SRS-034 AC-034-4, AC-034-5, AC-034-6, SRS-016 AC-016-4
- Fixtures: a modified dataset loaded from `tmp_path/in.dcm`.
- Steps: 1) trigger Save; 2) read the title; 3) read the status bar; 4) read `_get_recent()`.
- Expected: 2) no bullet — AC-034-4; 3) status bar size/count reflect the just-written file — AC-034-5, AC-016-4; 4) the path is at the head of recent files — AC-034-6.
- Deviation: PASS.

**TC-SAVE-07 — Failed save: "Save Failed" critical dialog, indicator stays set**
- Level Integration · Priority P1 · Traces SRS-034 AC-034-7, AC-034-8
- Fixtures: a modified dataset; target made unwritable (read-only path) or `Dataset.save_as` monkeypatched to raise.
- Steps: 1) trigger Save; 2) read the dialog, the title, `_modified`.
- Expected: 1) `QMessageBox.critical` titled `Save Failed` naming the error — AC-034-7; 2) title keeps the bullet, `_modified` still `True` — AC-034-8.
- Deviation: PASS.

**TC-SAVE-08 — Save interrupted mid-write destroys the original (non-atomic write, D2)**
- Level Integration · Priority P0 · Traces SRS-034 Known deviation 1 · finding D2
- Fixtures: a fault-injection wrapper around `Dataset.save_as` (TEST_PLAN §5) that writes a partial
  file then raises; original file `tmp_path/in.dcm` with known content and checksum.
- Steps: 1) load `in.dcm`, modify it; 2) trigger Save with the fault injected; 3) compare `in.dcm` on disk to the original checksum; 4) check for a backup / temp file.
- Expected (baseline): 3) `in.dcm` is now truncated / corrupted — the original is gone; 4) no
  backup and no leftover temp file to recover from.
- Deviation: **EXPECTED-FAIL (D2)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-034 Known deviation 1 (the successful-save path is AC-034-1/4/5/6, covered by
  TC-SAVE-05/06). *Target after fix:* write to a temp file in the same directory then
  `os.replace()` onto the target; on failure `unlink` the temp file so `in.dcm` is byte-for-byte
  the original (checksum matches). `xfail(strict=True)`.

**TC-SAVE-09 — `save_file_as()` dialog: title, filters, pre-filled path**
- Level Integration · Priority P2 · Traces SRS-035 AC-035-1, AC-035-2, AC-035-3
- Fixtures: a file `tmp_path/in.dcm` loaded; capture `QFileDialog.getSaveFileName` args.
- Steps: 1) trigger Save As.
- Expected: 1) caption `Save DICOM File As`; filter has a `DICOM Files` entry matching `*.dcm *.dicom` and an `All Files` entry; the dialog's initial path is `tmp_path/in.dcm` — AC-035-1, AC-035-2, AC-035-3.
- Deviation: PASS.

**TC-SAVE-10 — `save_file_as()` with no dataset does nothing; disabled until load**
- Level Integration · Priority P2 · Traces SRS-035 AC-035-4, AC-035-10
- Steps: 1) fresh app, call `save_file_as()`; 2) read `save_as_action.isEnabled()`.
- Expected: 1) no dialog, no write; 2) disabled — AC-035-4, AC-035-10.
- Deviation: PASS.

**TC-SAVE-11 — `save_file_as()` cancelled leaves everything untouched**
- Level Integration · Priority P2 · Traces SRS-035 AC-035-8
- Fixtures: a modified dataset loaded from `in.dcm`; `qfd` for Save As returns `""` (cancel).
- Steps: 1) trigger Save As; 2) inspect `current_file`, `_modified`, disk.
- Expected: 2) `current_file` unchanged, `_modified` still `True`, nothing written — AC-035-8.
- Deviation: PASS.

**TC-SAVE-12 — `save_file_as()` success retargets current file and refreshes everything**
- Level Integration · Priority P1 · Traces SRS-035 AC-035-5, AC-035-6, AC-035-7
- Fixtures: a modified dataset loaded from `dirA/in.dcm`; `qfd` for Save As returns `dirB/out.dcm`.
- Steps: 1) trigger Save As; 2) re-read `dirB/out.dcm` fresh and confirm the edits; 3) read `current_file`, title, status bar, recent files, `_modified`.
- Expected: 2) edits present — AC-035-5; 3) `current_file == dirB/out.dcm`; title, status bar and recent-files head all reflect `out.dcm`; `_modified` is `False` — AC-035-6, AC-035-7.
- Deviation: PASS.

**TC-SAVE-13 — `save_file_as()` failure: "Save Failed", current file not retargeted**
- Level Integration · Priority P1 · Traces SRS-035 AC-035-9
- Fixtures: a modified dataset loaded from `in.dcm`; `qfd` returns `bad/out.dcm`; write forced to raise.
- Steps: 1) trigger Save As; 2) read the dialog and `current_file`.
- Expected: 1) `QMessageBox.critical` titled `Save Failed`; 2) `current_file` is still `in.dcm`, not the target — AC-035-9.
- Deviation: PASS. Notes: SRS-035 records that the D2 atomicity risk does not endanger the source
  here because the target is a new path; choosing an existing file as the target reintroduces it.

**TC-SAVE-14 — Round-trip fidelity across every edited VR family, `n/a` markers preserved**
- Level Integration · Priority P1 · Traces SRS-034 AC-034-3, SRS-020 AC-020-2, AC-020-3
- Fixtures: a dataset with one element per VR family (DS, IS, FL/FD, US/SL, PN/LO string, SQ);
  make an edit to each, including a `DS` element set to `n/a` and a multi-value `[1, "n/a", 3]`.
- Steps: 1) save; 2) re-read fresh; 3) compare element-for-element.
- Expected: 3) every edited element equals what was assigned; the `n/a`-marker elements come back
  as the literal string `"n/a"` (scalar and inside the multi-value) — AC-034-3, AC-020-2, AC-020-3.
- Deviation: PASS. Notes: the write itself for `n/a` elements exercises the Q2 `_value` bypass; a
  regression here is the early-warning for a pydicom version break (pair with TC-SEV-02).

**TC-SAVE-15 — Sector JSON payload byte-vs-str type is not round-tripped (S3)**
- Level Integration · Priority P0 · medical-correctness · Traces SRS-032 Known deviation 3 · finding S3
- Fixtures: `ds_topcon("un_vr")` — `(3F93,1023)` VR `UN`, value `bytes`; loaded; one sector edited.
- Steps: 1) perform the sector edit; 2) attempt Save to `tmp_path/out.dcm`; 3) if it writes, re-read and inspect `(3F93,1023)`.
- Expected (baseline): 2) the write is liable to raise at encode time because a `str` was assigned
  to a `UN` element; if it does write, 3) the element's stored type has changed from `bytes` to
  `str`.
- Deviation: **EXPECTED-FAIL (S3)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing SRS-032 Known deviation 3. *Target after fix:* the original type is captured on read and
  restored on write (`payload.encode()` when it was `bytes`), so Save succeeds and the element
  keeps VR `UN` / `bytes`. `xfail(strict=True)`.
- Priority note: **P0 (Round 2)** — bumped from P1; the `str`→`UN` write is a named trigger of the
  D2 original-file-destruction path.

**TC-SAVE-16 — SOP Instance UID unchanged after a content-modifying save (M4)**
- Level Integration · Priority P1 · Traces SRS-034 Known deviation 3 · finding M4
- Fixtures: a dataset with a known `SOPInstanceUID`; edit a measurement; save; re-read.
- Steps: 1) record the original `SOPInstanceUID`; 2) edit + save + re-read; 3) compare.
- Expected (baseline): 3) the written file carries the **same** `SOPInstanceUID` as the original
  despite different content — two instances with one identity.
- Deviation: **EXPECTED-FAIL (M4)** — recorded as a **policy** lock-in, not a crash. Asserts no AC
  as satisfied today. *Target:* on first modification a new `SOPInstanceUID` is generated and the
  original recorded in a Source Image / Derivation sequence, **or** the in-place-correction policy
  is documented in the README and this case is retired. `xfail(strict=True)` pending that decision.
- Priority-rubric note: this case is **P1** because SRS-034's status is *Deviation* (rubric: a
  Deviation-status requirement → P1). The code review rates M4 *Minor*. The divergence is
  deliberate — the Priority here follows requirement status, not the finding severity — and is
  recorded so it does not read as an error.

---

## 3.13 `DicomViewerApp` — application shell (Integration / E2E)

**TC-SHELL-01 — Geometry & splitter `QSettings` round-trip**
- Level Integration · Priority P2 · Traces [SRS-036](requirements/SRS-036-persist-window-geometry-and-layout.md) AC-036-1, AC-036-2, AC-036-3, AC-036-8
- Fixtures: isolated `QSettings` scope shared across two app instances.
- Steps: 1) construct app 1; 2) resize the window and drag the splitter to distinctive values; 3) trigger `closeEvent`; 4) construct app 2 against the same scope; 5) read geometry and splitter state.
- Expected: 3) geometry and `splitter_state` written on close — AC-036-1, AC-036-8; 5) app 2 restores both to the step-2 values — AC-036-2, AC-036-3.
- Deviation: PASS.

**TC-SHELL-02 — Defaults when no settings are present**
- Level Integration · Priority P2 · Traces SRS-036 AC-036-4, AC-036-5
- Fixtures: isolated `QSettings` scope with no `geometry` / `splitter_state` keys.
- Steps: 1) construct the app; 2) read the window size; 3) read the splitter sizes.
- Expected: 2) `1400 x 800` — AC-036-4; 3) tag tree ~40 % / right panel ~60 % of the window width — AC-036-5.
- Deviation: PASS.

**TC-SHELL-03 — Minimum window size**
- Level Integration · Priority P2 · Traces SRS-036 AC-036-6
- Steps: 1) construct the app; 2) read `minimumSize()`; 3) attempt to resize below it.
- Expected: 2) `1100 x 650`; 3) the window does not go smaller — AC-036-6.
- Deviation: PASS.

**TC-SHELL-04 — Settings persist under the `DicomViewer` / `DicomViewer` scope**
- Level Integration · Priority P2 · Traces SRS-036 AC-036-7
- Steps: 1) inspect the `QSettings` construction in `main.py` (organisation and application names).
- Expected: 1) both are `"DicomViewer"` — AC-036-7.
- Deviation: PASS. Notes: tests must **override** this scope (TEST_PLAN §5); this case asserts the
  production value by source/construction inspection only.

**TC-SHELL-05 — File → Quit bypasses `closeEvent`, so geometry is not saved on quit**
- Level Integration · Priority P1 · Traces SRS-036 Known deviation
- Fixtures: isolated `QSettings`; spy on `closeEvent` / the settings-write.
- Steps: 1) construct the app, change geometry; 2) trigger File → Quit; 3) check whether the settings-write ran.
- Expected (baseline): 2) Quit ends the event loop directly; 3) the geometry/splitter write in
  `closeEvent` does **not** run, so the session's layout is discarded.
- Deviation: **EXPECTED-FAIL (SRS-036 known deviation)**. Asserts no AC as satisfied today — the
  successful geometry round-trip (AC-036-1/2/3/8) is covered positively by TC-SHELL-01.
  Runtime-dependent: whether Qt closes top-level windows during shutdown has varied across Qt 6
  releases (`PyQt6>=6.5.0` only) — verify against the shipped Qt before acting. *Target:* Quit
  persists geometry (route it through `close()` or save settings in an `aboutToQuit` handler).
  `xfail(strict=False)`.

**TC-SHELL-06 — File-command shortcuts match the platform standard sequences**
- Level Integration · Priority P1 · Traces SRS-038 AC-038-1, AC-038-2, AC-038-3, AC-038-4, AC-038-5
- Steps: 1) inspect each `QAction`'s shortcut; compare to `QKeySequence.StandardKey`.
- Expected: 1) Open → `StandardKey.Open`; Save → `StandardKey.Save`; Save As → `StandardKey.SaveAs`; Close Window → `StandardKey.Close`; Quit → `StandardKey.Quit` — AC-038-1..5.
- Deviation: PASS.

**TC-SHELL-07 — View shortcuts are the portable sequences**
- Level Integration · Priority P2 · Traces SRS-038 AC-038-6, [SRS-015](requirements/SRS-015-expand-and-collapse-tree.md) AC-015-1, AC-015-2
- Steps: 1) inspect the Expand All / Collapse All actions.
- Expected: 1) Expand All → `Ctrl+Right`, Collapse All → `Ctrl+Left` (Qt maps `Ctrl`→`Cmd` on macOS; the binding string is unchanged) — AC-038-6, AC-015-1, AC-015-2.
- Deviation: PASS.

**TC-SHELL-08 — Folder-navigation shortcuts**
- Level Integration · Priority P2 · Traces SRS-038 AC-038-7
- Steps: 1) inspect the previous/next-file actions.
- Expected: 1) previous → `Alt+Left`, next → `Alt+Right` — AC-038-7.
- Deviation: PASS. Notes: duplicate of TC-FOLDER-08 at shell level; keep both traceable.

**TC-SHELL-09 — Windows: Quit action carries no accelerator**
- Level Integration · Priority P2 · Traces SRS-038 AC-038-5
- Fixtures: run on Windows (or force `QKeySequence(StandardKey.Quit).isEmpty()`).
- Steps: 1) read the Quit action's shortcut.
- Expected: 1) empty — Qt defines no standard quit sequence on Windows; the item is menu-only — AC-038-5.
- Deviation: PASS. Notes: platform-conditional (TEST_PLAN §6).

**TC-SHELL-10 — Shortcuts bound to disabled commands have no effect**
- Level Integration · Priority P2 · Traces SRS-038 AC-038-8
- Fixtures: fresh app, no file loaded (Save / Save As disabled).
- Steps: 1) invoke the Save `QAction` via its shortcut / `trigger()`; 2) inspect for any write or dialog.
- Expected: 2) nothing happens — AC-038-8.
- Deviation: PASS.

**TC-SHELL-11 — Toolbar tooltips use macOS key glyphs on every platform (Q3)**
- Level Integration · Priority P2 · Traces SRS-038 Known deviation · finding Q3
- Fixtures: run on Windows.
- Steps: 1) read the Open and previous/next toolbar button tooltips.
- Expected (baseline): 1) tooltips contain `⌘O` / `⌥←` style glyphs even though those keys do not exist on Windows.
- Deviation: **EXPECTED-FAIL (Q3)**. Asserts no AC as satisfied today — pure known-bad baseline
  citing the SRS-038 Known deviation. *Target after fix:* tooltip hints are built from
  `QKeySequence.toString(QKeySequence.SequenceFormat.NativeText)`. `xfail(strict=True)` gated on
  `sys.platform != "darwin"`.

**TC-SHELL-12 — Tab auto-selection follows detected content on every load**
- Level Integration · Priority P1 · Traces [SRS-033](requirements/SRS-033-select-initial-tab-by-content.md) AC-033-2, AC-033-3, AC-033-4
- Fixtures: `ds_topcon("both")`, `ds_topcon("rnfl")`, `ds_min()`.
- Steps: 1) `load_file` each in turn; 2) read the current right-hand tab after each; 3) **re-load
  the same path:** load `ds_topcon("rnfl")`, manually switch the right panel to Image, then
  `load_file` that **same file path again**; 4) read the tab.
- Expected: 1/2) `both` → Sector Analysis raised; `rnfl` → Sector Analysis raised (either wheel
  suffices) — AC-033-2, AC-033-4; `ds_min` → Image raised — AC-033-3. Verified on each load, not
  just the first — AC-033-2; 4) Sector Analysis is raised **again** after the re-load — tab
  selection is a pure function of detected content and does not depend on load history; "on every
  load" includes re-loading the same file (Round 2 ruling) — AC-033-2.
- Deviation: PASS.

**TC-SHELL-13 — Right panel has exactly two tabs, always present and switchable**
- Level Integration · Priority P2 · Traces SRS-033 AC-033-1, AC-033-5, AC-033-6
- Steps: 1) inspect the tab widget; 2) load a sector file, manually switch to Image, load a non-sector file.
- Expected: 1) exactly two tabs `Image` then `Sector Analysis` — AC-033-1; 2) manual switching works at any time and both tabs stay present regardless of content — AC-033-5, AC-033-6.
- Deviation: PASS.

**TC-SHELL-14 — Expand All / Collapse All menu wiring**
- Level Integration · Priority P2 · Traces SRS-015 AC-015-1, AC-015-2, AC-015-5
- Steps: 1) confirm the two items live under the View menu; 2) trigger each with a mid-tree row selected; 3) observe the tree.
- Expected: 1) both present under View — AC-015-1, AC-015-2; 2/3) they operate on the whole tree regardless of selection — AC-015-5.
- Deviation: PASS. Notes: behavioural depth is covered by TC-TREE-21.

**TC-SHELL-15 — `DicomApplication` macOS lifecycle**
- Level Integration · Priority P2 · Traces [SRS-037](requirements/SRS-037-macos-window-lifecycle.md) AC-037-1, AC-037-2, AC-037-3, AC-037-7, AC-037-8
- Fixtures: `DicomApplication` with a window; **call spies** wrapping `window.show`,
  `window.raise_` and `window.activateWindow`; synthesise an `ApplicationActivate` event; inspect
  `setQuitOnLastWindowClosed`.
- Steps: 1) on darwin, read `quitOnLastWindowClosed()`; 2) hide the window, deliver the activate
  event, then read the three call spies; 3) confirm the event is not consumed.
- Expected: 1) `False` on darwin — AC-037-1; 2) on the activate event the handler calls
  `window.show()`, `window.raise_()` and `window.activateWindow()` — asserted via the **spies**,
  because actual shown/raised/focused window state is not observable under
  `QT_QPA_PLATFORM=offscreen` — AC-037-2, AC-037-3; 3) `event()` returns to the base
  implementation so normal activation proceeds — AC-037-7. On non-darwin the same handler is wired;
  assert the spies show it is a no-op / the base path is taken — AC-037-8.
- Deviation: PASS. Notes: Round 2 — reworded from "window shown, raised and given focus" (not
  headlessly observable) to spy-on-the-calls. Platform-conditional (TEST_PLAN §6); on non-macOS
  assert the code path is inert, not skipped.

**TC-SHELL-16 — Non-macOS: closing the last window terminates the app**
- Level Integration · Priority P2 · Traces SRS-037 AC-037-4
- Fixtures: non-darwin platform.
- Steps: 1) read `quitOnLastWindowClosed()`.
- Expected: 1) `True` (default; the `setQuitOnLastWindowClosed(False)` call is guarded on darwin) — AC-037-4.
- Deviation: PASS.

**TC-SHELL-17 — File → Quit terminates on every platform via the event loop**
- Level Integration · Priority P2 · Traces SRS-037 AC-037-5
- Steps: 1) spy on `QApplication.quit` / `exit`; 2) trigger File → Quit.
- Expected: 2) the quit path ends the event loop directly (not by closing the window) — AC-037-5.
- Deviation: PASS. Notes: cross-ref the SRS-036 deviation (TC-SHELL-05).

**TC-SHELL-18 — File → Close Window uses the platform close shortcut and closes the window**
- Level Integration · Priority P2 · Traces SRS-037 AC-037-6, SRS-038 AC-038-4
- Steps: 1) read the Close Window action shortcut; 2) trigger it; 3) observe the window and (on darwin) the app.
- Expected: 1) `StandardKey.Close` — AC-038-4; 2/3) the window closes; on darwin the application need not terminate — AC-037-6.
- Deviation: PASS.

**TC-SHELL-19 — Status bar is empty before any file is loaded**
- Level Integration · Priority P2 · Traces SRS-016 AC-016-5
- Steps: 1) construct the app; 2) read the status bar text.
- Expected: 2) empty — AC-016-5.
- Deviation: PASS.

**TC-SHELL-20 — Tag tree placeholder before any load (shell level)**
- Level Integration · Priority P2 · Traces SRS-010 AC-010-9
- Steps: 1) construct the app; 2) read the single tree row.
- Expected: 2) `Open a DICOM file to view its tags` — AC-010-9.
- Deviation: PASS. Notes: widget-level duplicate is TC-TREE-11.

---

## 3.14 End-to-end scenarios (E2E)

Full `DicomViewerApp` in-process under `QT_QPA_PLATFORM=offscreen`, isolated `QSettings`, real
temp files. TC-E2E-09 is the only tier permitted to touch the packaged build output.

**TC-E2E-01 — Open, inspect, close (E2E-1)**
- Level E2E · Priority P1 · Traces SRS-001, SRS-010, SRS-014, SRS-016, SRS-009 AC-009-1
- Fixtures: `ds_flat_multivr()` at `tmp_path/study.dcm`.
- Steps: 1) launch the app; 2) open `study.dcm` via the (monkeypatched) dialog; 3) assert the tag tree row count and the status bar string; 4) `filter("Patient")` and assert only matching rows visible; 5) clear the filter; 6) close the window.
- Expected: 3) one row per element, status bar = `<abs-path>   |   <size> bytes   |   <K> top-level tags`; 4) filter narrows the tree; 6) window closes with **no** unsaved-changes prompt (no edits made) — SRS-009 AC-009-1.
- Deviation: PASS.

**TC-E2E-02 — Edit and save round-trip (E2E-2)**
- Level E2E · Priority P1 · Traces SRS-017, SRS-019, SRS-021, SRS-034
- Fixtures: a dataset with a `DS` element and a 1-item SQ element at `tmp_path/in.dcm`.
- Steps: 1) launch, open `in.dcm`; 2) double-click the `DS` row, enter `3.75` through the real `TagEditDialog` flow, OK; 3) double-click the SQ row, replace the JSON with a 2-object array, OK; 4) Save; 5) `pydicom.dcmread(tmp_path/"in.dcm")` fresh.
- Expected: 5) the `DS` element == `3.75`; the SQ element has 2 items matching the edited JSON — both edits persisted — SRS-034 AC-034-3.
- Deviation: PASS.

**TC-E2E-03 — Sector detection, edit, save round-trip (E2E-3)**
- Level E2E · Priority P1 · Traces SRS-030, SRS-031, SRS-032, SRS-034
- Fixtures: `ds_topcon("both")` with a **`str`-VR** `(3F93,1023)` payload at `tmp_path/oct.dcm` (a `UN` payload is the S3 case — TC-SAVE-15).
- Steps: 1) launch, open `oct.dcm`; 2) assert both wheels populate and the Sector Analysis tab is raised; 3) click RNFL sector 5, enter `79`, accept; 4) Save; 5) re-read fresh and parse the `(3F93,1023)` JSON.
- Expected: 2) both wheels show values; 3) sector 5 shows `79` and `data_modified` fired; 5) the JSON payload's key for sector 5 == `79` — SRS-032 AC-032-9, SRS-034 AC-034-3.
- Deviation: PASS. Notes: depends on an originating tag being recorded (see TC-SPANEL-09 / D3); with
  a well-formed Topcon fixture this holds today.

**TC-E2E-04 — Multi-frame navigation with window/level (E2E-4)**
- Level E2E · Priority P1 · Traces SRS-025, SRS-026, SRS-028
- Fixtures: `ds_multiframe_gray(12)` with per-frame distinguishable content at `tmp_path/vol.dcm`.
- Steps: 1) launch, open `vol.dcm`; 2) step next through all 12 frames; 3) at each frame assert the
  indicator text and that the displayed image bytes changed — `hash(label.pixmap().toImage().bits().tobytes())`
  differs from the previous frame's hash; 4) move the Center slider, then the Width slider; 5)
  assert the image-bytes hash changed again after each slider move and the numeric read-out labels
  equal the new slider values.
- Expected: 2/3) indicator tracks `Frame 1 / 12` … `Frame 12 / 12`, prev/next enable/disable at the ends, and each frame's `toImage()` byte-hash is distinct from its neighbour; 5) window/level changes re-render the visible frame (byte-hash changes) — SRS-025 AC-025-7..9, SRS-026 AC-026-5.
- Deviation: PASS. Notes: Round 2 — "displayed pixmap changed" specified as a `toImage()`
  byte-hash inequality. Does **not** assert P1's per-frame call-count — that is TC-IMG-35.

**TC-E2E-05 — Encapsulated PDF (E2E-5)**
- Level E2E · Priority P1 · Traces SRS-029
- Fixtures: `ds_encap_pdf(pages=4, with_pixels=True)` at `tmp_path/report.dcm` — a valid 4-page PDF **and** a valid `PixelData`.
- Steps: 1) launch, open `report.dcm`; 2) assert the Image tab shows PDF pages, not the pixel data; 3) navigate all 4 pages; 4) assert W/L controls hidden.
- Expected: 2) 4 frames, PDF content (detection beats pixel data) — SRS-029 AC-029-4; 3) all pages navigable via the frame controls — AC-029-5, AC-029-6; 4) W/L hidden — AC-029-10.
- Deviation: PASS.

**TC-E2E-06 — Folder browsing with unsaved-edit interruption (E2E-6)**
- Level E2E · Priority P0 · Traces SRS-008, SRS-009 AC-009-2..6 · finding D1
- Fixtures: folder of 3 datasets `f1.dcm`, `f2.dcm`, `f3.dcm`.
- Steps: 1) launch, open `f1.dcm`; 2) edit a tag (now modified); 3) trigger "next file"; 4) in the prompt choose Cancel — assert still on `f1` with the edit; 5) trigger "next file" again, choose Discard — assert on `f2`, edit gone; 6) reopen `f1`, edit again, trigger "next", choose Save — assert `f1` written and now on `f2`.
- Expected: 4) Cancel keeps `f1` and its edit and the title bullet — AC-009-3; 5) Discard advances to `f2` and drops the edit — AC-009-4; 6) Save writes `f1` then advances — AC-009-5.
- Deviation: PASS **for the folder-navigate path specifically** — this is the one path that
  invokes the guard today (D1). The other five paths are covered by TC-FOLDER-16 as EXPECTED-FAIL.

**TC-E2E-07 — Recent files across a simulated restart (E2E-7)**
- Level E2E · Priority P2 · Traces SRS-005 AC-005-10, SRS-036
- Fixtures: isolated `QSettings` scope reused by two app instances; two datasets.
- Steps: 1) construct app 1, open file A then file B; 2) destroy app 1; 3) construct app 2 on the same scope; 4) read the Open Recent submenu.
- Expected: 4) entries `[B, A]` present, base names shown, full paths as tooltips — AC-005-10.
- Deviation: PASS.

**TC-E2E-08 — Malformed / hostile file survival battery (E2E-8)**
- Level E2E · Priority P1 · Traces SRS-006, SRS-007, SRS-013, SRS-023 · findings S1, S3
- Fixtures: a battery — `ds_malformed("truncated")`, `ds_malformed("non_dicom")` (forced read),
  `ds_malformed("comma_ds")`, `ds_encap_pdf(payload="corrupt")`, `ds_topcon("un_vr")`.
- Steps: 1) launch; 2) for each file in the battery: open it, assert the app shows an **in-place**
  error (dialog or panel message) and does **not** crash, then open the next file and assert it
  loads / errors cleanly.
- Expected: every case leaves the app responsive for the next file — SRS-007 AC-007-3; the
  comma-DS file renders its tree with one error row — SRS-013 AC-013-5; the corrupt-PDF file shows
  an in-place PDF error **once S1 is fixed** (today it aborts the load — see TC-IMG-45).
- Deviation: PASS for the `dcmread`-level and comma-DS cases. The corrupt-PDF sub-case is
  **EXPECTED-FAIL (S1)** and the `un_vr` save sub-case **EXPECTED-FAIL (S3)** until those findings
  are fixed; mark those two battery entries `xfail(strict=True)`.

**TC-E2E-09 — Cold launch smoke, packaged build (E2E-9)**
- Level E2E (smoke) · Priority P1 · Traces SRS-003 AC-003-1, SRS-004 AC-004-1
- Fixtures: the built executable (`dist/DICOM Viewer.exe` on Windows, `dist/DICOM Viewer.app` on macOS); a synthetic file on disk.
- Steps: 1) launch the executable with the file path as an argument; 2) wait (bounded timeout) for the window; 3) assert the window title contains the file's base name.
- Expected: 2) the window appears within the timeout; 3) the file is loaded — AC-003-1; on macOS, launching by Finder double-click of an associated file also loads it — AC-004-1.
- Deviation: PASS. Notes: **cannot run in this environment** — no build output, no display. This is
  a manual / packaging-CI tier per TEST_PLAN §3.14 and §8; run on both target platforms after every
  packaging change. The macOS Finder-launch half of AC-004-1 needs a real bundle + Finder and is
  otherwise a GAP.

**TC-E2E-10 — Command-line argument handling via subprocess: conforming behaviour (E2E; from §3.9)**
- Level E2E · Priority P1 · Traces SRS-003 AC-003-1, AC-003-2, AC-003-3, AC-003-4, AC-003-5
- Fixtures: `python main.py` launched as a subprocess with `QT_QPA_PLATFORM=offscreen` **and**
  `DICOMVIEWER_SELFTEST=1` (Round 2 ruling — the env-var self-test seam: `main()` does
  `window.show()` then `QTimer.singleShot(0, app.quit)` when the var is set, and reports window
  title / tree placeholder on stdout before exiting; **no `--selftest` CLI flag**, so the argument
  parser is untouched). A synthetic file.
- Steps: 1) launch with a valid file path; 2) launch with no arguments; 3) launch with a path that
  does not exist; 4) launch with two file paths.
- Expected: 1) window shown, file loaded, title reflects it — AC-003-1; 2) window shown, tree
  placeholder `Open a DICOM file to view its tags` — AC-003-2; window is shown before the load,
  event loop entered only after the load returns — AC-003-3; 3) `File Not Found` dialog, viewer
  stays in the empty state — AC-003-4; 4) the second path ignored — AC-003-5.
- Deviation: PASS. Notes: Round 2 — the non-path-token deviation moved out to **TC-E2E-11** so this
  case no longer carries a strict-xfail step alongside passing ACs. Intentional duplicate of
  **TC-OPEN-26** (kept deliberately — do not dedupe). Full harness is TEST_PLAN Phase 5.

**TC-E2E-11 — Command-line non-path token pops a dialog at startup (E2E; Q7, deviation only)**
- Level E2E · Priority P1 · Traces SRS-003 Known deviation · finding Q7
- Fixtures: `python main.py -psn_0_123` launched as a subprocess with `QT_QPA_PLATFORM=offscreen`
  and `DICOMVIEWER_SELFTEST=1`; capture stdout/stderr and any dialog-spy signal.
- Steps: 1) launch with the single non-path token `-psn_0_123`; 2) observe whether a `File Not
  Found` dialog is raised at startup.
- Expected (baseline): 1) the token is passed straight to `load_file`, which pops `File Not Found`
  at startup instead of being ignored.
- Deviation: **EXPECTED-FAIL (Q7)**, `xfail(strict=True)`. Asserts no AC as satisfied today — pure
  known-bad baseline citing the SRS-003 Known deviation. *Target after fix:* guard the first
  `sys.argv` entry with `os.path.isfile`; a non-path token is ignored and the app opens to the
  empty placeholder state.
- Notes: Round 2 — split out of TC-E2E-10 (was "step 5 only"). Mirrors TC-OPEN-27 at subprocess
  level.

---

## Traceability matrix

Every `AC-<req>-n` → the TC id(s) that verify it, or `GAP`. `xfail` marks a TC that locks in a
known-bad baseline (it does not assert the AC as satisfied today). Where a whole requirement is
*Deviation* status, the specific failing ACs are the ones cited in that requirement's "Known
deviation" section.

**Round 2:** the 38 SRS files enumerate **295** ACs (per-file counts re-verified — see Open
question #5). Every one of the 295 appears as a row below. Where Round 2 split an entangled
strict-xfail case, the conforming AC now points at the new **PASS** case and the *Known deviation*
row keeps the `xfail` case.

### [SRS-001](requirements/SRS-001-open-file-via-dialog.md) — Open via dialog (Implemented)
| AC | TC(s) |
|---|---|
| AC-001-1 | TC-OPEN-01, TC-OPEN-03 |
| AC-001-2 | TC-OPEN-01 |
| AC-001-3 | TC-OPEN-03 |
| AC-001-4 | TC-OPEN-01 |
| AC-001-5 | TC-OPEN-02 |

### [SRS-002](requirements/SRS-002-open-file-by-drag-and-drop.md) — Drag and drop (Implemented)
| AC | TC(s) |
|---|---|
| AC-002-1 | TC-OPEN-05 |
| AC-002-2 | TC-OPEN-05 |
| AC-002-3 | TC-OPEN-04 |
| AC-002-4 | TC-OPEN-04 |

### [SRS-003](requirements/SRS-003-open-file-from-command-line.md) — Command line (Deviation)
| AC | TC(s) |
|---|---|
| AC-003-1 | TC-OPEN-26, TC-E2E-10, TC-E2E-09 |
| AC-003-2 | TC-OPEN-26, TC-E2E-10 |
| AC-003-3 | TC-OPEN-26, TC-E2E-10 |
| AC-003-4 | TC-E2E-10 |
| AC-003-5 | TC-OPEN-26, TC-E2E-10 |
| *deviation (non-path arg)* | TC-OPEN-27 (xfail Q7), TC-E2E-11 (xfail Q7) |

### [SRS-004](requirements/SRS-004-open-file-from-os-request.md) — OS open request (Implemented)
| AC | TC(s) |
|---|---|
| AC-004-1 | TC-E2E-09 (macOS only); **GAP** for the Finder double-click while not running |
| AC-004-2 | TC-OPEN-22 |
| AC-004-3 | TC-OPEN-23, TC-OPEN-24 |
| AC-004-4 | TC-OPEN-25 |

### [SRS-005](requirements/SRS-005-recent-files-list.md) — Recent files (Implemented)
| AC | TC(s) |
|---|---|
| AC-005-1 | TC-OPEN-12 |
| AC-005-2 | TC-OPEN-13 |
| AC-005-3 | TC-OPEN-14 |
| AC-005-4 | TC-OPEN-15 |
| AC-005-5 | TC-OPEN-16 |
| AC-005-6 | TC-OPEN-18, TC-E2E-07 |
| AC-005-7 | TC-OPEN-19 |
| AC-005-8 | TC-OPEN-17 |
| AC-005-9 | TC-OPEN-20 |
| AC-005-10 | TC-OPEN-21, TC-E2E-07 |

### [SRS-006](requirements/SRS-006-lenient-dicom-reading.md) — Lenient reading (Implemented)
| AC | TC(s) |
|---|---|
| AC-006-1 | TC-OPEN-08 |
| AC-006-2 | TC-OPEN-09 |
| AC-006-3 | TC-OPEN-10 |
| AC-006-4 | TC-OPEN-09 |

### [SRS-007](requirements/SRS-007-report-unreadable-files.md) — Report unreadable files (Implemented)
| AC | TC(s) |
|---|---|
| AC-007-1 | TC-OPEN-06, TC-OPEN-28 (directory path) |
| AC-007-2 | TC-OPEN-07 |
| AC-007-3 | TC-OPEN-06, TC-OPEN-07, TC-OPEN-28, TC-E2E-08 |
| AC-007-4 | TC-OPEN-06, TC-OPEN-07, TC-OPEN-28 |
| AC-007-5 | TC-OPEN-06, TC-OPEN-07, TC-OPEN-28 |

### [SRS-008](requirements/SRS-008-browse-sibling-files-in-folder.md) — Folder browsing (Implemented)
| AC | TC(s) |
|---|---|
| AC-008-1 | TC-BROW-01, TC-BROW-04, TC-FOLDER-01 |
| AC-008-2 | TC-BROW-02, TC-FOLDER-01 |
| AC-008-3 | TC-BROW-03, TC-FOLDER-01 |
| AC-008-4 | TC-FOLDER-01 |
| AC-008-5 | TC-FOLDER-03 |
| AC-008-6 | TC-NKEY-01, TC-NKEY-02, TC-FOLDER-02 |
| AC-008-7 | TC-FOLDER-05 |
| AC-008-8 | TC-FOLDER-06 |
| AC-008-9 | TC-FOLDER-07 |
| AC-008-10 | TC-FOLDER-08, TC-SHELL-08 |
| AC-008-11 | TC-FOLDER-04 |
| *limitation (stale after Save As)* | TC-FOLDER-09 (xfail) |

### [SRS-009](requirements/SRS-009-protect-unsaved-edits-on-switch.md) — Protect unsaved edits (Deviation)
| AC | TC(s) |
|---|---|
| AC-009-1 | TC-FOLDER-13, TC-E2E-01 |
| AC-009-2 | TC-FOLDER-10, TC-FOLDER-15, TC-FOLDER-16, TC-E2E-06 |
| AC-009-3 | TC-FOLDER-12, TC-E2E-06 |
| AC-009-4 | TC-FOLDER-11, TC-E2E-06 |
| AC-009-5 | TC-FOLDER-10, TC-E2E-06 |
| AC-009-6 | TC-FOLDER-14 |
| *deviation (5 of 6 paths)* | TC-FOLDER-16 (xfail D1 on 5 params) |

### [SRS-010](requirements/SRS-010-present-dataset-as-tag-tree.md) — Tag tree (Deviation)
| AC | TC(s) |
|---|---|
| AC-010-1 | TC-TREE-01, TC-TREE-02 |
| AC-010-2 | TC-TSTR-01, TC-TREE-01 |
| AC-010-3 | TC-TREE-01 |
| AC-010-4 | TC-TREE-01 |
| AC-010-5 | TC-TREE-01 |
| AC-010-6 | TC-TREE-01 |
| AC-010-7 | TC-TREE-02 |
| AC-010-8 | TC-TREE-03 |
| AC-010-9 | TC-TREE-11, TC-SHELL-20 |
| AC-010-10 | TC-TREE-12 |
| AC-010-11 | TC-TREE-04 (xfail Q3 off-macOS) |

### [SRS-011](requirements/SRS-011-format-element-values-for-display.md) — Format values (Implemented)
| AC | TC(s) |
|---|---|
| AC-011-1 | TC-FMT-01 |
| AC-011-2 | TC-FMT-02 |
| AC-011-3 | TC-FMT-03 |
| AC-011-4 | TC-FMT-04 |
| AC-011-5 | TC-FMT-05 |
| AC-011-6 | TC-FMT-06 (sentence 1 = binary/Pixel-Data size-0; sentence 2 = SQ-length-raises propagates, case (c) corrected Round 3), TC-TREE-10 |
| AC-011-7 | TC-FMT-07 |

### [SRS-012](requirements/SRS-012-represent-sequences-as-nested-items.md) — Nested sequences (Implemented)
| AC | TC(s) |
|---|---|
| AC-012-1 | TC-TREE-05 |
| AC-012-2 | TC-TREE-05 |
| AC-012-3 | TC-TREE-06 |
| AC-012-4 | TC-TREE-05 |
| AC-012-5 | TC-TREE-05 |
| AC-012-6 | TC-TREE-06 |
| AC-012-7 | TC-TREE-07 |

### [SRS-013](requirements/SRS-013-tolerate-undecodable-elements.md) — Tolerate undecodable elements (Implemented)
| AC | TC(s) |
|---|---|
| AC-013-1 | TC-TREE-08 |
| AC-013-2 | TC-TREE-08 |
| AC-013-3 | TC-TREE-09 |
| AC-013-4 | TC-TREE-08 |
| AC-013-5 | TC-TREE-09, TC-E2E-08 |
| AC-013-6 | TC-TREE-10 |

### [SRS-014](requirements/SRS-014-filter-tag-tree.md) — Filter tag tree (Implemented)
| AC | TC(s) |
|---|---|
| AC-014-1 | TC-TREE-22 |
| AC-014-2 | TC-TREE-16, TC-TREE-24 (empty result) |
| AC-014-3 | TC-TREE-16 |
| AC-014-4 | TC-TREE-16 |
| AC-014-5 | TC-TREE-16 |
| AC-014-6 | TC-TREE-17 |
| AC-014-7 | TC-TREE-18 |
| AC-014-8 | TC-TREE-19 |
| AC-014-9 | TC-TREE-16, TC-TREE-24 |
| AC-014-10 | TC-TREE-20, TC-TREE-24 |
| AC-014-11 | TC-TREE-23 (dedicated — spy on `filter` during `load_file`), TC-OPEN-11 |
| AC-014-12 | TC-TREE-20 |
| *limitation (not re-applied after edit)* | TC-EDIT-04 (xfail) |

### [SRS-015](requirements/SRS-015-expand-and-collapse-tree.md) — Expand / collapse (Implemented)
| AC | TC(s) |
|---|---|
| AC-015-1 | TC-SHELL-07, TC-SHELL-14 |
| AC-015-2 | TC-SHELL-07, TC-SHELL-14 |
| AC-015-3 | TC-TREE-21 |
| AC-015-4 | TC-TREE-21 |
| AC-015-5 | TC-TREE-21, TC-SHELL-14 |

### [SRS-016](requirements/SRS-016-report-file-identity-in-status-bar.md) — Status bar (Implemented)
| AC | TC(s) |
|---|---|
| AC-016-1 | TC-OPEN-11 |
| AC-016-2 | TC-OPEN-11 |
| AC-016-3 | TC-OPEN-11 |
| AC-016-4 | TC-SAVE-06 |
| AC-016-5 | TC-SHELL-19 |

### [SRS-017](requirements/SRS-017-edit-element-by-double-click.md) — Edit by double-click (Implemented)
| AC | TC(s) |
|---|---|
| AC-017-1 | TC-TED-01, TC-TED-11 |
| AC-017-2 | TC-TED-01 |
| AC-017-3 | TC-TED-01, TC-TED-02, TC-VES-01, TC-VES-02 |
| AC-017-4 | TC-TED-01 (step 6 — value assignment), TC-TREE-13 (signal routing only) |
| AC-017-5 | TC-TED-10, TC-EDIT-03 |
| AC-017-6 | TC-EDIT-01 |
| AC-017-7 | TC-EDIT-01 |
| AC-017-8 | TC-TREE-15 |
| AC-017-9 | TC-EDIT-02 |

### [SRS-018](requirements/SRS-018-prevent-editing-binary-elements.md) — Prevent binary edits (Implemented)
| AC | TC(s) |
|---|---|
| AC-018-1 | TC-TREE-14 |
| AC-018-2 | TC-TREE-14 |
| AC-018-3 | TC-TED-03 |
| AC-018-4 | TC-TED-03 |
| AC-018-5 | TC-TREE-14 (blocked row: no message, still selected — Round 2), TC-TREE-13 (editable row still selected) |

### [SRS-019](requirements/SRS-019-parse-edited-values-by-vr.md) — Parse by VR (Deviation)
| AC | TC(s) |
|---|---|
| AC-019-1 | TC-PARSE-01 |
| AC-019-2 | TC-PARSE-02 |
| AC-019-3 | TC-PARSE-03 |
| AC-019-4 | TC-PARSE-04 |
| AC-019-5 | TC-LF-01, TC-LF-02, TC-LF-03, TC-PARSE-05 |
| AC-019-6 | TC-PARSE-06 |
| AC-019-7 | TC-PARSE-07, TC-PARSE-08 |
| AC-019-8 | TC-PARSE-09 |
| AC-019-9 | TC-PARSE-10 |
| AC-019-10 | TC-PARSE-11, TC-TED-09 |
| *deviation (n/a into integer VR)* | TC-PARSE-12 (xfail Q6) |

### [SRS-020](requirements/SRS-020-accept-na-marker-in-numeric-tags.md) — `n/a` marker (Implemented)
| AC | TC(s) |
|---|---|
| AC-020-1 | TC-ISNA-01, TC-ISNA-02 |
| AC-020-2 | TC-SEV-02, TC-PARSE-13, TC-SAVE-14 |
| AC-020-3 | TC-SEV-03, TC-PARSE-08, TC-ISNA-02, TC-SAVE-14 |
| AC-020-4 | TC-SEV-02 |
| AC-020-5 | TC-SEV-01 |
| AC-020-6 | TC-PSV-02, TC-SPANEL-05 |
| AC-020-7 | TC-RNFL-03 |

### [SRS-021](requirements/SRS-021-edit-sequences-as-dicom-json.md) — Edit sequences as JSON (Deviation)
| AC | TC(s) |
|---|---|
| AC-021-1 | TC-TED-04 (font assertion xfail Q3 off-macOS) |
| AC-021-2 | TC-TED-04 |
| AC-021-3 | TC-TED-05 |
| AC-021-4 | TC-TED-06 (incl. empty `[]` array — Round 2) |
| AC-021-5 | TC-TED-07 |
| AC-021-6 | TC-TED-08 |
| AC-021-7 | TC-EDIT-02 |
| AC-021-8 | TC-EDIT-02 |

### [SRS-022](requirements/SRS-022-indicate-unsaved-modifications.md) — Unsaved indicator (Implemented)
| AC | TC(s) |
|---|---|
| AC-022-1 | TC-OPEN-11, TC-EDIT-05 |
| AC-022-2 | TC-EDIT-01, TC-EDIT-05 |
| AC-022-3 | TC-EDIT-06 (title-bar bullet), TC-SPANEL-04 (`data_modified` signal only) |
| AC-022-4 | TC-EDIT-05, TC-SAVE-06 |
| AC-022-5 | TC-EDIT-05, TC-SAVE-07 |
| AC-022-6 | TC-OPEN-11, TC-EDIT-08 |
| AC-022-7 | TC-EDIT-07 |

### [SRS-023](requirements/SRS-023-render-pixel-data.md) — Render pixel data (Deviation)
| AC | TC(s) |
|---|---|
| AC-023-1 | TC-IMG-01, TC-A2P-05, TC-IMG-54, TC-IMG-56 |
| AC-023-2 | TC-IMG-01 |
| AC-023-3 | TC-IMG-03, TC-A2P-03 (channel order — Round 2) |
| AC-023-4 | TC-IMG-05 |
| AC-023-5 | TC-IMG-06 |
| AC-023-6 | TC-IMG-28 |
| AC-023-7 | TC-IMG-05 |
| AC-023-8 | TC-IMG-07 |
| *deviation (frame-split / pixmap unguarded)* | TC-IMG-21 (xfail S1) |

### [SRS-024](requirements/SRS-024-apply-photometric-interpretation.md) — Photometric interpretation (Deviation)
| AC | TC(s) |
|---|---|
| AC-024-1 | TC-IMG-04 |
| AC-024-2 | TC-IMG-01 |
| AC-024-3 | TC-IMG-03, TC-IMG-54 (PALETTE, PASS — Round 2), TC-IMG-56 (YBR, PASS — Round 2) |
| AC-024-4 | TC-IMG-02 (direction), TC-IMG-09 (whole-array inversion reference, PASS — Round 3), TC-IMG-55 (multi-frame direction, PASS — Round 2) |
| AC-024-5 | TC-A2P-03 (channel order), TC-IMG-51 (xfail M3, conditional) |
| AC-024-6 | TC-IMG-04 |
| *deviation 1 (YBR silent fail)* | TC-IMG-51 (xfail M3) |
| *deviation 2 (PALETTE COLOR)* | TC-IMG-52 (xfail M2), TC-A2P-04 (xfail M2) |
| *deviation 3 (no Modality LUT)* | TC-IMG-53 (xfail M1) |

### [SRS-025](requirements/SRS-025-navigate-multi-frame-images.md) — Multi-frame navigation (Deviation)
| AC | TC(s) |
|---|---|
| AC-025-1 | TC-IMG-18 |
| AC-025-2 | TC-IMG-16 |
| AC-025-3 | TC-IMG-17 |
| AC-025-4 | TC-IMG-19 |
| AC-025-5 | TC-IMG-20 |
| AC-025-6 | TC-IMG-22 |
| AC-025-7 | TC-IMG-23, TC-E2E-04 |
| AC-025-8 | TC-IMG-24, TC-E2E-04 |
| AC-025-9 | TC-IMG-25, TC-E2E-04 |
| AC-025-10 | TC-IMG-26 |
| AC-025-11 | TC-IMG-27 |
| AC-025-12 | TC-IMG-25b |
| *deviation (1 declared, 3-D array)* | TC-IMG-21 (xfail S1) |

### [SRS-026](requirements/SRS-026-window-centre-and-width-controls.md) — Window/level controls (Implemented)
| AC | TC(s) |
|---|---|
| AC-026-1 | TC-IMG-01, TC-IMG-03 |
| AC-026-2 | TC-IMG-29 |
| AC-026-3 | TC-A2P-01 |
| AC-026-4 | TC-A2P-02 |
| AC-026-5 | TC-IMG-30, TC-E2E-04 |
| AC-026-6 | TC-IMG-34 |
| AC-026-7 | TC-IMG-32 |
| AC-026-8 | TC-IMG-33 |
| AC-026-9 | TC-IMG-31 |
| *limitation (re-windows all frames)* | TC-IMG-35 (xfail P1) |

### [SRS-027](requirements/SRS-027-derive-default-window-settings.md) — Default window settings (Deviation)
| AC | TC(s) |
|---|---|
| AC-027-1 | TC-IMG-11 |
| AC-027-2 | TC-IMG-12 |
| AC-027-3 | TC-IMG-10 |
| AC-027-4 | TC-IMG-13 |
| AC-027-5 | TC-IMG-10 |
| AC-027-6 | TC-IMG-10 |
| AC-027-7 | TC-IMG-15 |
| *deviation 1 (window on inverted M1)* | TC-IMG-08 (xfail M5) |
| *deviation 2 (no rescale)* | TC-IMG-53 (xfail M1) |
| *robustness note (str WindowCenter)* | TC-IMG-14 (xfail M5) |

### [SRS-028](requirements/SRS-028-fit-image-to-viewport.md) — Fit to viewport (Implemented)
| AC | TC(s) |
|---|---|
| AC-028-1 | TC-IMG-46, TC-A2P-05 |
| AC-028-2 | TC-IMG-46 |
| AC-028-3 | TC-IMG-46 |
| AC-028-4 | TC-IMG-47 |
| AC-028-5 | TC-IMG-48 |
| AC-028-6 | TC-IMG-46 |
| AC-028-7 | TC-IMG-49 |
| AC-028-8 | TC-IMG-50 |

### [SRS-029](requirements/SRS-029-render-encapsulated-pdf.md) — Encapsulated PDF (Deviation)
| AC | TC(s) |
|---|---|
| AC-029-1 | TC-IMG-36 |
| AC-029-2 | TC-IMG-37 |
| AC-029-3 | TC-IMG-38 |
| AC-029-4 | TC-IMG-39, TC-E2E-05 |
| AC-029-5 | TC-IMG-40, TC-E2E-05 |
| AC-029-6 | TC-IMG-40, TC-E2E-05 |
| AC-029-7 | TC-IMG-42 |
| AC-029-8 | TC-IMG-43 |
| AC-029-9 | TC-IMG-44 |
| AC-029-10 | TC-IMG-41, TC-E2E-05 |
| *deviation (unguarded loop / leak)* | TC-IMG-45 (xfail S1), TC-E2E-08 (xfail S1) |

### [SRS-030](requirements/SRS-030-detect-and-display-rnfl-12-sectors.md) — RNFL-12 (Implemented)
| AC | TC(s) |
|---|---|
| AC-030-1 | TC-RNFL-01, TC-RNFL-11 (negative — non-TSNIT/RNFL item rejected) |
| AC-030-2 | TC-RNFL-01, TC-RNFL-02 |
| AC-030-3 | TC-RNFL-01, TC-RNFL-10 |
| AC-030-4 | TC-RNFL-01, TC-RNFL-10, TC-WHEEL-16 |
| AC-030-5 | TC-WHEEL-02, TC-WHEEL-03, TC-WHEEL-04 |
| AC-030-6 | TC-WHEEL-01 |
| AC-030-7 | TC-RNFL-03, TC-PSV-01, TC-PSV-02, TC-WHEEL-10, TC-WHEEL-15 |
| AC-030-8 | TC-RNFL-03, TC-RNFL-08, TC-WHEEL-11 |
| AC-030-9 | TC-RNFL-04, TC-RNFL-05, TC-RNFL-09, TC-PSV-04 |
| AC-030-10 | TC-RNFL-06, TC-RNFL-07, TC-SPANEL-02 |
| AC-030-11 | TC-SPANEL-03 |

### [SRS-031](requirements/SRS-031-detect-and-display-macula-6-sectors.md) — Macula-6 (Implemented)
| AC | TC(s) |
|---|---|
| AC-031-1 | TC-MAC-01, TC-MAC-09, TC-MAC-10 (negative — non-macula object at probe index rejected) |
| AC-031-2 | TC-MAC-02 |
| AC-031-3 | TC-WHEEL-07 |
| AC-031-4 | TC-WHEEL-01 |
| AC-031-5 | TC-MAC-03, TC-WHEEL-12, TC-WHEEL-15 |
| AC-031-6 | TC-WHEEL-08, TC-WHEEL-13 |
| AC-031-7 | TC-MAC-07, TC-WHEEL-13 |
| AC-031-8 | TC-MAC-07, TC-MAC-08, TC-WHEEL-14 |
| AC-031-9 | TC-MAC-04, TC-MAC-05 |
| AC-031-10 | TC-MAC-06, TC-SPANEL-02 |
| AC-031-11 | TC-SPANEL-03 |

### [SRS-032](requirements/SRS-032-edit-sector-value-by-clicking-wheel.md) — Edit sector by click (Deviation)
| AC | TC(s) |
|---|---|
| AC-032-1 | TC-WHEEL-03, TC-WHEEL-04, TC-WHEEL-05, TC-WHEEL-07, TC-WHEEL-09 |
| AC-032-2 | TC-WHEEL-08 |
| AC-032-3 | TC-WHEEL-06, TC-WHEEL-09 |
| AC-032-4 | TC-SPANEL-08 |
| AC-032-5 | TC-SPANEL-07 |
| AC-032-6 | TC-SPANEL-04 |
| AC-032-7 | TC-SPANEL-05 |
| AC-032-8 | TC-SPANEL-06 |
| AC-032-9 | TC-SPANEL-04, TC-E2E-03 |
| AC-032-10 | TC-SPANEL-04 |
| AC-032-11 | TC-SPANEL-13 (PASS — *Save Failed* dialog, Round 2 split) |
| *deviation 1 (silent no-op)* | TC-SPANEL-09 (xfail D3) |
| *deviation 2 (display/dataset desync)* | TC-SPANEL-10 (xfail D3 — deviation only after split) |
| *deviation 3 (payload type)* | TC-SPANEL-11 (xfail S3), TC-SAVE-15 (xfail S3) |

### [SRS-033](requirements/SRS-033-select-initial-tab-by-content.md) — Initial tab by content (Implemented)
| AC | TC(s) |
|---|---|
| AC-033-1 | TC-SHELL-13 |
| AC-033-2 | TC-SHELL-12 |
| AC-033-3 | TC-SHELL-12, TC-SPANEL-02 |
| AC-033-4 | TC-SPANEL-01, TC-SHELL-12 |
| AC-033-5 | TC-SHELL-13 |
| AC-033-6 | TC-SHELL-13 |

### [SRS-034](requirements/SRS-034-save-dataset-to-original-file.md) — Save to original (Deviation)
| AC | TC(s) |
|---|---|
| AC-034-1 | TC-SAVE-05 |
| AC-034-2 | TC-SAVE-03 |
| AC-034-3 | TC-SAVE-05, TC-SAVE-14, TC-E2E-02, TC-E2E-03 |
| AC-034-4 | TC-SAVE-06, TC-EDIT-05 |
| AC-034-5 | TC-SAVE-06 |
| AC-034-6 | TC-SAVE-06 |
| AC-034-7 | TC-SAVE-07 |
| AC-034-8 | TC-SAVE-07, TC-EDIT-05 |
| AC-034-9 | TC-SAVE-01 |
| AC-034-10 | TC-SAVE-02 |
| *deviation 1 (non-atomic write)* | TC-SAVE-08 (xfail D2) |
| *deviation 2 (save when unmodified)* | TC-SAVE-04 (xfail Q7) |
| *deviation 3 (SOP Instance UID)* | TC-SAVE-16 (xfail M4) |

### [SRS-035](requirements/SRS-035-save-dataset-to-new-location.md) — Save As (Implemented)
| AC | TC(s) |
|---|---|
| AC-035-1 | TC-SAVE-09 |
| AC-035-2 | TC-SAVE-09 |
| AC-035-3 | TC-SAVE-09 |
| AC-035-4 | TC-SAVE-03, TC-SAVE-10 |
| AC-035-5 | TC-SAVE-12 |
| AC-035-6 | TC-SAVE-12 |
| AC-035-7 | TC-SAVE-12 |
| AC-035-8 | TC-SAVE-11 |
| AC-035-9 | TC-SAVE-13 |
| AC-035-10 | TC-SAVE-10 |

### [SRS-036](requirements/SRS-036-persist-window-geometry-and-layout.md) — Persist geometry (Deviation)
| AC | TC(s) |
|---|---|
| AC-036-1 | TC-SHELL-01 |
| AC-036-2 | TC-SHELL-01 |
| AC-036-3 | TC-SHELL-01 |
| AC-036-4 | TC-SHELL-02 |
| AC-036-5 | TC-SHELL-02 |
| AC-036-6 | TC-SHELL-03 |
| AC-036-7 | TC-SHELL-04 |
| AC-036-8 | TC-SHELL-01 |
| *deviation (Quit bypasses closeEvent)* | TC-SHELL-05 (xfail, runtime-dependent) |

### [SRS-037](requirements/SRS-037-macos-window-lifecycle.md) — macOS lifecycle (Implemented)
| AC | TC(s) |
|---|---|
| AC-037-1 | TC-SHELL-15 (macOS), TC-SHELL-16 (non-macOS negative) |
| AC-037-2 | TC-SHELL-15 |
| AC-037-3 | TC-SHELL-15 |
| AC-037-4 | TC-SHELL-16 |
| AC-037-5 | TC-SHELL-17 |
| AC-037-6 | TC-SHELL-18 |
| AC-037-7 | TC-SHELL-15 |
| AC-037-8 | TC-SHELL-15, TC-OPEN-24 |

### [SRS-038](requirements/SRS-038-keyboard-shortcuts.md) — Keyboard shortcuts (Deviation)
| AC | TC(s) |
|---|---|
| AC-038-1 | TC-SHELL-06 |
| AC-038-2 | TC-SHELL-06 |
| AC-038-3 | TC-SHELL-06 |
| AC-038-4 | TC-SHELL-06, TC-SHELL-18 |
| AC-038-5 | TC-SHELL-06, TC-SHELL-09 |
| AC-038-6 | TC-SHELL-07 |
| AC-038-7 | TC-SHELL-08, TC-FOLDER-08 |
| AC-038-8 | TC-SHELL-10 |
| *deviation (macOS glyphs in tooltips)* | TC-SHELL-11 (xfail Q3) |

---

## Coverage gaps & open questions

### Requirements-owner decision needed — code-review M5 "second fault" vs AC-024-4 (Round 3)

**Status: unresolved spec question, escalated to the requirements owner. Not a test-case defect.**

AC-024-4 states, verbatim: *"A MONOCHROME1 image is inverted by subtracting each value from the
maximum of the whole decoded array, taken before any frame splitting, so low stored values render
bright."* The implementation (`main.py:524-526`, `arr = arr.max() - arr` at line 526, before the
frame split at line 528) matches this exactly, and SRS-024 records **no** Known deviation for it.

Code-review finding **M5** ("second fault", `code-review.md:123`) argues the whole-array maximum is
**medically wrong** on a multi-frame series with per-frame dynamic ranges: every frame is inverted
against a global maximum rather than its own, so lower-range frames open with compressed contrast.
M5 proposes a per-displayed-frame maximum instead.

This is a **specification change, not a bug fix**: the code conforms to AC-024-4 as written.
**TC-IMG-09** therefore asserts the global-max behaviour as **PASS** (recast from EXPECTED-FAIL in
Round 3, Round 2 finding 1). If the requirements owner accepts M5:

- AC-024-4 is amended to specify a per-frame inversion reference;
- a new SRS-024 Known deviation is added for the current global-max code;
- **TC-IMG-09 moves back to `EXPECTED-FAIL (M5)`** and its matrix row moves to the deviation block.

Until that ruling, TC-IMG-09 stays PASS and this item stays open. TC-IMG-02 and TC-IMG-55 cover
inversion *direction* and are unaffected either way.

### ACs not fully covered

| AC | Status | Reason |
|---|---|---|
| AC-004-1 | **Partial / GAP** | The "launch by Finder double-click while not running" half needs a real signed macOS bundle and a Finder-driven launch. TC-E2E-09 covers the argument-launch half on macOS CI; the Finder gesture itself is manual. No in-process substitute exists. |
| AC-014-11 | **Covered (Round 2)** | Dedicated case **TC-TREE-23** (Integration since Round 3) spies on `DicomTagTree.filter` during `load_file` and asserts it is not invoked by the field-clear; TC-OPEN-11 remains as the "field is cleared" assertion. Round 1 GAP closed. |
| AC-011-6 (2nd sentence) | **Covered (Round 2; case body corrected Round 3)** | **TC-FMT-06** case (c) now uses an **SQ** element whose `.value.__len__` raises and asserts (`pytest.raises`) that the exception propagates out of `format_value` — the SQ branch (`main.py:78`) calls `len()` **un-guarded**, unlike the Pixel-Data / binary-VR branches. This is the exact contract TC-TREE-10 relies on at the tree level. Round 2's case (c) used a non-binary/non-SQ element, a path with no `len()` call; Round 2 finding 3 flagged it and Round 3 fixed the case body. Round 1 GAP closed. |
| AC-036-* under Quit | **xfail, runtime-dependent** | TC-SHELL-05 locks in the deviation but its outcome depends on the shipped Qt 6 point release (see SRS-036 Known deviation). Marked `xfail(strict=False)`; needs a decision on the pinned Qt version before it can be `strict`. |
| AC-024-5 | **xfail, conditional** | TC-IMG-51's pass/fail depends on whether the installed pydicom is v2 (import path present) or v3 (relocated to `pydicom.pixels`). Needs the CI matrix decision from TEST_PLAN §6 / finding S2 before it can be deterministic. |
| Packaged-build behaviour (TC-E2E-09) | **Cannot run here** | No `dist/` output and no display in this environment. Belongs to the packaging-CI tier (TEST_PLAN §3.14, §8); listed for completeness only. |

No AC is left with **zero** planned coverage except the Finder-double-click half of AC-004-1.

### Open questions — Round 2 dispositions

1. **Command-line self-test hook — RESOLVED.** Adopt an **environment-variable** seam:
   `DICOMVIEWER_SELFTEST=1` makes `main()` call `window.show()` then
   `QTimer.singleShot(0, app.quit)` (and report title / placeholder on stdout) before `app.exec()`
   — **not** a `--selftest` CLI flag, which would itself be a first-argument the Q7 bug could
   mishandle. Preferred companion: `main()` returns `(app, window)` before `app.exec()` for
   in-process E2E. TC-OPEN-26/27 and TC-E2E-10/11 are written against this seam; they do **not**
   drop to GAP.
2. **`_is_browsable` / `_natural_key` extraction — RESOLVED.** Extract both to module-level free
   functions in Phase 0 (they are already pure/static; code-review Q1 endorses it). TC-BROW-* /
   TC-NKEY-* target the free functions directly.
3. **Fault-injection fixture for D2 — STILL OPEN (fixture-build task).** TEST_PLAN §5 flags this as
   "the one fixture that needs designing carefully". TC-SAVE-08 and TC-E2E-08's corrupt-PDF entry
   depend on it; it does not exist yet. **Blocking for Phase 2 D2 work** — call it out in the
   Phase-0 fixture backlog, not merely as a note.
4. **Sector-value parse contract — RESOLVED (source read).** `_parse_sector_value` (`main.py:50-54`)
   returns `NA_VALUE` for the `n/a` marker and otherwise calls `_lenient_float` (`main.py:102-106`),
   which **raises** — `ValueError` for non-numeric text, `TypeError` for `None`. There is **no
   failure sentinel**. Both `_try_auto_rnfl` and `_try_auto_macula` wrap the call in
   `except (ValueError, TypeError): continue`. TC-PSV-03 / TC-PSV-04 rewritten accordingly.
5. **AC count — RESOLVED.** The Round 1 "yields 280" was an arithmetic slip. Re-counting the AC
   tables in all 38 SRS files gives the per-file `n` list
   `5,4,5,4,10,4,5,11,6,11,7,7,6,12,5,5,9,5,10,7,8,7,8,6,11,9,7,8,10,11,11,11,6,10,10,8,8,8`,
   which **sums to 295**, matching `requirements/README.md`. The traceability matrix above
   enumerates every file's ACs individually (`AC-<req>-1..n` for the correct `n`); it was
   re-walked and **all 295 are listed** — none unlisted, none double-counted. The matrix is built
   on 295.
6. **`AC-033` "on every load" — RESOLVED.** It includes re-loading the *same* path — tab selection
   is a pure function of detected content, not of load history. TC-SHELL-12 step 3/4 now re-loads
   the same file after a manual tab switch and asserts Sector Analysis is raised again.
7. **`TC-TREE-22` level — RESOLVED.** It is **Integration** — the filter field is a main-window
   toolbar widget wired to `DicomTagTree.filter`, not a `DicomTagTree` member. Relabelled.
8. **`TC-OPEN-25` level — RESOLVED.** Relabelled **Unit (static data assertion)**; it is the single
   permitted packaging-data check, allowed only because AC-004-4 names the bundle document-type
   declaration.

### Phase-0 fixture risks (carry into TEST_PLAN §5)

- **D2 fault-injection wrapper** around `Dataset.save_as` (open question #3 above) — hard
  dependency for TC-SAVE-08 and the corrupt-PDF entry of TC-E2E-08.
- **`ds_encap_pdf(pages=N)` with distinguishable per-page content** — a raw-bytes multi-page PDF
  is fiddly; plan a concrete builder (PyMuPDF-generated, `doc.tobytes()`) and a captured blob
  fallback. Needed by TC-IMG-40 and TC-E2E-05.
- **`ds_encap_pdf(pages=0)`** — "structurally valid PDF, zero pages" is rejected by most parsers;
  see TC-IMG-44's fixture-feasibility note (captured blob or monkeypatched `page_count`).

---

## Document status

**Round 3 final.** 287 test cases across 14 subsections (Unit ~69, Widget ~118, Integration ~87,
E2E 13 — Round 3 moved `TC-TREE-23` from Widget to Integration; no cases were added or removed).
Round 3 is an edit-only pass against the Round 2 product-owner review (verdict *Approve with
changes*, no blockers): it recast **TC-IMG-09** from EXPECTED-FAIL to PASS against AC-024-4's
global-max clause and restored its traceability-matrix row (Round 2 finding 1); relabelled
**TC-TREE-23** Widget → Integration (finding 2); corrected **TC-FMT-06** case (c) to an
SQ-length-raises element so AC-011-6 sentence 2 is genuinely exercised (finding 3); dropped the
`medical-correctness` tag from **TC-SPANEL-13**, P0 retained (finding 4); added a fixture
constraint to **TC-MAC-10** guarding against RNFL-stripped-label collision (finding 5); and
applied six minor wording fixes. The code-review-M5-vs-AC-024-4 divergence is escalated to the
requirements owner as a dedicated item in "Coverage gaps & open questions".

Round 2 (for reference) added 11 cases (`TC-RNFL-11`, `TC-MAC-10`, `TC-IMG-54`, `TC-IMG-55`,
`TC-IMG-56`, `TC-SPANEL-13`, `TC-OPEN-27`, `TC-OPEN-28`, `TC-E2E-11`, `TC-TREE-23`, `TC-TREE-24`),
split 6 entangled strict-xfail cases into PASS + deviation-only pairs (the TC-IMG-09 / TC-IMG-55
split is now PASS on both halves after Round 3), relabelled 11 cases' test-level, and folded in
every product-owner ruling (env-var self-test seam; free-function extraction of `_is_browsable` /
`_natural_key`; AC-033 "on every load" includes re-loading the same file; the AC count reconciled
to **295**, matrix re-verified complete; `TC-TREE-22` → Integration; `TC-OPEN-25` → Unit/static).

Numbering is stable — no existing ID was ever renumbered or reused. See the **Revision history**
section near the top for the per-item mapping. Still open: the D2 fault-injection fixture (Phase-0
build task), the Finder-double-click half of AC-004-1 (needs a real macOS bundle), and the
requirements-owner ruling on code-review M5 vs AC-024-4.

