# Threat model — lychnion-data

## 1.1 Header

- **Project**: lychnion-data, the data repository of Lychnion (リクニオン),
  an offline safety assistant for Japan. Repository
  `lychnion/lychnion-data`.
- **Version binding**: commit `113569f` on `main` (2026-12-08), the merge
  of pull request 43. The newest data release then was `2026.12.0`. A
  report against a later commit or release is triaged against the model
  as it stood at that commit, not against HEAD.
- **Date and authors**: 2026-12-16. Drafted with AI assistance for the
  Lychnion authors. No maintainer answers yet: every open point is a §1.18
  question.
- **Generation metadata**: model Claude Opus 5.5 (`claude-opus-5-5`),
  effort low. Skills: Alpha-Omega `threat-model` plugin 1.2.1 at commit
  `192fd60` (`threat-model`, `threat-model-recon`, `threat-model-surface`,
  `threat-model-authoring`, `threat-model-backtest`,
  `threat-model-sidecar`). The interview ran draft-first: its questions
  are in §1.18. Questions were also drawn from a project-specific question
  bank: its sections on data catalogues, command-line tools and GitHub
  Actions, text that language models read, and meta questions.
- **Reporting cross-reference**: findings against a §1.11 property go to
  GitHub private vulnerability reporting on `lychnion/lychnion-data`
  (switched on), or to the channels in the app repository's
  `SECURITY.md`. This repository has no `SECURITY.md` yet (Q5). Findings
  that §1.3 or §1.12 rule out are closed by citing this document.
- **Status**: under maintainer review, 2026-12-16. 25 questions are open
  (Q1 to Q25). Closure constraint: an **inferred** claim may escalate a
  report but never close it, and an **assumption** closes nothing under
  the declared policy.
- **Triage policy**: `strict`. An **assumption** escalates like an
  **inferred** claim.
- **Provenance legend**: *(documented, source)* = stated in a named public
  source of the project (the README, a tool's header or doc comment, the
  CI workflow, or a document in the app repository, including the app's
  accepted threat model where it rules about this repository);
  *(maintainer, YYYY-MM)* = answered by the maintainer during this review
  (none yet); *(assumption, QN)* = a conservative default the author
  applies until §1.18 question `QN` is answered; *(inferred, QN)* =
  reasoned from code and still open as `QN`.
- **Glossary**: a *disposition* is the label a triager gives a report
  (§1.17). A *disclaimed property* is a protection this repository says it
  does not give (§1.12). *Escalated* means the model points at a route but
  lacks the authority to close; the report goes to the maintainer. A
  *record* is the small signed JSON that names one version of an item and
  its files by size and SHA-256. A *catalog* is the list of records plus
  where to download the files. A *status* is Lychnion's signed list of its
  newest versions, key statements and withdrawn attestations. An
  *attestation* is Lychnion's signed statement that a publisher's key
  belongs to a public body. The *root* is the key built into the app; the
  *everyday key* is a key the root granted scopes to. A *key statement*
  grants, replaces or revokes a key.
- **Draft confidence**: 167 documented / 0 maintainer / 10 inferred / 41 assumption.
- **Backtest note**: routed 44 items in 16 clusters across all 8
  required dimensions and the 3 project dimensions. 24 carry a real
  outcome (18 fixes in git history, 6 issues of lychnion/lychnion), 20
  are synthesized. Routed 17 `VALID`, 2 `VALID-HARDENING`, 13
  `BY-DESIGN: property-disclaimed`, 8 `OUT-OF-MODEL`, 2
  `KNOWN-NON-FINDING`, 2 `MODEL-GAP` (each owned by an unresolved matrix
  row: Q17, Q18). 0 of the 19 historically fixed defects route to a
  closing disposition. 17 of 44 (39%) close outright; 6 escalate because
  their licensing claim is an assumption or inferred. No contradiction
  with a historical outcome; two feature issues (status, attestations)
  close on the limits that remain after them.
- **Sibling models**: the app repository `lychnion/lychnion` has an
  accepted model (`threat-model.md` there). It covers the app, the
  headless node and the shared format code (`packages/lychnion_format`)
  that this repository's tools import, and it reads everything this
  repository publishes. That model places this repository out of its own
  scope; this one covers it. `lychnion/lychnion-studio` has no model yet.

This repository holds the signed records of every package, map and model
version, Lychnion's public key and key statements, Lychnion's
attestations, the manifests that say what goes into each package and map
area, and the tools that build, sign and publish them. The built files go
out as GitHub release assets; the app finds them through the catalog of
the latest release. The app trusts a file because Lychnion signed its
record, not because of where it came from. So the security contract of
this repository is mostly about what Lychnion signs, how the keys are
used, and who can change what reaches the app.

> **Triager quick-start.** Given an inbound finding:
> 0. Read the triage policy above (`strict`). It decides what an
>    **assumption** may do in step 8: here, escalate only.
> 1. Locate the sink and find its row in the §1.7 input-trust table, or
>    the §1.8 output row for "the app or a reader may assume X" findings.
> 2. Locate the contract dimension (numeric domain, failure atomicity,
>    recursive or cyclic topology, callback execution,
>    serialization/reconstruction, reference lifecycle, concurrency,
>    resource complexity, and the project dimensions
>    `x-root-key-custody`, `x-version-immutability`,
>    `x-untrusted-source-documents`) and follow the component's §1.7 matrix
>    row to its claim.
> 3. Check the attacker capability against §1.10. Distinguish a
>    contributor with a pull request, an applicant for an attestation, the
>    operator of a source website, a carrier of published files, a finder
>    of a root stick and a holder of a stolen key: they hold different
>    capabilities.
> 4. Check the component against §1.2 and §1.3, and any tool option or
>    environment variable against §1.6.
> 5. If the root cause is in a dependency (the shared format code, a PDF
>    reader, `pmtiles`, a Python library), apply §1.9.
> 6. Apply the §1.17 precedence, starting with an exact §1.15 match.
> 7. Assign exactly one §1.17 disposition and cite its licensing section.
>    If none fits, assign `MODEL-GAP` and trigger §1.16 — do not improvise.
> 8. **Before closing, check the provenance of the licensing claim.** This
>    applies to every `OUT-OF-MODEL: *`, `BY-DESIGN: *` and
>    `KNOWN-NON-FINDING` route; `VALID` and `MODEL-GAP` are unaffected.
>    - **documented** or **maintainer** → close.
>    - **inferred** → escalate, never close.
>    - **assumption** → escalate (this model is `strict`).
>    - A disclaimer resting only on the docs being silent never closes a
>      security-critical report.
>    Record the outcome as `closed`, `provisional` or `escalated`. An
>    escalated finding keeps its disposition; it is not a `MODEL-GAP`.

## 1.2 Scope and intended use

The repository serves one purpose: to make the data the Lychnion app
downloads, and to sign it so the app can trust it offline *(documented,
README intro and § How the app trusts a file)*. It is not a service:
nothing in it runs on a server. The tools are command lines that the
maintainer runs on a Mac, and CI only checks *(documented, README § How
packages are made; .github/workflows/ci.yml job tools)*.

Callers and trust levels:

- The **maintainer** runs the build and signing tools, holds every key,
  and is the only person who can merge *(inferred, Q25)*. The maintainer
  is trusted.
- **Contributors** change the repository only through pull requests and
  the issue form *(assumption, Q2)*.
- **Public bodies** apply for an attestation through the public issue
  form "Ask Lychnion to check your publisher key" *(documented, app
  docs/attestations.md § How a body applies)*.
- **Other publishers and node operators** may run `export`, `verify` and
  `catalog --public-key` on their own catalogs *(documented, README §
  Mirrors; tool/records.dart header comment)*.
- **The app, a base, a node and a USB stick** read what this repository
  publishes; the app model is their contract *(documented, app
  threat-model.md §1.2)*.

One model covers everything this repository ships *(assumption, Q1)*.

| Component family | Representative entry point | Touches outside the process? | In model? | Provenance |
| --- | --- | --- | --- | --- |
| `root-key`: the root's backup, grants and revocations, key input and passphrase prompt, `keys/lychnion.pub`, `keys/lychnion.json` | `records.dart backup`, `grant`, `revoke-key`, `check-keys` | file system, terminal, child processes | in | *(documented, README § The root and the everyday key)* |
| `signing`: records, catalogs with Lychnion's status, attestations, static nodes and checks | `records.dart sign`, `catalog`, `attest`, `export`, `verify` | file system, child process | in | *(documented, tool/records.dart header comment)* |
| `package-builds`: knowledge packages from web pages, PDFs, Word files and saved snapshots; translations; vectors | `build_package.py`, `add_translations.py`, `split_vectors.py` | network, file system, child processes | in | *(documented, tool/build_package.py docstring)* |
| `map-builds`: evacuation sites, base maps, contour lines, walking routes, inundation tiles | `build_map.py`, `contours.py`, `build_routes.py`, `build_inundation_tiles.py` | network, file system, child processes | in | *(documented, tool/build_map.py docstring)* |
| `published-files`: records, `catalog.json`, release assets, attestations, statuses and key statements as the app reads them | `records/`, release assets | read by the app, bases, nodes, sticks | in | *(documented, README § How the app trusts a file)* |
| `release-path`: pull requests, CI, branch and tag rules, GitHub releases, the pinned tool dependencies | `.github/workflows/ci.yml`, the rulesets of the repository | network | in | *(documented, app docs/key-custody.md § Accounts and releases)* |
| Tool tests: `tool/test_*.py`, `tool/test_keys.sh` | test runners | file system | out (§1.3) | *(assumption, Q1)* |
| Editor and agent settings: `.serena/`, `.claude/` | none | none | out (§1.3) | *(assumption, Q1)* |
| The app, the node and `packages/lychnion_format` | `TrustedKeys.check` | — | out (§1.3), sibling model | *(documented, app threat-model.md §1.2)* |

