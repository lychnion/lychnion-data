# Threat-model notes

Working notes for [threat-model.md](../threat-model.md): how the first
version was made, and the candidate issues found on the way. The model
describes the contract; defects and follow-ups are listed here, not in the
model. The three that break
a claimed property were filed as #49 to #51 and are fixed; the rest are
not filed. Code lines are cited at the bound commit
`113569f`; later commits may move them.

## How the first version was made (2026-12-16)

- Bound to commit `113569f` on `main` (the merge of pull request 43). The
  newest data release then was `2026.12.0`.
- Alpha-Omega `threat-model` plugin 1.2.1 at commit `192fd60`: recon,
  surface pass, authoring, backtest, sidecar, then the interview. The model
  was drafted first; every point that needed the maintainer became a
  question with a proposed answer (25 in five waves). The maintainer
  answered all of them in one batch, so the model is accepted with triage
  policy `strict`. Questions and rulings:
  [threat-model-questions.md](threat-model-questions.md).
- Sources read: the README, `attestations/README.md`, the CI workflow,
  Dependabot and the issue form, every tool in `tool/`, the shared format
  code at the pinned commit (only to confirm how the tools call it), the
  app's `threat-model.md`, `docs/key-custody.md`, `docs/attestations.md`,
  `docs/distribution.md` and `SECURITY.md`, the repository's rulesets and
  settings (read only), git history, and lychnion/lychnion issues #115 to
  #125. No key command was run.
- Where only the app documents a ruling about this repository, the model
  cites it as documented, with the app file and section.
- Two fresh-subagent reviews of the draft were applied before the answers
  (custody state, `--public-key` behaviour, citations, question set).
- Validator (`tests/harness/validate_model.py` of the plugin): 90 checks
  pass for prose, YAML and JSON; one warning that the prose is longer than
  the 7,000-word guideline (about 11,200 words). The plugin's citation
  check does not read Dart or shell files, so every `file:line` in the
  model was checked with a separate script: each one exists and points at
  the statement named.
- Backtest, re-run after the answers: 46 items in 17 clusters. 24 carry a
  real outcome (18 fixes in git history, 6 issues of lychnion/lychnion),
  22 are synthesized. None of the 19 fixed defects routes to a closing
  disposition; none escalates; no `MODEL-GAP`. The routing table is
  producer-side and not committed (`.threat-model/` is ignored).
- To regenerate the companions after editing the prose: rebuild
  `threat-model.yaml` from the prose tables, run the plugin's
  `export_json.py`, complete `description`, `trust_boundaries` and
  `environment` by hand, then run the validator with `--json-report`. The
  scripts that did this are not in this repository (a follow-up).

## Candidate issues

"Confirmed" means the code path was read; "suspected" means it was not
proven. Severity is a first guess for the maintainer. The property is the
§1.11 claim each one breaks or weakens.

### Break a claimed property

1. **An explicit `--public-key <granted key>` silently dropped the
   attestations and Lychnion's key statements** (confirmed, low,
   `catalog-complete`, ruling Q8; filed as #49). `othersCatalog` is true for
   every key
   that is not the built-in root (`tool/records.dart:659`). With
   `catalog --key - --public-key <everyday key>` the status is still
   signed, but the attestations are left out (`tool/records.dart:699`)
   and Lychnion's key statements are not counted under that trust
   (`tool/records.dart:346`). The normal path, `catalog --key -` without
   `--public-key`, was not affected. Fixed: a granted key makes Lychnion's
   catalog, and a key no longer trusted is refused.
