# Security

This repository holds the signed records, keys, attestations and tools
behind the data the Lychnion app downloads. A security problem here can
reach every phone that installs the data, so please tell us privately
first.

## Report a problem

Use GitHub's private reporting:
[Report a vulnerability](https://github.com/lychnion/lychnion-data/security/advisories/new).
Please do not open a public issue.

No GitHub account? Write to
[hello@lychnion.com](mailto:hello@lychnion.com) instead. Email is not
end-to-end encrypted: describe the problem and how to reach you, and we
will arrange a safer way to send the full details.

Say what you found, how to reproduce it, and which commit or data release
you used. We will answer as soon as we can and tell you before anything
is made public.

## In scope

- **Signing and keys:** a tool that shows or writes a private key, signs
  with a key that lacks the right scope, signs a lower version, or accepts
  a grant or key statement it should refuse.
- **Catalogs and releases:** a catalog of Lychnion's that leaves out its
  status, a key statement or an attestation; a released version that
  changes.
- **Builds:** a safety line that is not in the source copy it was
  built from; map data that tells people an area is outside a tsunami
  inundation area when there is no data for it.
- **CI:** a pull request that can reach a secret or merge without the
  required checks.

Out of scope: wrong or outdated content in an official source (open a
normal issue), stolen keys or accounts, and problems in the app itself
(report those to [lychnion/lychnion](https://github.com/lychnion/lychnion/security/advisories/new)).

## Threat model

The full contract is in [threat-model.md](threat-model.md): what this
repository protects, what it leaves to others, and how a report is
triaged. The lists above are a short summary; where they differ, the
threat model wins.