## 1.3 Out of scope (explicit non-goals)

- **Stolen keys and the maintainer's accounts and computers.** A stolen
  root with its passphrase, a stolen everyday key, a compromised
  1Password, maintainer GitHub account or Mac are out of model, as in
  the app model *(documented, app threat-model.md §1.3)*. How the keys are
  kept, and what to do when one is lost or stolen, is in the app's key
  custody page *(documented, app docs/key-custody.md § When a key is lost
  or stolen)*. The tools' own protections for the keys (§1.11
  `key-never-shown`, `root-backup-protection`, `grant-checks`) are in
  model *(assumption, Q7)*.
- **Correctness of content.** Wrong or outdated content in an official
  source is a normal issue, not a vulnerability *(documented, app
  SECURITY.md § In scope, the Out of scope paragraph)*. The data is for
  testing and must not be relied on alone *(documented, README § No
  warranty)*.
- **The app, the node and the shared format code.** How the app reads
  records, catalogs, statuses and files is the app model's
  *(documented, app threat-model.md §1.2)*. A defect there found through
  these tools goes to the app repository.
- **Tool tests and editor or agent settings** (`tool/test_*`,
  `.serena/`, `.claude/`) *(assumption, Q1)*.
- **Licence compliance** of the sources is not a security property
  *(documented, app threat-model.md §1.3)*.
- **The AI models.** Their files are on Hugging Face; this repository
  only signs their size and hash *(documented, README intro)*.

## 1.4 Trust boundaries and data flow

```mermaid
flowchart LR
  subgraph Outside["Outside sources (internet)"]
    S[Official web pages,<br/>PDFs, open data]
    M[Protomaps, GSI,<br/>Geofabrik, MLIT, HF]
  end
  subgraph Mac["Maintainer's Mac"]
    B[Build tools<br/>tool/*.py]
    R[records.dart<br/>sign, catalog, attest]
    K[Root session:<br/>backup, grant, revoke-key]
  end
  subgraph GitHub
    PR[Pull requests + CI]
    MAIN[main: records, attestations,<br/>keys/lychnion.json, manifests]
    REL[Releases: files,<br/>catalog.json]
  end
  C[Contributor / applicant] -->|PR, issue form| PR
  S -->|bytes, https addresses| B
  M -->|bytes, https addresses| B
  B -->|built files| R
  OP[1Password: signing key<br/>today the root, later the everyday key] -->|stdin| R
  ST[USB stick: root backup] -->|passphrase at terminal| K
  K -->|keys/lychnion.json| PR
  R -->|records, attestations| PR
  PR -->|merge| MAIN
  R -->|catalog + files| REL
  REL --> APP[App, base, node, stick]
```

Trust transitions:

1. **Outside bytes to built file.** A build fetches each source once from
   the address in its manifest (all https; redirects are followed as the
   Python library follows them) into `build/`, extracts text or data, and writes a local file
   *(documented, tool/build_package.py docstring)*. Nothing signs or pins
   the sources *(assumption, Q11)*.
2. **Built file to signed record.** `sign` hashes each local file and
   signs a record with a key Lychnion trusts that holds the item's scope
   *(documented, README § The root and the everyday key)*.
3. **Key to statement.** The root signs grants and revocations in a
   separate session, offline; they land in `keys/lychnion.json` through a
   pull request *(documented, app docs/key-custody.md § Rules for the
   root)*.
4. **Pull request to `main`.** `main` changes only through a pull request
   with the CI check green; the maintainer, as admin, can merge past the
   checks *(documented, app docs/key-custody.md § Accounts and
   releases)*.
5. **`main` to release.** The maintainer builds the catalog from an
   up-to-date `main`, checks it with `verify --release`, and uploads it
   with the files as a GitHub release *(documented, README § How packages
   are made)*.
6. **Release to reader.** The app trusts a file only through its signed
   record; the catalog's addresses are hints *(documented, README § How
   the app trusts a file)*.

Reachability preconditions:

- `root-key`: in model if reachable from a grant request file, a key
  backup file, `keys/lychnion.json` or the terminal while a root command
  runs.
- `signing`: in model if reachable from the items file, the records or
  attestations folders, a source catalog given to `export` or `verify`,
  or an attestation request file.
- `package-builds`, `map-builds`: in model if reachable from the bytes a
  source host serves, or from a manifest, snapshot or translation file
  merged into `main`.
- `published-files`: in model if a file, record or catalog this
  repository publishes leads a reader to accept or show something the
  §1.11 properties exclude.
- `release-path`: in model if reachable by someone who can open a pull
  request or issue, or who controls an input of the CI job.

## 1.5 Assumptions about the environment

- **Host**: the tools run on the maintainer's Mac. Building packages from
  PDFs and Word files needs macOS (`swift`, PDFKit, Vision, `textutil`);
  signing needs Dart 3.12 or newer *(documented, README § How packages are
  made)*.
- **Current state of the keys.** The move of the root to the USB sticks
  is not finished: until its last step the root's 1Password item stays,
  and `sign` and `catalog` still use the root from 1Password
  *(documented, README § The offline root; app docs/key-custody.md § The
  keys)*. At commit `113569f`, `keys/lychnion.json` does not exist on
  `main`, so no everyday key is granted yet, `attest` can only use the
  root too, and `attestations/` holds only its README *(inferred, Q23)*.
- **Keys, target state** (after the move): the everyday key comes from
  1Password on stdin and never touches the disk; the root lives only as
  an encrypted backup on two USB sticks and is used in a separate macOS
  account with the network off *(documented, app docs/key-custody.md §
  Rules for the root)*.
- **The clean session reads the diff.** Before each root session the
  maintainer reads every change since the last commit they trusted,
  above all `tool/`, `pubspec.yaml` and `pubspec.lock` *(documented, app
  docs/key-custody.md § Rules for the root)*.
- **GitHub**: the main ruleset needs a pull request and the check "Tools
  (analyze, check records)"; no approving review is needed; release tags
  can never be moved or deleted *(documented, app docs/key-custody.md §
  Accounts and releases)*.

No-surprise side-effects inventory. It comes from a scan of every file in
`tool/` (Python, Dart, Swift) and the CI workflow *(assumption, Q4)*:

| Effect | Stance | Where |
| --- | --- | --- |
| Analytics, crash reporting, telemetry | absent | all tools |
| Outbound HTTPS | conditional | builds only: source pages, GSI, Protomaps, Geofabrik; `records.dart` makes none |
| Child processes | conditional | `records.dart`: `sqlite3` (sign), `sh -c stty` (passphrase), `chmod` (backup); builds: `textutil`, `swift`, `pmtiles` |
| Environment variables read | conditional | `LYCHNION_REGIONS` (region file), `LYCHNION_PASSPHRASE_FILE` and `LYCHNION_TEST` (tests only) |
| Terminal mode changes | conditional | the passphrase prompt; set back however it ends |
| Files written | present | `build/`, `records/`, `attestations/`, `keys/lychnion.json`, and paths given with `--out` |
| Listening sockets | absent | all tools |

## 1.6 Build-time and configuration variants

| Variant | Default | Effect on the model | Support stance | Provenance |
| --- | --- | --- | --- | --- |
| `--public-key K` naming a key Lychnion does not trust | none | Trusts `K` as Lychnion for that run: `sign` signs and `catalog` builds another publisher's catalog, without Lychnion's status or attestations | supported for tests and other publishers' catalogs, never for Lychnion's release | *(documented, tool/records.dart _trust doc comment)* |
| `--public-key K` naming Lychnion's built-in root, however spelled | none | Lychnion's catalog: every check holds | supported | *(documented, README § Status)* |
| `catalog --key - --public-key K` naming a key Lychnion granted, such as the everyday key | none | Treated as another publisher's catalog: the status is still signed, but the attestations and Lychnion's key statements are left out without an error. The normal path, `catalog --key -` without `--public-key`, is not affected | unresolved | *(inferred, Q8)* |
| `catalog --no-status` | off | A catalog without Lychnion's status; prints "NO STATUS: not for release" | tests only | *(documented, README § Status)* |
| `catalog --no-attestations` | off | A catalog without attestations | not for Lychnion's release | *(assumption, Q3)* |
| `LYCHNION_PASSPHRASE_FILE` with `LYCHNION_TEST=1` | unset | The passphrase comes from a file, not the terminal | tests only | *(documented, tool/records.dart _askPassphrase doc comment)* |
| `grant` and `revoke-key` with `--public-key` and `--keys-file` | none | Writes a test root's statement to another file; refused for `keys/lychnion.json` | tests only | *(documented, tool/records.dart _trustForKeyFile doc comment)* |
| `keygen` without `--1password` | off | Prints the bare private seed to stdout | tests only | *(assumption, Q3)* |
| `--key FILE` with a plain seed file | none | Reads the private seed from a file on disk | unsupported for Lychnion's keys | *(documented, README § How packages are made)* |
| `--key FILE.lychnion-key` | none | Opens the root's encrypted backup; the passphrase is asked at the terminal | supported | *(documented, README § The offline root)* |
| `catalog --mirror`, `--base`, `--refresh` | the release address | Unsigned addresses in the catalog | supported | *(documented, README § Mirrors)* |
| Translation `accept` entries | none | A person accepts one flag of one translation text, with a reason | supported, by review | *(documented, README § Translations)* |
| `snapshot` sources | none | Text saved from a browser stands in for a page that refuses scripts | supported, by review | *(documented, tool/build_package.py fetch comment)* |
| Merge by the admin past the checks | possible | A pull request merges without green CI | unresolved | *(inferred, Q20)* |
| Required check not strict | the ruleset's setting | A pull request need not be up to date with `main`, so two green pull requests can merge into a state CI never ran on | unresolved | *(inferred, Q20)* |

