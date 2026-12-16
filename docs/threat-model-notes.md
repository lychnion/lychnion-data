# Threat-model notes

Working notes for [threat-model.md](../threat-model.md): how the first
draft was made, the questions it asks, and the candidate issues found on
the way. The model describes the repository as it is; defects and
follow-ups are listed here, not in the model. Nothing here is filed yet.

## How the first draft was made (2026-12-16)

- Bound to commit `113569f` on `main` (the merge of pull request 43). The
  newest data release then was `2026.12.0`.
- Alpha-Omega `threat-model` plugin 1.2.1 at commit `192fd60`: recon,
  surface pass, authoring, backtest, sidecar. There was no interview yet:
  the model is a draft, and every point that needs the maintainer is a
  §1.18 question (25 in five waves). Status: under maintainer review;
  triage policy `strict`.
- Questions were also drawn from a project-specific question bank.
- Sources read: the README, `attestations/README.md`, the CI workflow,
  Dependabot and the issue form, every tool in `tool/`, the shared format
  code at the pinned commit (only to confirm how the tools call it), the
  app's `threat-model.md`, `docs/key-custody.md`, `docs/attestations.md`,
  `docs/distribution.md` and `SECURITY.md`, the repository's rulesets and
  settings (read only), git history, and lychnion/lychnion issues #115 to
  #125. No key command was run.
- Where only the app documents a ruling about this repository, the model
  cites it as documented, with the app file and section.
- Validator (`tests/harness/validate_model.py` of the plugin): 92 checks
  pass for prose, YAML and JSON; one warning that the prose is longer than
  the 7,000-word guideline (about 12,100 words). The plugin's citation
  check does not read Dart or shell files, so every `file:line` in the
  model was checked with a separate script: each one exists and points at
  the statement named.
- Backtest: 44 items in 16 clusters. 24 carry a real outcome (18 fixes in
  git history, 6 issues of lychnion/lychnion), 20 are synthesized. None of
  the 19 fixed defects routes to a closing disposition. The routing table
  is producer-side and not committed (`.threat-model/` is ignored).
- To regenerate the companions after editing the prose: rebuild
  `threat-model.yaml` from the prose tables, run the plugin's
  `export_json.py`, complete `description`, `trust_boundaries`,
  `environment` and the two §1.1 questions by hand, then run the validator
  with `--json-report`. The scripts that did this for the draft are not in
  this repository (a follow-up).

## Questions

The questions are in §1.18 of the model, numbered Q1 to Q25.

| Wave | Model questions |
| --- | --- |
| 1. Scope, intended use, configuration, side effects, reporting | Q1–Q6 |
| 2. Keys, signing, attestations | Q7–Q10 |
| 3. Builds from outside sources | Q11–Q17 |
| 4. Published files and the release path | Q18–Q22 |
| 5. Meta | Q23–Q25 |

## Candidate issues

"Confirmed" means the code path was read; "suspected" means it was not
proven. Severity is a first guess for the maintainer. The property is the
§1.11 claim each one breaks or weakens.

### Break a claimed property

