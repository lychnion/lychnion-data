# Threat-model questions

The questions the first version of [threat-model.md](../threat-model.md)
asked the maintainer, and the rulings. The model was drafted first, from
the code and the documents; every point that needed the maintainer became
a question with a proposed answer. Some questions came from a
project-specific question bank for data catalogues, command-line tools,
GitHub Actions and text that language models read.

## How to use this file

1. When the model is revised, pick the questions below that the change
   touches. Wave 1 is always scope, intended use, configuration support
   and host side effects.
2. Frame each question as a proposed answer ("we believe X — confirm or
   correct").
3. Record an answer as *(maintainer, YYYY-MM)* in the model, keep §1.18
   empty, and regenerate `threat-model.yaml` and `threat-model.json`.
4. Keep the ruling here, so the next revision does not ask again.

## Ruling record (2026-12-16)

The draft asked Q1 to Q25 in five waves against commit `113569f`. The
maintainer answered all of them in one batch: "Yes, all as listed", with
the picks below where a question offered a choice. The model is accepted.

### Wave 1: Scope, intended use, configuration support, side effects and reporting

| Q | Question | Ruling | Lands in |
| --- | --- | --- | --- |
| Q1 | We believe one model covers the whole repository: the six families in §1.2. Tool tests (`tool/test_*`), `.serena/` and `.claude/` are out, and so are the helpers that only read local files (`pdf_sections.py`, `check_areas.py`, `regions.py`, `routes_format.py` as a reader). The app, the node and `lychnion_format` are the app model's. | As proposed: yes, as listed. | §1.2, §1.3, §1.7 coverage note. |
| Q2 | We believe only the maintainer runs `sign`, `catalog`, `attest` and the root commands for Lychnion, on the maintainer's Mac; contributors act only through pull requests and the issue form; other publishers may run `export`, `verify` and `catalog --public-key` for their own catalogs. | As proposed: yes. | §1.2, §1.10. |
| Q3 | We believe support stance, not defaultness, decides scope. `--no-attestations` and `keygen` without `--1password` are not for Lychnion's releases or keys (tests and other uses only), like `--no-status`, `LYCHNION_PASSPHRASE_FILE` and `--keys-file`, so a report that needs one closes as `OUT-OF-MODEL: non-default-build`. | As proposed: yes for both. | §1.6. |
| Q4 | We believe the §1.5 inventory is complete and deliberate: outbound HTTPS only in builds, the child processes listed, three environment variables, terminal mode changes only in the prompt, files written only in `build/`, `records/`, `attestations/`, `keys/lychnion.json` and `--out` paths, no telemetry and no sockets. | As proposed: yes; keep it that way. | §1.5, the matrix rows for callbacks and concurrency. |
| Q5 | We believe reports go through GitHub private vulnerability reporting on this repository or the app's `SECURITY.md` channels, and this repository gets a short `SECURITY.md` that links this model once this wave is answered. | Yes: `SECURITY.md` added, with private vulnerability reporting on this repository or hello@lychnion.com. | §1.1. |
| Q6 | We believe that where the README or the app's docs and the code disagree, this model describes the code, and the difference is a candidate issue (`docs/threat-model-notes.md`). | As proposed: yes. | §1.2. |

### Wave 2: Keys, signing and attestations

| Q | Question | Ruling | Lands in |
| --- | --- | --- | --- |
| Q7 | Stolen keys, accounts and computers are out of model, as the app model documents. We believe the tools' own key protections (`key-never-shown`, `root-backup-protection`, `grant-checks`) are in model at security-critical. | As proposed: yes. | §1.3, §1.11. |
| Q8 | `catalog --public-key` with a key Lychnion granted (the everyday key) is treated as another publisher's catalog today: no attestations and no Lychnion key statements; the status is still signed. We believe it should count as Lychnion's catalog, like the root however spelled, so a report about it is `VALID`. | Claim it under `catalog-complete`: a catalog made with a granted key through `--public-key` counts as Lychnion's, so a report about it is `VALID`. Today's behaviour is candidate issue 1 in the notes. | §1.6, §1.11. |
| Q9 | We believe the size and SHA-256 of files hosted elsewhere (the models on Hugging Face) are entered by hand in `items.json` and that the tools never fetch the file to check them; the key holder computes them from the downloaded file. | As proposed: yes; a trusted input with that obligation. | §1.7, §1.13. |
| Q10 | We believe a release is uploaded from the maintainer's Mac (files and `catalog.json`), `verify --release` is its only gate, and release assets may be replaced by the admin because readers check the signed hashes. | As proposed: yes. | §1.4, §1.11 `release-gate`, §1.15. |

### Wave 3: Builds from outside sources

| Q | Question | Ruling | Lands in |
| --- | --- | --- | --- |
| Q11 | We believe a compromised, spoofed or changed source page or data file is not detected: the build takes what the host serves over https once, and Lychnion then signs it. The safety-line check still holds against what was fetched. | As proposed: a security-critical disclaimer; the operator of a source host is an in-scope actor whose goal it covers. | §1.10, §1.12 `source-site-integrity`. |
| Q12 | We believe no person reviews the built files (passages, map data) before they are signed; only manifests, snapshots and translations are reviewed in pull requests. | No review exists: security-critical disclaimer `built-files-unreviewed`. | §1.12 `built-files-unreviewed`, §1.13. |
| Q13 | We believe text in a source that steers the app's language model is not filtered, and Lychnion's packages are trusted by the app. | As proposed: a security-critical disclaimer. | §1.8, §1.12 `model-steering-text`. |
| Q14 | The safety-line check compares each sentence of the Japanese text, white space ignored, with the cached or saved source; it does not check order, the English text or the trigger words. We believe that is the whole promise. | As proposed: yes. | §1.11 `safety-line-in-source`. |
| Q15 | We believe manifests, the items file and tool options are trusted like code: they may name any address, path or pattern, and the tools run with the maintainer's rights; they are not a sandbox. | As proposed: yes; a security-critical disclaimer, kept by review. | §1.7, §1.12 `tool-not-a-sandbox`. |
| Q16 | We believe the builds rely on PDFKit, Vision, `textutil`, `HTMLParser`, `osmium`, `pmtiles`, Pillow, `pyshp` and `shapely` as they are, with no size limits of their own on downloads; a crafted file that breaks one is `OUT-OF-MODEL: dependency-contract`. | As proposed: yes. | §1.7, §1.9, §1.12 `source-parser-safety`. |
| Q17 | The contour build writes a `.part` file and replaces its result only when complete. Other downloads (the OSM extract, height tiles) are written straight into `build/map-cache/` and reused by later builds. We believe an interrupted download that leaves a short file is a defect, and every cached download should be complete or absent. | Claimed, correctness-only: `no-incomplete-download-reused`. Today's behaviour is a candidate issue in the notes. | §1.7 matrix (map-builds, failure atomicity), §1.11. |

### Wave 4: Published files and the release path

| Q | Question | Ruling | Lands in |
| --- | --- | --- | --- |
| Q18 | Built package and map files are read by the app's native code. We believe they hold only data: SQLite tables written by the build (no triggers or views), PMTiles and MBTiles from `pmtiles` and the build, and `routes.bin` from `routes_format.py`. | Claimed, correctness-only, kept by the build code: `built-files-data-only`. | §1.7 matrix, §1.11 or §1.12. |
| Q19 | We believe a released version (one a published catalog named) is never changed or removed, while a signed but unreleased version may be removed and signed again, as in commit 4e0a0cf; the rule is kept by review only. | Claimed for released versions, kept by review: `released-versions-permanent`. | §1.7 matrix, §1.11 or §1.12. |
| Q20 | We believe merging to `main` publishes records, attestations and key statements to the next catalog, so the ruleset is part of the contract: a pull request and the "Tools" check, no approving review, tags never moved. Is the admin's merge past the checks supported, and is a required check that need not run on the merged state acceptable? Since CI does not check that records, attestations and key statements are only ever added, we propose to keep `history-append-only` security-critical until it does. | Admin merges only for emergencies, never for records, attestations or key statements. A strict required check is the intended setting but is not made yet; the model describes the ruleset as it is. `history-append-only` stays a disclaimer; a CI check is a follow-up. | §1.6, §1.11 `main-needs-green-ci`, §1.12 `history-append-only`, §1.16. |
| Q21 | We believe the Dart packages are pinned (lock file, a commit for `lychnion_format`), while the Python packages for map builds and the `pmtiles` command are not, and that GitHub, 1Password, Apple and Hugging Face are trusted platforms. | As proposed: yes; pinning the Python packages is a follow-up. | §1.9, §1.10. |
| Q22 | Translations ship with the count of reviewed passages, and English safety lines are Lychnion's translation. We believe a package may ship with unreviewed translations. | Review is required for the English safety lines only (`english-safety-lines-reviewed`); other translations may ship unreviewed, with the count shown. The code does not enforce it yet: a candidate issue in the notes. | §1.12 `translation-correctness`. |

### Wave 5: Meta

| Q | Question | Ruling | Lands in |
| --- | --- | --- | --- |
| Q23 | We believe the model is bound to `113569f` and is re-run at the next §1.16 trigger, at the first release signed with the everyday key, and when the plugin is upgraded. | As proposed: yes. | §1.1, §1.16. |
| Q24 | We believe the triage policy is `strict` and the model may be used for triage before it is accepted, with escalation as a normal outcome; accepted needs zero **inferred** and **assumption** tags. | As proposed: yes. | §1.1, §1.17. |
| Q25 | We believe one maintainer reviews every pull request, under the lychnion organisation's self-review rule, and no second person is required for records, attestations or key statements. | As proposed: yes, until stage 2 of lychnion/lychnion#118. | §1.5, §1.13. |

No question is open. The next revision continues at Q26.