## 1.7 Assumptions about inputs

Inputs reach the tools from five places: the key holder (keys,
passphrases, options), files merged into `main`, a public issue, outside
source hosts, and catalogs given to `export` or `verify`. The table has
one row per security-relevant operand. It covers the 14 `records.dart`
commands, the 4 package build tools, the 4 map build tools and the CI
job. Not tabled: `pdf_sections.py`, `check_areas.py`, `regions.py` and
`routes_format.py` (helpers that read only local files the other tools
also read) *(assumption, Q1)*.

| Entry point | Input operand | Attacker-controllable? | Control kind | Caller must enforce | Provenance |
| --- | --- | --- | --- | --- | --- |
| `records.dart` key commands | `--key -`: the private seed on stdin | the key holder only | serialized-state | pipe it from 1Password with `op read`, never from a file | *(documented, README § How packages are made)* |
| `records.dart` key commands | `--key FILE.lychnion-key`: the root's backup | a finder of a stick, without the passphrase | serialized-state | none — `root-backup-protection` | *(documented, README § The offline root)* |
| `records.dart` passphrase prompt | the passphrase from `/dev/tty` | the key holder only | data | paste it from 1Password in the clean session | *(documented, app docs/key-custody.md § Rules for the root)* |
| `records.dart grant` | `--from`: the grant request file | yes, it can be swapped on the way | serialized-state | none — `grant-checks` | *(documented, README § The root and the everyday key)* |
| `records.dart grant` | `--expect-key` | the key holder only | data | note the new key apart from the file, on paper or read out | *(documented, README § The root and the everyday key)* |
| `records.dart revoke-key` | `--revoked` | the key holder only | data | none — `grant-checks` | *(documented, README § The root and the everyday key)* |
| all `records.dart` commands | `keys/lychnion.json` | yes, through a merged pull request | serialized-state | none — `keys-file-checked` | *(documented, README § The root and the everyday key)* |
| all `records.dart` commands | `--keys FILE` | the key holder only | serialized-state | none — `keys-file-checked` | *(documented, tool/records.dart _keys doc comment)* |
| `records.dart sign` | items file: ids, versions, titles, notices, areas, kinds | yes, through a merged pull request | data | review the pull request | *(documented, tool/records.dart header comment)* |
| `records.dart sign` | items file: `size`, `sha256` and `url` of files hosted elsewhere | the key holder, by hand | data | compute size and hash from the real file | *(inferred, Q9)* |
| `records.dart sign` | built files in `build/` | the build, from outside bytes | data | none — `sign-checks` | *(documented, tool/records.dart header comment)* |
| `records.dart sign`, `catalog`, `check-records` | `records/` | yes, through a merged pull request | serialized-state | none — `sign-checks` | *(documented, README § The root and the everyday key)* |
| `records.dart catalog` | `attestations/` | yes, through a merged pull request | serialized-state | none — `catalog-complete` | *(documented, README § Attestations)* |
| `records.dart catalog` | the clone's state: how recent `main` is | the key holder | data | `git pull` before building Lychnion's catalog | *(documented, README § Attestations)* |
| `records.dart attest` | `--from`: publisher, key, titles, page address from a public issue | yes, the applicant | data | check the key on the body's official website; never put issue text on the command line | *(documented, app docs/attestations.md § How Lychnion checks)* |
| `records.dart export` | the source catalog and the files in the folders | yes, any catalog or folder | serialized-state | none — `export-only-matching` | *(documented, README § Mirrors)* |
| `records.dart verify` | the catalog checked | yes, any catalog | serialized-state | none — `release-gate` | *(documented, README § Status)* |
| `build_package.py`, `build_map.py` | the manifest: URLs, file paths, patterns, alerts | yes, through a merged pull request | resource-name, data | review the pull request; manifests count as code | *(assumption, Q15)* |
| `build_package.py fetch` | body of a source page, PDF or Word file | yes, the source host | data, size | none — `safety-line-in-source` | *(assumption, Q11)* |
| `build_package.py extract` | PDF and Word bytes, read by PDFKit, Vision or `textutil` | yes, the source host | serialized-state | none; parser defects go to Apple | *(assumption, Q16)* |
| `build_package.py extract` | HTML, read by Python's `HTMLParser` into plain text | yes, the source host | data | none; text only, scripts and styles dropped | *(documented, tool/build_package.py _Text)* |
| `build_package.py` | `snapshot` text files | yes, through a merged pull request | data | review the pull request | *(documented, tool/build_package.py fetch comment)* |
| `build_package.py`, `add_translations.py` | translations in `packages/translations/` | yes, made by a model and merged by pull request | data | a person reviews; numbers are checked (`translation-numbers-checked`) | *(documented, README § Translations)* |
| `add_vectors.py`, `split_vectors.py` | vectors from the app's cache on the maintainer's Mac | the key holder | data | none — `vectors-match-passages` | *(documented, tool/split_vectors.py docstring)* |
| `build_map.py` | GSI site CSV files and their notice | yes, the source host | data | none; rows without coordinates are skipped | *(documented, tool/build_map.py docstring)* |
| `build_map.py`, `contours.py` | Protomaps and GSI PMTiles, through `pmtiles extract` | yes, the source host | serialized-state, size | none — `contours-source-date-pinned` | *(documented, README § Contour lines)* |
| `build_routes.py` | Geofabrik OSM extract, GSI height tiles, A40 shapefiles saved by hand | yes, the source host | serialized-state, size | none; parser defects go upstream | *(assumption, Q16)* |
| CI job `tools` | the code and files of a pull request | yes, any contributor | callback-code | none — `no-private-key-in-repo-or-ci` | *(documented, .github/workflows/ci.yml permissions)* |
| issue form "Ask Lychnion to check your publisher key" | every field | yes, anyone with a GitHub account | data | none; read by a person, copied into a JSON file | *(documented, README § How packages are made, the attestation steps)* |

Size and shape: a catalog is at most 2 MB with its key statements,
attestations and status, or the tools stop *(documented, README §
Status)*. A key backup is a small regular file of at most 64 KiB
*(documented, tool/records.dart _openBackup doc comment)*. Downloads from
source hosts have a timeout per request but no size limit, and are read
into memory whole *(assumption, Q16)*.

Contract-dimension matrix. Every in-scope family has one row per required
dimension, plus the project dimensions where they apply.