1. **An explicit `--public-key <granted key>` silently drops the
   attestations and Lychnion's key statements** (confirmed, low,
   `catalog-complete` if Q8 is answered as proposed). `othersCatalog` is
   true for every key that is not the built-in root
   (`tool/records.dart:659`). With `catalog --key - --public-key <everyday
   key>` the status is still signed, but the attestations are left out
   (no default folder for another publisher's catalog) and Lychnion's key
   statements are not counted under that trust. The normal path,
   `catalog --key -` without `--public-key`, is not affected; without
   `--key` the tool already prints "NO STATUS: not for release" and
   `verify --release` fails the catalog.

### Hardening and correctness

2. **Nothing runs `verify --release` before an upload** (confirmed,
   medium, `release-gate`). It is the only gate for a release, and it is a
   step a person must remember: no script or CI job runs it
   (`grep -rn -- "--release" .github tool/*.sh` has no hits).
3. **CI does not check that records, attestations and key statements are
   only added** (confirmed, medium, `history-append-only`). A pull request
   that deletes a revocation, a withdrawal or a record passes CI. A
   removed record file also lets `sign` sign a lower version again, since
   `_newest` only sees the files present (`tool/records.dart:471`). The
   key holder's `shasum` check covers the keys file in a root session
   only.
4. **Hosted files' size and hash are taken from `items.json` unchecked**
   (confirmed, medium, `files-pinned-by-signed-hash`). For a file without
   `path` (the models on Hugging Face), `sign` signs the size and SHA-256
   typed into the items file (`tool/records.dart:594`). A typo makes the
   app refuse the model; a wrong hash copied from a changed upload makes
   Lychnion sign it.
5. **`keygen` without `--1password` prints the bare seed**
   (confirmed, low, `key-never-shown`): `tool/records.dart:264`. Tests use
   it; for a real key a typo in the flag was fixed (`bff6e38`), but the
   plain form still exists. Option: require `--test` for it.
6. **`--key FILE` reads a plain seed from disk** (confirmed, low,
   `key-never-shown`): `tool/records.dart:227`. The README says the key
   never touches the disk; the tool does not enforce it.
7. **The safety-line check is per sentence, Japanese only, against a
   cached copy** (confirmed, medium, `safety-line-in-source`). Each
   sentence is checked on its own (`tool/build_package.py:260`), so
   sentences from different parts of a page can be joined into a line the
   page never says; `text_en` and the trigger words are not checked; a
   downloaded source is never fetched again once cached
   (`tool/build_package.py:78`), so a changed or withdrawn official page
   is not noticed.
8. **Built files are never reviewed by a person before signing**
   (suspected, medium, `built-files-unreviewed`). Passages and map data are
   not in git; only manifests, snapshots and translations go through a
   pull request.
9. **An interrupted OSM download is reused** (confirmed, low, Q17):
   `fetch` in `tool/build_routes.py:89` writes straight into the cache
   file, and `tool/build_routes.py:86` reuses any file that exists. A
   short file makes a later build fail or, if `osmium` reads a cut file
   without error, miss roads.
10. **Python packages for map builds are not pinned** (confirmed, low,
    §1.9): `pip install osmium pillow pyshp shapely`
    (`tool/build_routes.py:5`, README). The `pmtiles` command is not
    pinned either.
11. **`verify FOLDER` skips missing files silently** (confirmed, low,
    `release-gate`): `tool/records.dart:1017`. A folder that lacks a file
    passes as if the file were fine.
12. **Downloads have no size limit** (confirmed, low,
    `source-parser-safety`): `tool/build_package.py:81` reads the whole
    body into memory; the route and map downloads have only a timeout.
13. **`reviewed` is shown, never required** (confirmed, low,
    `translation-correctness`). A package can ship with no reviewed
    translation, also for the English safety lines
    (`tool/build_package.py:254`).
14. **Source fetches follow redirects to any address** (suspected,
    untested, low, `safety-line-in-source`). `urlopen` at
    `tool/build_package.py:80` follows redirects, also from https to
    http; neither the tool nor the manifests require the final address to
    be https, so a network attacker on a redirect could supply the text a
    safety line is checked against.
15. **The required CI check is not strict** (confirmed, low,
    `main-needs-green-ci`). The ruleset does not require a pull request to
    be up to date with `main`, so two green pull requests can merge into a
    state CI never ran on (Q20).
16. **Release assets are not immutable** (confirmed, low): every release
    from `2026.11.0` to `2026.12.0` has `immutable: false`. Readers check
    the signed hashes, so a swap is caught; it still lets a carrier with
    the maintainer's account remove or replace files.

### Documentation out of date or missing

17. **No `SECURITY.md`** in this repository (private vulnerability
    reporting is on). Planned after the first wave of answers (Q5).
18. **The app model says the safety line is checked "against the
    official page"** (app `threat-model.md` §1.8). The build checks each
    Japanese sentence against the first fetched copy or a saved snapshot
    (item 7).
19. **The app model's §1.1 "Sibling models: none" and §1.3 sibling line**
    are now out of date: this repository has a draft model.