2. **An interrupted download was reused** (confirmed, low,
   `no-incomplete-download-reused`, ruling Q17; filed as #50). `fetch` in
   `tool/build_routes.py:89` writes the OSM extract straight into the
   cache file, and `tool/build_routes.py:86` reuses any file that exists.
   A short file makes a later build fail or, if `osmium` reads a cut file
   without error, miss roads. The height tiles and the other caches write
   the file in one call after the whole body is read
   (`tool/build_routes.py:117`, `tool/build_map.py:56`), so they left a
   short file only if the write itself was interrupted. The
   base map extract (`pmtiles extract` in `tool/build_map.py`) had the same
   gap: interrupted, it left a file of full size with tiles missing.
   Fixed: every download and extract goes through `tool/downloads.py` (a
   `.part` file of its own, size check, rename). A short file cached
   before the fix is still reused: delete `build/map-cache/` and
   `build/maps/` when in doubt.
3. **English safety lines can ship unreviewed** (confirmed, medium,
   `english-safety-lines-reviewed`, ruling Q22; filed as #51). Fixed: each
   `text_en` needs the mark of the person who reviewed it, tied to both
   texts, or the build, CI and `sign` fail (`tool/safety_lines.py`). The
   packages signed before this (up to 2026.11.10) were made without the
   check; the hiking guide's lines in 2026.11.10 are the ones reviewed
   since, the disaster guide's are replaced in 2026.12.1. Other
   translated passages still ship with only the count shown, as ruled.

`built-files-data-only` has no known break.

### Hardening and correctness

4. **Nothing runs `verify --release` before an upload** (confirmed,
   medium, `release-gate`). It is the only gate for a release, and it is a
   step a person must remember: no script or CI job runs it
   (`grep -rn -- "--release" .github tool/*.sh` has no hits).
5. **CI does not check that records, attestations and key statements are
   only added** (confirmed, medium, `history-append-only`). A pull request
   that deletes a revocation, a withdrawal or a record passes CI. A
   removed record file also lets `sign` sign a lower version again, since
   `_newest` only sees the files present (`tool/records.dart:471`). The
   key holder's `shasum` check covers the keys file in a root session
   only. This also breaks `released-versions-permanent` when the removed
   record was released.
6. **Hosted files' size and hash are taken from `items.json` unchecked**
   (confirmed, medium, `files-pinned-by-signed-hash`). For a file without
   `path` (the models on Hugging Face), `sign` signs the size and SHA-256
   typed into the items file (`tool/records.dart:594`). A typo makes the
   app refuse the model; a wrong hash copied from a changed upload makes
   Lychnion sign it.
7. **`keygen` without `--1password` prints the bare seed**
   (confirmed, low, `key-never-shown`): `tool/records.dart:264`. Tests use
   it; for a real key a typo in the flag was fixed (`bff6e38`), but the
   plain form still exists. Option: require `--test` for it.
8. **`--key FILE` reads a plain seed from disk** (confirmed, low,
   `key-never-shown`): `tool/records.dart:227`. The README says the key
   never touches the disk; the tool does not enforce it.
9. **The safety-line check is per sentence, Japanese only, against a
   cached copy** (confirmed, medium, `safety-line-in-source`). Each
   sentence is checked on its own (`tool/build_package.py:260`), so
   sentences from different parts of a page can be joined into a line the
   page never says; the trigger words are not checked; a
   downloaded source is never fetched again once cached
   (`tool/build_package.py:78`), so a changed or withdrawn official page
   is not noticed.
10. **Built files are never reviewed by a person before signing**
   (confirmed by the maintainer, medium; disclaimed as
   `built-files-unreviewed`, ruling Q12). Passages and map data are not
   in git; only manifests, snapshots and translations go through a pull
   request. A review step is a possible follow-up.
11. **Python packages for map builds are not pinned** (confirmed, low,
    §1.9): `pip install osmium pillow pyshp shapely`
    (`tool/build_routes.py:5`, README). The `pmtiles` command is not
    pinned either.
12. **`verify FOLDER` skips missing files silently** (confirmed, low,
    `release-gate`): `tool/records.dart:1017`. A folder that lacks a file
    passes as if the file were fine.
13. **Downloads have no size limit** (confirmed, low,
    `source-parser-safety`): `tool/build_package.py:81` reads the whole
    body into memory; the route and map downloads have only a timeout.
14. **Source fetches follow redirects to any address** (suspected,
    untested, low, `safety-line-in-source`). `urlopen` at
    `tool/build_package.py:80` follows redirects, also from https to
    http; neither the tool nor the manifests require the final address to
    be https, so a network attacker on a redirect could supply the text a
    safety line is checked against.
15. **The required CI check was not strict** (resolved, low,
    `main-needs-green-ci`). Two green pull requests could merge into a
    state CI never ran on. The ruleset has required a pull request to be
    up to date with `main` since 2026-12-16 (ruling Q20).
16. **Release assets are not immutable** (confirmed, low): every release
    from `2026.11.0` to `2026.12.0` has `immutable: false`. Readers check
    the signed hashes, so a swap is caught; it still lets a carrier with
    the maintainer's account remove or replace files.

### Documentation out of date or missing

17. **The app model says the safety line is checked "against the
    official page"** (app `threat-model.md` §1.8). The build checks each
    Japanese sentence against the first fetched copy or a saved snapshot
    (item 9).
18. **The app model's §1.1 "Sibling models: none" and §1.3 sibling line**
    are now out of date: this repository has its own accepted model.