| Component | Dimension | Status | Conditions / boundary | Routes to | Provenance |
| --- | --- | --- | --- | --- | --- |
| root-key | numeric domain | claimed | passphrase of at least 12 characters; Argon2id at the most the app reads | §1.11 `root-backup-protection` | *(documented, README § The offline root)* |
| root-key | failure atomicity | claimed | a backup gets its name only after it was written and opened again; on failure the file is removed | §1.11 `root-backup-protection` | *(documented, tool/records.dart _backup doc comment)* |
| root-key | recursive/cyclic topology | N/A | grant requests and key statements are flat objects; the shared format code parses them | §1.7 | *(documented, app threat-model.md §1.11)* |
| root-key | callback execution | N/A | no callbacks; the child processes are fixed commands (§1.5) | §1.5 | *(assumption, Q4)* |
| root-key | serialization/reconstruction | claimed | a grant request is checked field by field, and its countersignature verified, before the root signs | §1.11 `grant-checks` | *(documented, README § The root and the everyday key)* |
| root-key | reference lifecycle | claimed | a former root's grants and a revoked key's statements stop counting; the tools follow the app's rules | §1.11 `keys-file-checked` | *(documented, README § The root and the everyday key)* |
| root-key | concurrency/reentrancy | N/A | one key holder, one session at a time | §1.5 | *(documented, app docs/key-custody.md § Using the root)* |
| root-key | resource complexity | N/A | inputs are small files of the key holder | §1.7 | *(documented, tool/records.dart _openBackup doc comment)* |
| root-key | x-root-key-custody | claimed | the seed never reaches output, the disk, the repository or CI | §1.11 `key-never-shown` | *(documented, tool/records.dart _readKey doc comment)* |
| signing | numeric domain | claimed | versions only go up, compared as the app compares them; catalog at most 2 MB | §1.11 `sign-checks` | *(documented, README § How the app trusts a file)* |
| signing | failure atomicity | claimed | `catalog` writes nothing until every check passed; `attest` writes a new file only | §1.11 `catalog-complete` | *(documented, README § Attestations)* |
| signing | recursive/cyclic topology | N/A | JSON is parsed by the shared format code, which rejects nesting | §1.9 | *(documented, app threat-model.md §1.11)* |
| signing | callback execution | N/A | no callbacks; `sqlite3` reads two meta values from built files | §1.5 | *(assumption, Q4)* |
| signing | serialization/reconstruction | claimed | a record that does not verify stops `sign`, `catalog` and `check-records` | §1.11 `sign-checks` | *(documented, README § The root and the everyday key)* |
| signing | reference lifecycle | claimed | records of a revoked key stop counting; `sign` and `check-records` stop at them | §1.11 `sign-checks` | *(documented, README § The offline root)* |
| signing | concurrency/reentrancy | N/A | one key holder runs the tools | §1.5 | *(documented, app docs/key-custody.md § The keys)* |
| signing | resource complexity | N/A | inputs are the repository's own files | §1.7 | *(documented, README § Layout)* |
| signing | x-version-immutability | claimed | a version is never signed lower than the newest, and never twice with other content | §1.11 `sign-checks` | *(documented, README § How the app trusts a file)* |
| package-builds | numeric domain | claimed | numbers and units of a translation must match its original | §1.11 `translation-numbers-checked` | *(documented, README § Translations)* |
| package-builds | failure atomicity | N/A | build output stays local; only what `sign` hashes reaches readers | §1.7 | *(documented, tool/records.dart header comment)* |
| package-builds | recursive/cyclic topology | N/A | HTML is flattened to text; no structure is kept | §1.7 | *(documented, tool/build_package.py _Text)* |
| package-builds | callback execution | disclaimed | manifests, their patterns and paths are trusted like code | §1.12 `tool-not-a-sandbox` | *(assumption, Q15)* |
| package-builds | serialization/reconstruction | disclaimed | PDF, Word and HTML readers are relied on as they are | §1.12 `source-parser-safety` | *(assumption, Q16)* |
| package-builds | reference lifecycle | disclaimed | a source is fetched once and cached; a changed or compromised page is not noticed | §1.12 `source-site-integrity` | *(assumption, Q11)* |
| package-builds | concurrency/reentrancy | N/A | one build at a time by one person | §1.5 | *(assumption, Q4)* |
| package-builds | resource complexity | disclaimed | no size limit on downloads | §1.12 `source-parser-safety` | *(assumption, Q16)* |
| package-builds | x-untrusted-source-documents | claimed | each sentence of a safety line must be in its source's text | §1.11 `safety-line-in-source` | *(documented, tool/build_package.py docstring)* |
| map-builds | numeric domain | claimed | an area without inundation data gets no flood values at all | §1.11 `no-false-inundation-all-clear` | *(documented, README § Files)* |
| map-builds | failure atomicity | unresolved | contour files replace the result only when complete and verified; whether other interrupted downloads may leave cache files that a later build reuses | §1.18 Q17 | *(inferred, Q17)* |
| map-builds | recursive/cyclic topology | N/A | sites are CSV rows; tiles and shapes are read by libraries | §1.9 | *(assumption, Q16)* |
| map-builds | callback execution | disclaimed | manifests name the sources and areas, trusted like code | §1.12 `tool-not-a-sandbox` | *(assumption, Q15)* |
| map-builds | serialization/reconstruction | disclaimed | OSM, PMTiles, PNG and shapefile readers are relied on as they are | §1.12 `source-parser-safety` | *(assumption, Q16)* |
| map-builds | reference lifecycle | claimed | the contour build stops when GSI's file changed since the manifest's date | §1.11 `contours-source-date-pinned` | *(documented, README § Contour lines)* |
| map-builds | concurrency/reentrancy | N/A | height tiles are fetched in parallel threads, then used by one process | §1.5 | *(assumption, Q4)* |
| map-builds | resource complexity | disclaimed | OSM extracts and tiles have no size limit of their own | §1.12 `source-parser-safety` | *(assumption, Q16)* |
| map-builds | x-untrusted-source-documents | disclaimed | sites, roads, heights and inundation are taken as the sources publish them | §1.12 `source-site-integrity` | *(assumption, Q11)* |
| published-files | numeric domain | claimed | every file is fixed by its size and SHA-256 in a signed record | §1.11 `files-pinned-by-signed-hash` | *(documented, README § How the app trusts a file)* |
| published-files | failure atomicity | disclaimed | a carrier or a release can hold back a newer catalog; the status only makes it visible | §1.12 `held-back-updates` | *(documented, app docs/distribution.md § Freshness: publisher status)* |
| published-files | recursive/cyclic topology | N/A | the reader parses records and catalogs with its own limits | §1.9 | *(documented, app threat-model.md §1.11)* |
| published-files | callback execution | unresolved | whether a built SQLite or map file holds only data (no triggers, views or other code a reader might run) | §1.18 Q18 | *(inferred, Q18)* |
| published-files | serialization/reconstruction | claimed | records are signed over their canonical JSON; any copy verifies the same | §1.11 `files-pinned-by-signed-hash` | *(documented, README § How the app trusts a file)* |
| published-files | reference lifecycle | claimed | revocations and withdrawals travel inside Lychnion's signed status in every catalog | §1.11 `catalog-complete` | *(documented, README § Status)* |
| published-files | concurrency/reentrancy | N/A | static files | §1.7 | *(documented, README § Mirrors)* |
| published-files | resource complexity | N/A | sizes are fixed by the signed record; limits are the reader's | §1.9 | *(documented, app threat-model.md §1.7)* |
| published-files | x-version-immutability | unresolved | whether a published version is never changed or removed, and how that is kept | §1.18 Q19 | *(inferred, Q19)* |
| release-path | numeric domain | N/A | no numeric input | §1.7 | *(documented, .github/workflows/ci.yml job tools)* |
| release-path | failure atomicity | N/A | CI only checks; it writes nothing that ships | §1.7 | *(documented, .github/workflows/ci.yml permissions)* |
| release-path | recursive/cyclic topology | N/A | no structured input of its own | §1.7 | *(documented, .github/workflows/ci.yml job tools)* |
| release-path | callback execution | claimed | a pull request's code runs in CI with a read-only token and no secrets | §1.11 `no-private-key-in-repo-or-ci` | *(documented, .github/workflows/ci.yml permissions)* |
| release-path | serialization/reconstruction | claimed | every record, attestation and key statement on a pull request is verified before merge | §1.11 `main-needs-green-ci` | *(documented, .github/workflows/ci.yml job tools)* |
| release-path | reference lifecycle | disclaimed | deleting or rolling back a record, attestation or key statement passes CI | §1.12 `history-append-only` | *(documented, app docs/key-custody.md § Rules for the root)* |
| release-path | concurrency/reentrancy | N/A | a newer push cancels the older run of the same branch | §1.7 | *(documented, .github/workflows/ci.yml concurrency)* |
| release-path | resource complexity | N/A | the job stops after 10 minutes | §1.7 | *(documented, .github/workflows/ci.yml job tools)* |
| release-path | x-version-immutability | claimed | release tags can never be moved or deleted | §1.11 `main-needs-green-ci` | *(documented, app docs/key-custody.md § Accounts and releases)* |

## 1.8 Assumptions and guarantees about outputs

| Output channel | Component | Taint | Downstream must not assume | Provenance |
| --- | --- | --- | --- | --- |
| Signed records in `records/` and in catalogs | `signing`, `published-files` | Signed by a key Lychnion trusts that holds the item's scope; the content is what the build made from its sources | That the content is correct, complete or current (`signed-means-built`) | *(documented, README § How the app trusts a file)* |
| Package files (`.sqlite`): passages, headings, sources, alerts, vectors, translations | `package-builds` | Exactly as untrusted as the source pages they come from; no filtering. Each sentence of a Japanese safety line is in its source | That the passages are free of text that steers a language model, or that the English safety line is official | *(assumption, Q13)* |
| Map files: sites, base map, contours, routes, inundation tiles | `map-builds` | As untrusted as the open data they come from. A routes file without inundation data has no flood array | That the sites are current, or that an area without inundation data is safe from tsunamis | *(documented, README § Tsunami inundation areas)* |
| `catalog.json`: `base`, `urls`, `mirrors`, `refresh` | `published-files` | Not signed; addresses only | That an address is the right one; readers check the signed hash | *(documented, README § Mirrors)* |
| Lychnion's status in each catalog | `signing`, `published-files` | Signed; lists the newest versions, Lychnion's key statements and withdrawn attestations | That a reader got the newest status: a carrier can hold the whole status back | *(documented, app docs/distribution.md § Freshness: publisher status)* |
| Attestations in `attestations/` and in catalogs | `signing` | Signed by a key with the attestations scope; the ownership check behind it is a person's | That the publisher's guides are correct or safe (`attestation-is-a-persons-check`) | *(documented, app docs/attestations.md § What an attestation does, and what it never does)* |
| `keys/lychnion.json` | `root-key` | Each statement signed by a key in Lychnion's chain | That the list is complete: an older, validly signed file would drop a revocation | *(documented, app docs/key-custody.md § Rules for the root)* |
| The root's backup file on a stick | `root-key` | Encrypted; carries no ready-made revocation | That it is safe from offline guessing with a weak passphrase | *(documented, README § The offline root)* |
| `keygen --1password` output | `root-key` | A 1Password item with the private seed, piped to `op item create` | That it is safe to show or save: it is the key | *(documented, tool/records.dart header comment)* |
| Tool output on the terminal | `root-key`, `signing` | Public keys, paths and counts; never the private seed or a stray argument | Promised: no secret appears (`key-never-shown`) | *(documented, tool/records.dart _readKey doc comment)* |
| CI job summary: translation reports | `release-path` | Text of the repository's own translation files, at most 900,000 bytes | That it is reviewed text | *(documented, .github/workflows/ci.yml translation reports step)* |

## 1.9 Assumptions about dependencies

| Dependency | Relied on for | Violation routed |
| --- | --- | --- |
| `lychnion_format` from `lychnion/lychnion`, pinned to a commit on its `main` | records, key statements, statuses, attestations, catalogs and key backups: the same code the app runs | the app repository; `OUT-OF-MODEL: dependency-contract` |
| `cryptography`, `crypto` (Dart) | Ed25519 for grant countersignatures; SHA-256 of files | upstream |
| PDFKit, Vision, `textutil` (macOS) | text from PDF and Word sources | upstream |
| Python standard library: `urllib`, `html.parser`, `sqlite3`, `csv` | fetching, HTML to text, writing package and site files | upstream |
| `pmtiles` command | extracting and converting base maps and contours | upstream |
| `osmium`, `shapely`, `pyshp`, `Pillow` | reading OSM, shapes, height tiles; drawing inundation tiles | upstream |
| `sqlite3` command | reading the version and notice of a built package | upstream |
| GitHub Actions: `checkout`, `setup-dart`, `setup-python`, pinned by commit | the CI job | upstream |

The tools treat these as trusted code. The Dart packages are pinned by
`pubspec.lock`, and `lychnion_format` by a commit on the app's `main`
*(documented, README § How packages are made)*. Dependabot offers
updates weekly, 14 days after a release *(documented,
.github/dependabot.yml header comment)*. The Python packages for map
builds and the `pmtiles` command are installed without a pinned version
*(assumption, Q21)*. A defect in a dependency, reached by conformant use,
goes upstream; feeding a dependency an unchecked file is in model
*(assumption, Q16)*.

## 1.10 Adversary model

| Actor | In scope? | Capabilities held | Capabilities excluded | Goals | Provenance |
| --- | --- | --- | --- | --- | --- |
| Contributor with a pull request | yes | Propose any change to tools, manifests, snapshots, translations, records, attestations or key statements; run code in the CI job | Merging; signing; reading secrets (there are none in CI); starting a release | Get a change into a root session or a release, drop a revocation or withdrawal | *(documented, app docs/key-custody.md § When a key is lost or stolen)* |
| Applicant for an attestation | yes | Put any publisher name, key, titles and address into the public issue form | Changing the body's official website | Get a key attested as a public body's | *(documented, app docs/attestations.md § How Lychnion checks)* |
| Operator of a source host, or a network path to it | yes | Serve any bytes to a build: text, PDFs, CSV, tiles, OSM data | Signing; changing what a build already cached or a snapshot in `main` | Get false text, a false safety line or false map data signed by Lychnion | *(assumption, Q11)* |
| Carrier of published files (mirror, stick, base, node, release host) | yes | Serve any bytes, old catalogs and files; hold anything back | Signing records, statuses or statements | Install a changed file; keep phones on old data | *(documented, README § How the app trusts a file)* |
| Finder of a root stick | yes | The encrypted backup file | The passphrase | Sign or revoke as Lychnion | *(documented, README § The offline root)* |
| Holder of a stolen everyday key, root, 1Password, GitHub account or Mac | no | Sign as Lychnion; merge code | — | — | *(documented, app threat-model.md §1.3)* |
| GitHub, 1Password, Apple, Hugging Face as platforms | no | Run the services the tools rely on | — | — | *(assumption, Q21)* |
| The maintainer | no | Everything | — | — | *(documented, app threat-model.md §1.10)* |

## 1.11 Security properties the project provides

- **`key-never-shown`** (`root-key`, `signing`): the tools never print,
  log or write a private seed: the key comes on stdin or from an
  encrypted backup; read errors name neither the text nor the file; a
  stray argument to a command that reads a key is not shown
  (`tool/records.dart:179`); `keygen --1password` pipes the seed into a 1Password item; no private key is in
  the repository. *Violation symptom*: info-leak. *Tier*:
  security-critical. *Voided by*: `keygen` without `--1password` prints
  the bare seed (`tool/records.dart:264`); `--key FILE` with a plain seed
  file reads the key from disk (`tool/records.dart:227`); both are §1.6
  variants. *(documented, tool/records.dart _readKey doc comment)*
- **`root-backup-protection`** (`root-key`): the root's backup opens only
  with its passphrase (at least 12 characters, Argon2id at the most the
  app reads, 128 MiB and 4 passes) and carries no ready-made revocation,
  so a finder of a stick can neither sign nor revoke. `backup` never
  overwrites a file, writes a `.part` file, opens it again and only then
  names it (`tool/records.dart:2008`); on failure it removes the `.part`
  file, or says to delete it by hand when that fails
  (`tool/records.dart:2039`). A backup is opened only as a small regular
  file of at most 64 KiB (`tool/records.dart:1778`). The passphrase is
  read only from the terminal, without echo, key by key; typed-ahead
  input is dropped, and Ctrl-C, Ctrl-D and special keys cancel
  (`tool/records.dart:1818`). *Violation symptom*:
  info-leak. *Tier*: security-critical. *Voided by*:
  `LYCHNION_PASSPHRASE_FILE` with `LYCHNION_TEST=1` reads the passphrase
  from a file (`tool/records.dart:1827`); tests only (§1.6). *(documented,
  README § The offline root)*
- **`grant-checks`** (`root-key`): `grant` signs nothing unless the
  request grants exactly the `--expect-key` key, names the key given as
  its root, lists only grantable scopes (never `keys`), carries a valid
  countersignature of the new key, and the grant counts after the
  statements already in `keys/lychnion.json`. `revoke-key` refuses the
  root itself (`tool/records.dart:1678`) and a key the current root did
  not grant (`tool/records.dart:1718`, the statement must count). *Violation
  symptom*: integrity-bypass. *Tier*: security-critical. *Voided by*:
  nothing for `keys/lychnion.json`: a test root (`--public-key`) is
  refused for that file (`tool/records.dart:1505`), and every statement
  is written through one function (`tool/records.dart:1708`, its count
  check at `tool/records.dart:1716`). Search:
  `grep -n "_addStatement(" tool/records.dart` shows its definition and
  the two calls in `grant` and `revoke-key`. *(documented, README § The
  root and the everyday key)*
- **`keys-file-checked`** (`root-key`, `signing`, `release-path`): every
  command reads `keys/lychnion.json` next to the tool, wherever it runs
  from, and stops when an entry is not a valid statement or was made by
  a key that Lychnion's root and its grants and replacements do not lead
  to; CI runs `check-keys` on every pull request. What counts follows the
  app's rules: a former root's grants lapse, a revoked key's statements
  stop counting. *Violation symptom*: integrity-bypass. *Tier*:
  security-critical. *Voided by*: a missing file means no statements
  (`tool/records.dart:1430`), which is the repository's state at
  `113569f`: the file does not exist on `main`; the review of a pull request that deletes
  it is the guard, and a rollback is §1.12 `history-append-only`.
  *(documented, README § The root and the everyday key)*
- **`sign-checks`** (`signing`): `sign` signs only with a key Lychnion
  trusts that holds the scope of the item's kind, and `safety-lines` too
  for a package; it refuses a version lower than the newest signed one,
  the same version with other content, a package whose built version
  differs from the items file, and contours whose area differs from their
  map's newest record. A record that does not verify, also one of a
  revoked key, stops `sign`, `catalog` and `check-records`. *Violation
  symptom*: bad-data-accepted. *Tier*: security-critical. *Voided by*:
  `--public-key K` trusts `K` as Lychnion for that run
  (`tool/records.dart:312`), a §1.6 variant whose records fail CI and the
  app; a record file removed from `records/` is no longer seen, so its
  version no longer blocks a lower one (`tool/records.dart:471`).
  *(documented, README § The root and the everyday key)*
- **`catalog-complete`** (`signing`, `published-files`): Lychnion's
  catalog always carries Lychnion's signed status, every key statement
  of `keys/lychnion.json` and `--keys`, and every attestation in
  `attestations/`. It is written only when all of them fit in 2 MB; it
  stops at any entry in `attestations/` that is not a valid
  `<publisher>/<signed time>.json` at its own path (a link, a renamed
  copy), at a status key Lychnion does not trust, and, when it signs the
  status (`--key`), at an items file newer than the signed records
  (`tool/records.dart:723`); without `--key` it only prints a note. This
  holds also when `--public-key`
  names the built-in root, however spelled. *Violation symptom*:
  integrity-bypass. *Tier*: security-critical. *Voided by*: `--no-status`
  (`tool/records.dart:686`), `--no-attestations`
  (`tool/records.dart:708`), and `--public-key` naming any key other than
  the built-in root, which leaves out the attestations and Lychnion's key
  statements (`tool/records.dart:659` decides; attestations left out at
  `tool/records.dart:699`, key statements not counted at
  `tool/records.dart:346`), all §1.6 variants; a stale
  clone is §1.12 `stale-checkout`. *(documented, README § Status)*
- **`release-gate`** (`signing`): `verify --release` fails a catalog that
  has no status of Lychnion's, whose status is signed more than a day
  ahead of the clock, that holds a record newer than its status, or whose
  records, attestations or statuses do not verify; it takes only the key
  statements the catalog carries. *Violation symptom*: bad-data-accepted.
  *Tier*: security-critical. *Voided by*: nothing once it runs; the
  status check is at `tool/records.dart:960`. But nothing runs it for the
  key holder: `grep -rn -- "--release" .github tool/*.sh` has 0 hits, and
  the release steps in the README end with it *(documented, README § How
  packages are made)*. *(documented, README §
  Status)*
- **`attest-checks`** (`signing`): `attest` writes an attestation only
  when it is signed by a key Lychnion trusts with the `attestations`
  scope and the app would accept it; it refuses a method not written
  down, a check date in the future, a second withdrawal, and a file not
  newer than the publisher's newest; the values come from a JSON file,
  never the command line. *Violation symptom*: bad-data-accepted. *Tier*:
  security-critical. *Voided by*: nothing in the tool: the method list is
  fixed (`tool/records.dart:1210`) and the signer is checked before the
  file is written (`tool/records.dart:1277`). Whether the key belongs to
  the body is a person's check (§1.12
  `attestation-is-a-persons-check`). *(documented, README §
  Attestations)*
- **`export-only-matching`** (`signing`): `export` copies a file into a
  static node only when its size and SHA-256 match its verified record,
  and carries the records unchanged. *Violation symptom*:
  bad-data-accepted. *Tier*: correctness-only. *Voided by*: nothing; the
  copy follows the hash check (`tool/records.dart:842`). *(documented,
  README § Mirrors)*
- **`safety-line-in-source`** (`package-builds`): a package build fails
  unless every sentence of each fixed safety line's Japanese text appears
  in its source's extracted text, ignoring white space. It does not check
  the order of the sentences, the English text or the trigger words.
  *Violation symptom*: x-unsourced-safety-line. *Tier*: security-critical.
  *Voided by*: nothing turns the check off
  (`tool/build_package.py:260`). It checks the source as fetched: a
  `snapshot` source against the saved text in `main`
  (`tool/build_package.py:71`), a downloaded one against the first copy
  in `build/package-cache/`, which is never fetched again
  (`tool/build_package.py:78`). *(documented, tool/build_package.py
  docstring)*
- **`translation-numbers-checked`** (`package-builds`): a package with
  translations builds only when every passage has a stored translation
  whose numbers and units match its original; degree, negation and
  urgency words are flagged for the reviewer; `reviewed` is set by a
  person, never by a tool. *Violation symptom*: wrong-output. *Tier*:
  correctness-only. *Voided by*: an `accept` entry with a reason, made
  for that exact translation text (`tool/check_translations.py:624`).
  *(documented, README § Translations)*
- **`vectors-match-passages`** (`package-builds`): vectors are added to a
  package only when their count matches its passages, and a merged cache
  is split only when its ids and versions match the packages given;
  nothing is written when a check fails. *Violation symptom*:
  wrong-output. *Tier*: correctness-only. *Voided by*: nothing.
  *(documented, tool/split_vectors.py docstring)*
- **`no-false-inundation-all-clear`** (`map-builds`): an area without
  tsunami inundation data gets a routes file with no flood array
  (version 2), so the app shows no tsunami information there rather than
  "outside the inundation area". *Violation symptom*:
  x-false-all-clear. *Tier*: security-critical. *Voided by*: nothing; the
  writer picks the version from the data (`tool/routes_format.py:17`).
  *(documented, README § Files)*
- **`contours-source-date-pinned`** (`map-builds`): the contour build
  stops when GSI's file has another date than the manifest records, and
  replaces the result only with a complete, verified file. *Violation
  symptom*: wrong-output. *Tier*: correctness-only. *Voided by*: nothing
  (`tool/contours.py:246`, `tool/contours.py:277`). *(documented, README
  § Contour lines)*
- **`files-pinned-by-signed-hash`** (`published-files`): every file a
  Lychnion record names is fixed by its size and SHA-256 in the signed
  record, so a copy from anywhere is as good as the original; the
  catalog only says where to look. *Violation symptom*:
  integrity-bypass. *Tier*: security-critical. *Voided by*: a file hosted
  elsewhere whose size and hash were entered by hand
  (`tool/records.dart:594`, §1.7, Q9); for every local file `sign`
  hashes the file itself (`tool/records.dart:602`). Readers do the check
  (app threat-model.md §1.11 `signed-install-only`). *(documented, README § How the app trusts a
  file)*
- **`no-private-key-in-repo-or-ci`** (`release-path`, `root-key`): no
  private key is in the repository or on any server; CI runs with a
  read-only token, no secrets and no stored credentials, and signs
  nothing. *Violation symptom*: info-leak. *Tier*: security-critical.
  *Voided by*: nothing. Search: `grep -rnE 'secrets\.|op read|--key -'
  .github` has 0 hits. *(documented, README § How the app trusts a
  file)*
- **`main-needs-green-ci`** (`release-path`): `main` changes only through
  a pull request whose check "Tools (analyze, check records)" passed:
  every record, attestation and key statement verifies, and the tool
  tests and translation checks pass. The check need not run on the
  merged state: the ruleset does not require a pull request to be up to
  date with `main` (§1.6). Release tags can never be moved or
  deleted. *Violation symptom*: integrity-bypass. *Tier*:
  security-critical. *Voided by*: nothing in this repository:
  `grep -rn bypass .github` has 0 hits. The rule lives in the GitHub
  ruleset, where the maintainer, as admin, can merge past the checks
  (§1.6). *(documented, app docs/key-custody.md §
  Accounts and releases)*

### Worked routing examples

| Reported | Sink | Attacker needs | Symptom | Routes to | Licensed by |
| --- | --- | --- | --- | --- | --- |
| A `--public-key` value with Lychnion's key plus extra spaces builds Lychnion's catalog without its status (fixed) | `records.dart catalog` | none; the key holder's own run | integrity-bypass | `VALID` | `catalog-complete` |
| A mirror serves a changed file under the catalog's unsigned address | `catalog.json` `urls` | control of a mirror | integrity-bypass | `KNOWN-NON-FINDING` **(closed)** | `unsigned-catalog-addresses` |
| A merged pull request deletes a revocation from `keys/lychnion.json` and CI passes | `check-keys` in CI | a pull request the maintainer merges | integrity-bypass | `BY-DESIGN: property-disclaimed` **(closed)** | `history-append-only` |
| A compromised city page serves false steps, and the build signs them | `build_package.py fetch` | control of a source host | bad-data-accepted | `BY-DESIGN: property-disclaimed` **(escalated)** | `source-site-integrity` (assumption, Q11) |

Row 2 shows the precedence: the §1.15 entry matches first and cites
`files-pinned-by-signed-hash`. Row 4 shows the closure constraint: the
disclaimer is an **assumption**, so under `strict` it escalates.

## 1.12 Security properties the project does *not* provide

| ID | The project does not provide | Conditions / boundary | Tier | False friend? | Provenance |
| --- | --- | --- | --- | --- | --- |
| `signed-means-built` | Correct, complete or current content in what Lychnion signs | A signature says Lychnion built and signed these bytes from its sources; nothing about truth | security-critical | **yes** | *(documented, app threat-model.md §1.12)* |
| `source-site-integrity` | Detection of a compromised, spoofed or changed source page or data file at build time | Sources are fetched over https once and cached; nothing pins their bytes; safety lines are still checked against what was fetched | security-critical | no | *(assumption, Q11)* |
| `built-files-unreviewed` | A person's review of the built files before they are signed | Built files are not in git; manifests, snapshots and translations are reviewed in pull requests | security-critical | no | *(assumption, Q12)* |
| `model-steering-text` | Filtering of source text that steers a language model | The app trusts Lychnion's packages; passages are as the source wrote them | security-critical | no | *(assumption, Q13)* |
| `translation-correctness` | Correct translations, or a person's review of every passage before release | Translations are made by a model; numbers are checked; the package says how many passages were reviewed | security-critical | **yes** | *(documented, README § Translations)* |
| `history-append-only` | A check that records, attestations and key statements are only ever added | A pull request that deletes or rolls one back passes CI; the review and the key holder's file hash are the guards | security-critical | no | *(documented, app docs/key-custody.md § Rules for the root)* |
| `stale-checkout` | An error when Lychnion's catalog is built from an old clone | It then leaves out what was merged meanwhile, a withdrawal too; `git pull` first | security-critical | no | *(documented, README § Attestations)* |
| `attestation-is-a-persons-check` | Proof by the tools that a key belongs to the body named | The tools check form and signer only; the person compares the whole key on the body's official website | security-critical | **yes** | *(documented, app docs/attestations.md § How Lychnion checks)* |
| `root-rule-not-enforced` | A check that the root signs only key statements | A rule until an app update limits the built-in key to `keys`; today the root can sign data | security-critical | no | *(documented, app docs/key-custody.md § The keys)* |
| `root-passphrase-guessing` | Resistance of a found root backup to guessing a weak passphrase | As strong as the passphrase; where the sticks are kept is the key holder's. The app model's ID is `backup-passphrase-and-storage` | security-critical | no | *(documented, app threat-model.md §1.12)* |
| `tool-not-a-sandbox` | Isolation of the tools from the rest of the Mac | They run with the maintainer's rights and read any path or address a manifest or option names | security-critical | no | *(assumption, Q15)* |
| `source-parser-safety` | Safety of PDFKit, Vision, `textutil`, `osmium`, `pmtiles`, Pillow and `pyshp` on crafted files, and size limits on downloads | Defects go upstream; downloads have a timeout only | security-critical | no | *(assumption, Q16)* |
| `map-data-currency` | Current or complete sites, roads, heights or inundation areas | As the sources publish them; inundation is the assumed largest tsunami; no data says nothing about the risk | security-critical | **yes** | *(documented, README § Tsunami inundation areas)* |
| `held-back-updates` | Delivery of the newest catalog, revocation or withdrawal | Any carrier can hold back; the status makes it visible and never blocks | security-critical | no | *(documented, app docs/distribution.md § Freshness: publisher status)* |
| `signing-clock` | Signing times checked against a clock other than the signing computer's | `attest` refuses a time not after the newest file; readers ignore a status more than a day ahead | correctness-only | no | *(documented, README § Attestations)* |
| `unreleased-versions-change` | Permanence of a signed version that was never released | Such records were removed and signed again with other content | correctness-only | no | *(documented, git commit 4e0a0cf message)* |

Well-known attack classes left open: **poisoned sources** (a changed
official page or data file is signed as fetched, `source-site-integrity`);
**prompt injection** through source text (`model-steering-text`);
**rollback** of a revocation or withdrawal by a merged deletion
(`history-append-only`); **freeze and replay** of old releases by a
carrier (`held-back-updates`); **crafted files** against the build's
parsers (`source-parser-safety`); see also Q13 and Q16
*(assumption, Q11)*.

## 1.13 Downstream responsibilities

- **The key holder, signing**: pipe the signing key from 1Password (the
  root today, the everyday key after the move),
  never from a file; run `git pull` before `catalog`; end every release
  with `verify --release`; sign packages only with a key that holds
  `safety-lines` *(documented, README § How packages are made)*.
- **The key holder, with the root**: use the clean session with the
  network off; read the diff since the last trusted commit, above all
  `tool/`, `pubspec.yaml` and `pubspec.lock`; note the new key apart from
  the grant request; compare the `shasum -a 256` of `keys/lychnion.json`
  before committing *(documented, app docs/key-custody.md § Rules for the
  root)*.
- **The key holder, for attestations**: put the issue's values into a
  JSON file written in an editor or a quoted heredoc, never on the
  command line; compare the whole key on the body's official website
  *(documented, README § Attestations; app docs/attestations.md § How
  Lychnion checks)*.
- **The reviewer of a pull request**: treat a deleted or changed record,
  attestation or key statement as a revocation or withdrawal at risk;
  treat changes to manifests and tools as code that the next root session
  runs *(documented, app docs/key-custody.md § When a key is lost or
  stolen)*.
- **Whoever enters a hosted file**: compute its size and SHA-256 from
  the downloaded file before it goes into `items.json` *(inferred, Q9)*.
- **Other publishers using the tools**: give `--public-key` with your own
  key; check your catalog with `verify` *(documented, README § Mirrors)*.
- **Readers (the app, bases, nodes, mirror operators)**: check every
  record's signature and every file's size and hash; never trust a
  catalog address *(documented, README § How the app trusts a file)*.
- **Users of the data**: follow official warnings and your city's
  instructions first *(documented, README § No warranty)*.

## 1.14 Known misuse patterns

- **Building Lychnion's catalog from a stale clone.** It leaves out a
  withdrawal merged meanwhile, without an error. Run `git pull` first
  *(documented, README § Attestations)*.
- **Pasting issue text into a command.** A pasted `$(...)` or backtick
  runs in the shell that pipes the key. Use `--from` with a JSON file
  *(documented, README § Attestations)*.
- **Uploading a `--no-status` catalog.** It prints "NO STATUS: not for
  release"; `verify --release` fails it *(documented, README § Status)*.
- **Signing data with the root by habit.** The root is for key
  statements only, by rule *(documented, app docs/key-custody.md § Rules
  for the root)*.
- **Revoking a key that was not lost or stolen.** Everything it signed
  stops counting *(documented, README § The offline root)*.
- **Saving a key or passphrase to a file** to make a run easier
  *(documented, README § How packages are made)*.

## 1.15 Known non-findings (recurring false positives)

| ID | Components | Symptom / attack class | What gets reported | Conditions for an exact match | Discharged by | Provenance |
| --- | --- | --- | --- | --- | --- | --- |
| `unsigned-catalog-addresses` | `published-files` | integrity-bypass | "The catalog's `base`, `urls` and `mirrors` are not signed, so files can be swapped" | The changed address serves bytes whose size or SHA-256 differs from the signed record | `files-pinned-by-signed-hash` | *(documented, README § Mirrors)* |
| `replaceable-release-assets` | `published-files` | integrity-bypass | "GitHub release assets can be replaced, so a release file can be swapped" | The replaced asset is a file a signed record names | `files-pinned-by-signed-hash` | *(documented, README § How the app trusts a file)* |
| `pull-request-code-in-ci` | `release-path` | info-leak | "A pull request runs its own code in CI and could steal the token or keys" | The job is the `tools` job with its read-only token and no secrets | `no-private-key-in-repo-or-ci` | *(documented, .github/workflows/ci.yml permissions)* |

## 1.16 Conditions that would change this model

- The move of the root finishing: the root's 1Password item deleted,
  data signed with the everyday key, and the first grant written to
  `keys/lychnion.json` (changes §1.5 "Current state of the keys").
- Data releases signed with the everyday key, and the app update that
  limits the built-in key to `keys` (changes `root-rule-not-enforced`).
- Stage 2 or 3 of lychnion/lychnion#118: more key holders, several
  signatures, a public log, releases built in CI.
- A CI check that records, attestations and key statements are only ever
  added (changes `history-append-only`).
- Releases or signing moved into CI, or a secret added to CI.
- A required approving review, or a second maintainer.
- A `replace` command for the root in `tool/records.dart`.
- A new source kind or parser in the builds, or pinned hashes of sources.
- Other publishers' data, or models from anyone but Lychnion, signed
  here.
- A §1.6 default that changes, or a new `records.dart` command.
- A report that cannot be routed to one §1.17 disposition.

## 1.17 Triage dispositions

| Disposition | Meaning | Licensed by |
| --- | --- | --- |
| `VALID` | Violates a §1.11 property through an in-scope actor and input. | §1.11, §1.7, §1.10 |
| `VALID-HARDENING` | No property violated, but a §1.14 misuse is easy to prevent. | §1.14 |
| `OUT-OF-MODEL: trusted-input` | Needs control of an input §1.7 marks trusted. | §1.7 |
| `OUT-OF-MODEL: adversary-not-in-scope` | Needs a capability §1.10 excludes. | §1.10 |
| `OUT-OF-MODEL: unsupported-component` | Lands in out-of-scope code (§1.3). | §1.3 |
| `OUT-OF-MODEL: non-default-build` | Needs a §1.6 configuration marked unsupported or tests only. Non-default alone is not enough. | §1.6 |
| `OUT-OF-MODEL: dependency-contract` | A dependency broke its own contract; use was conformant. Forward upstream. | §1.9 |
| `BY-DESIGN: property-disclaimed` | Concerns a property §1.12 disclaims. | §1.12 |
| `KNOWN-NON-FINDING` | Matches a §1.15 entry exactly. | §1.15 |
| `MODEL-GAP` | Fits none of the above; triggers §1.16. | §1.16 |

**Precedence — first matching rule wins.**

1. Exact §1.15 match → `KNOWN-NON-FINDING`.
2. Out-of-scope §1.3 component → `OUT-OF-MODEL: unsupported-component`.
3. Unsupported §1.6 configuration → `OUT-OF-MODEL: non-default-build`.
4. Conformant use of a dependency that broke its own §1.9 contract →
   `OUT-OF-MODEL: dependency-contract`.
5. Needs control of a §1.7 trusted input → `OUT-OF-MODEL: trusted-input`.
6. Needs an excluded §1.10 capability →
   `OUT-OF-MODEL: adversary-not-in-scope`.
7. Concerns a §1.12 disclaimed property → `BY-DESIGN: property-disclaimed`.
8. Violates a §1.11 property → `VALID`; otherwise an easy-to-prevent §1.14
   misuse may be `VALID-HARDENING`.
9. No unique conclusion → `MODEL-GAP`.

**Closure constraint.** A disposition that closes a report against the
reporter (`OUT-OF-MODEL: *`, `BY-DESIGN: *`, `KNOWN-NON-FINDING`) needs a
**documented** or **maintainer** licensing claim.

- An **inferred** claim only escalates, under either policy.
- This model is `strict`, so an **assumption** also only escalates. Under
  `relaxed` it could provisionally close a low-blast-radius route.
- **Security-critical floor.** An **assumption** never licenses
  `KNOWN-NON-FINDING`, a security-critical `property-disclaimed` or
  `dependency-contract`.
- **Silence floor.** A §1.12 disclaimer that rests only on the docs being
  silent never closes a security-critical report. The disclaimers tagged
  **assumption** above rest on code reading, not on a stated limit, and
  escalate until answered.
- `VALID` and `MODEL-GAP` are not closes.

Record each outcome as `closed`, `provisional` or `escalated`. An
escalated finding keeps its disposition and goes to the maintainer; it is
not a `MODEL-GAP`.

## 1.18 Open questions for the maintainers

Wave 1: scope, intended use, configuration support, side effects and
reporting.

- **Q1** — We believe one model covers the whole repository: the six
  families in §1.2. Tool tests (`tool/test_*`), `.serena/` and `.claude/`
  are out, and so are the helpers that only read local files
  (`pdf_sections.py`, `check_areas.py`, `regions.py`,
  `routes_format.py` as a reader). The app, the node and
  `lychnion_format` are the app model's.
  - Proposed answer: yes, as listed.
  - Lands in: §1.2, §1.3, §1.7 coverage note.
- **Q2** — We believe only the maintainer runs `sign`, `catalog`,
  `attest` and the root commands for Lychnion, on the maintainer's Mac;
  contributors act only through pull requests and the issue form; other
  publishers may run `export`, `verify` and `catalog --public-key` for
  their own catalogs.
  - Proposed answer: yes.
  - Lands in: §1.2, §1.10.
- **Q3** — We believe support stance, not defaultness, decides scope.
  `--no-attestations` and `keygen` without `--1password` are not for
  Lychnion's releases or keys (tests and other uses only), like
  `--no-status`, `LYCHNION_PASSPHRASE_FILE` and `--keys-file`, so a
  report that needs one closes as `OUT-OF-MODEL: non-default-build`.
  - Proposed answer: yes for both.
  - Lands in: §1.6.
- **Q4** — We believe the §1.5 inventory is complete and deliberate:
  outbound HTTPS only in builds, the child processes listed, three
  environment variables, terminal mode changes only in the prompt, files
  written only in `build/`, `records/`, `attestations/`,
  `keys/lychnion.json` and `--out` paths, no telemetry and no sockets.
  - Proposed answer: yes; keep it that way.
  - Lands in: §1.5, the matrix rows for callbacks and concurrency.
- **Q5** — We believe reports go through GitHub private vulnerability
  reporting on this repository or the app's `SECURITY.md` channels, and
  this repository gets a short `SECURITY.md` that links this model once
  this wave is answered.
  - Proposed answer: yes.
  - Lands in: §1.1.
- **Q6** — We believe that where the README or the app's docs and the
  code disagree, this model describes the code, and the difference is a
  candidate issue (`docs/threat-model-notes.md`).
  - Proposed answer: yes.
  - Lands in: §1.2.

Wave 2: keys, signing and attestations.

- **Q7** — Stolen keys, accounts and computers are out of model, as the
  app model documents. We believe the tools' own key protections
  (`key-never-shown`, `root-backup-protection`, `grant-checks`) are in
  model at security-critical.
  - Proposed answer: yes.
  - Lands in: §1.3, §1.11.
- **Q8** — `catalog --public-key` with a key Lychnion granted (the
  everyday key) is treated as another publisher's catalog today: no
  attestations and no Lychnion key statements; the status is still
  signed. We believe it should count as Lychnion's
  catalog, like the root however spelled, so a report about it is
  `VALID`.
  - Proposed answer: claim it under `catalog-complete`.
  - Lands in: §1.6, §1.11.
- **Q9** — We believe the size and SHA-256 of files hosted elsewhere
  (the models on Hugging Face) are entered by hand in `items.json` and
  that the tools never fetch the file to check them; the key holder
  computes them from the downloaded file.
  - Proposed answer: yes; a trusted input with that obligation.
  - Lands in: §1.7, §1.13.
- **Q10** — We believe a release is uploaded from the maintainer's Mac
  (files and `catalog.json`), `verify --release` is its only gate, and
  release assets may be replaced by the admin because readers check the
  signed hashes.
  - Proposed answer: yes.
  - Lands in: §1.4, §1.11 `release-gate`, §1.15.

Wave 3: builds from outside sources.

- **Q11** — We believe a compromised, spoofed or changed source page or
  data file is not detected: the build takes what the host serves over
  https once, and Lychnion then signs it. The safety-line check still
  holds against what was fetched.
  - Proposed answer: a security-critical disclaimer; the operator of a
    source host is an in-scope actor whose goal it covers.
  - Lands in: §1.10, §1.12 `source-site-integrity`.
- **Q12** — We believe no person reviews the built files (passages, map
  data) before they are signed; only manifests, snapshots and
  translations are reviewed in pull requests.
  - Proposed answer: a security-critical disclaimer, or name the review
    if there is one.
  - Lands in: §1.12 `built-files-unreviewed`, §1.13.
- **Q13** — We believe text in a source that steers the app's language
  model is not filtered, and Lychnion's packages are trusted by the app.
  - Proposed answer: a security-critical disclaimer.
  - Lands in: §1.8, §1.12 `model-steering-text`.
- **Q14** — The safety-line check compares each sentence of the
  Japanese text, white space ignored, with the cached or saved source; it
  does not check order, the English text or the trigger words. We believe
  that is the whole promise.
  - Proposed answer: yes.
  - Lands in: §1.11 `safety-line-in-source`.
- **Q15** — We believe manifests, the items file and tool options are
  trusted like code: they may name any address, path or pattern, and the
  tools run with the maintainer's rights; they are not a sandbox.
  - Proposed answer: yes; a security-critical disclaimer, kept by
    review.
  - Lands in: §1.7, §1.12 `tool-not-a-sandbox`.
- **Q16** — We believe the builds rely on PDFKit, Vision, `textutil`,
  `HTMLParser`, `osmium`, `pmtiles`, Pillow, `pyshp` and `shapely` as
  they are, with no size limits of their own on downloads; a crafted
  file that breaks one is `OUT-OF-MODEL: dependency-contract`.
  - Proposed answer: yes.
  - Lands in: §1.7, §1.9, §1.12 `source-parser-safety`.
- **Q17** — The contour build writes a `.part` file and replaces its
  result only when complete. Other downloads (the OSM extract, height
  tiles) are written straight into `build/map-cache/` and reused by later
  builds. We believe an interrupted download that leaves a short file is
  a defect, and every cached download should be complete or absent.
  - Proposed answer: claim "a build never reuses an incomplete download"
    as a correctness-only property.
  - Lands in: §1.7 matrix (map-builds, failure atomicity), §1.11.

Wave 4: published files and the release path.

- **Q18** — Built package and map files are read by the app's native
  code. We believe they hold only data: SQLite tables written by the
  build (no triggers or views), PMTiles and MBTiles from `pmtiles` and
  the build, and `routes.bin` from `routes_format.py`.
  - Proposed answer: claim it as a correctness-only property kept by the
    build code, or disclaim it and leave it to the app's readers.
  - Lands in: §1.7 matrix, §1.11 or §1.12.
- **Q19** — We believe a released version (one a published catalog
  named) is never changed or removed, while a signed but unreleased
  version may be removed and signed again, as in commit 4e0a0cf; the rule
  is kept by review only.
  - Proposed answer: claim it for released versions, by review.
  - Lands in: §1.7 matrix, §1.11 or §1.12.
- **Q20** — We believe merging to `main` publishes records, attestations
  and key statements to the next catalog, so the ruleset is part of the
  contract: a pull request and the "Tools" check, no approving review,
  tags never moved. Is the admin's merge past the checks supported, and
  is a required check that need not run on the merged state acceptable?
  Since CI does not check that records, attestations and key statements
  are only ever added, we propose to keep `history-append-only`
  security-critical until it does.
  - Proposed answer: admin merges only for emergencies, never for
    records, attestations or key statements; make the check strict;
    keep the disclaimer, a CI check is a follow-up.
  - Lands in: §1.6, §1.11 `main-needs-green-ci`, §1.12
    `history-append-only`, §1.16.
- **Q21** — We believe the Dart packages are pinned (lock file, a commit
  for `lychnion_format`), while the Python packages for map builds and
  the `pmtiles` command are not, and that GitHub, 1Password, Apple and
  Hugging Face are trusted platforms.
  - Proposed answer: yes; pinning the Python packages is a follow-up.
  - Lands in: §1.9, §1.10.
- **Q22** — Translations ship with the count of reviewed passages, and
  English safety lines are Lychnion's translation. We believe a package
  may ship with unreviewed translations.
  - Proposed answer: yes, with the count shown; or require review for
    safety lines.
  - Lands in: §1.12 `translation-correctness`.

Wave 5: meta.

- **Q23** — We believe the model is bound to `113569f` and is re-run at
  the next §1.16 trigger, at the first release signed with the everyday
  key, and when the plugin is upgraded.
  - Proposed answer: yes.
  - Lands in: §1.1, §1.16.
- **Q24** — We believe the triage policy is `strict` and the model may be
  used for triage before it is accepted, with escalation as a normal
  outcome; accepted needs zero **inferred** and **assumption** tags.
  - Proposed answer: yes.
  - Lands in: §1.1, §1.17.
- **Q25** — We believe one maintainer reviews every pull request, under
  the lychnion organisation's self-review rule, and no second person is
  required for records, attestations or key statements.
  - Proposed answer: yes, until stage 2 of lychnion/lychnion#118.
  - Lands in: §1.5, §1.13.

## 1.19 Machine-readable companions

`threat-model.yaml` at the repository root is a schema-v2 index bound to
the SHA-256 of this file. `threat-model.json` is a flat export of the same
model for consumers of the Alpha-Omega report schema. It is lossy and
carries no triage precedence. The JSON folds confidence into two counts:
**documented** plus **maintainer**, and **inferred** plus **assumption**.
Both are regenerated after every change to this file. Authority order:
this prose, then the YAML, then the JSON.

## Appendix: what the app model assumes of this repository

The app's accepted model states these about this repository. This model
must keep them true, or the app model must change.

| App model statement | Lands in |
| --- | --- |
| §1.8: the fixed safety line is checked against the official page at build time by lychnion-data | §1.11 `safety-line-in-source` |
| §1.3: a stolen Lychnion key, a compromised maintainer account or build machine is out of model | §1.3, §1.10 |
| §1.3: how the keys are kept is in docs/key-custody.md | §1.5, §1.13, §1.11 `key-never-shown`, `root-backup-protection` |
| §1.11 `models-lychnion-only`: only models signed by Lychnion | §1.11 `sign-checks` (the `models` scope); §1.7 hosted-file row |
| §1.11 `safety-line-lychnion-only`: alerts only from a key holding `safety-lines` | §1.11 `sign-checks` |
| §1.12 `freshness`: Lychnion's status in every catalog | §1.11 `catalog-complete`, `release-gate`; §1.12 `held-back-updates` |
| §1.12 `attestation-means-vetted`: an attestation is a label | §1.12 `attestation-is-a-persons-check` |
| §1.11 `key-statement-verification`: grants only by a current root, never of `keys` | §1.11 `grant-checks`, `keys-file-checked` |
