#!/bin/bash
# End-to-end test of grant-request / grant / check-keys / sign / revoke-key
# / backup / replace-request / replace
# with throwaway keys (also run by CI). Run from the repository root.
set -u
cd "$(dirname "$0")/.." || exit 1
T=$(mktemp -d "${TMPDIR:-/tmp}/grant-e2e.XXXXXX")
LK=keys/lychnion.json
made=
trap 'rm -rf "$T"; [ -n "$made" ] && rm -f "$LK"' EXIT
R() { dart run tool/records.dart "$@"; }
pass=0; fail=0
ok() { echo "PASS: $1"; pass=$((pass+1)); }
bad() { echo "FAIL: $1"; fail=$((fail+1)); }
expect_ok() { local d=$1; shift; if "$@" >"$T/out" 2>&1; then ok "$d"; else bad "$d"; cat "$T/out"; fi; }
expect_fail() { local d=$1; shift; if "$@" >"$T/out" 2>&1; then bad "$d (succeeded)"; cat "$T/out"; else ok "$d"; fi; }

ROOT=$(R keygen 2>"$T/rp"); RP=$(sed 's/public key: //' "$T/rp")
EVERY=$(R keygen 2>"$T/ep"); EP=$(sed 's/public key: //' "$T/ep")
NARROW=$(R keygen 2>"$T/np"); NP=$(sed 's/public key: //' "$T/np")
for v in "$ROOT" "$RP" "$EVERY" "$EP" "$NARROW" "$NP"; do
  [ -n "$v" ] || { echo "FAIL: keygen gave nothing"; exit 1; }
done
# expect_fail_says DESC TEXT CMD...: fails, and says TEXT
expect_fail_says() {
  local d=$1 t=$2; shift 2
  if "$@" >"$T/out" 2>&1; then bad "$d (succeeded)"; cat "$T/out"
  elif grep -q -- "$t" "$T/out"; then ok "$d"
  else bad "$d (other reason)"; cat "$T/out"; fi
}

cat >"$T/items.json" <<JSON
{"publisher": "lychnion", "items": [
 {"id": "t.model", "kind": "model", "role": "chat", "version": "2026.11.0",
  "title": {"en": "T"}, "note": {"en": "T"}, "licence": "MIT",
  "files": [{"name": "m.bin", "size": 10,
   "sha256": "181938105e0eefd105961417e8da75903eacda102c4fce9ce90f50b97139a63c",
   "url": "https://example.org/m.bin"}]}]}
JSON
K="$T/keys.json"

expect_fail_says "grant-request refuses the keys scope" "not a scope a grant may list" \
  bash -c "echo $EVERY | dart run tool/records.dart grant-request --key - --scope keys --public-key $RP --out $T/x.json"
expect_ok "grant-request writes a request" \
  bash -c "echo $EVERY | dart run tool/records.dart grant-request --key - --scope data,models,safety-lines,attestations --public-key $RP --out $T/req.json"
grep -q "\"old\": \"$RP\"" "$T/req.json" && ok "request names the current root" || bad "request names the current root"
grep -q '"signature"' "$T/req.json" && bad "request has no root signature yet" || ok "request has no root signature yet"

expect_fail_says "grant refuses a key that is not the request's root" "not the key given" \
  bash -c "echo $EVERY | dart run tool/records.dart grant --key - --from $T/req.json --expect-key $EP --keys-file $K --public-key $RP"
expect_fail_says "grant needs --expect-key" "Missing --expect-key" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/req.json --keys-file $K --public-key $RP"
# A request swapped on the way: made by another key, valid in itself.
expect_ok "a swapped request (another key's)" \
  bash -c "echo $NARROW | dart run tool/records.dart grant-request --key - --scope data --public-key $RP --out $T/swapped.json"
expect_fail_says "grant refuses a swapped request" "not the request made in" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/swapped.json --expect-key $EP --keys-file $K --public-key $RP"
python3 - "$T/req.json" "$T/tampered.json" <<'PY'
import json,sys
j=json.load(open(sys.argv[1])); j['scope']=['attestations','data','keys','models','safety-lines']
json.dump(j,open(sys.argv[2],'w'))
PY
expect_fail_says "grant refuses a request listing keys" "not a grant request" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/tampered.json --expect-key $EP --keys-file $K --public-key $RP"
python3 - "$T/req.json" "$T/forged.json" <<'PY'
import json,sys
j=json.load(open(sys.argv[1])); j['scope']=['data']
json.dump(j,open(sys.argv[2],'w'))
PY
expect_fail_says "grant refuses a request changed after the countersignature" "countersignature is not valid" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/forged.json --expect-key $EP --keys-file $K --public-key $RP"
[ -e "$K" ] && bad "no keys file after refused grants" || ok "no keys file after refused grants"

expect_ok "grant signs and adds the grant" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/req.json --expect-key $EP --keys-file $K --public-key $RP"
expect_ok "check-keys accepts the file" R check-keys "$K" --public-key "$RP"
expect_fail_says "check-keys refuses it against another root" "lead to" R check-keys "$K" --public-key "$NP"
expect_fail_says "check-keys refuses a missing file" "no such keys file" R check-keys "$T/missing.json" --public-key "$RP"

expect_ok "the granted key signs a model" \
  bash -c "echo $EVERY | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records --public-key $RP --keys $K t.model"
expect_fail_says "an ungranted key cannot sign" "not trusted for lychnion" \
  bash -c "echo $NARROW | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records2 --public-key $RP --keys $K t.model"

# A key granted data only cannot sign a model.
expect_ok "grant-request for a data-only key" \
  bash -c "echo $NARROW | dart run tool/records.dart grant-request --key - --scope data --public-key $RP --out $T/req2.json"
expect_ok "grant of the data-only key" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/req2.json --expect-key $NP --keys-file $K --public-key $RP"
expect_fail_says "a data-only key cannot sign a model" 'does not hold the scope "models"' \
  bash -c "echo $NARROW | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records3 --public-key $RP --keys $K t.model"

expect_fail_says "revoke-key refuses the root itself" "is the root itself" \
  bash -c "echo $ROOT | dart run tool/records.dart revoke-key --key - --revoked $RP --keys-file $K --public-key $RP"
expect_fail_says "revoke-key refuses a key the root did not grant" "not one it granted" \
  bash -c "echo $ROOT | dart run tool/records.dart revoke-key --key - --revoked $(R keygen 2>&1 >/dev/null | sed 's/public key: //') --keys-file $K --public-key $RP"
expect_fail_says "a granted key cannot revoke" "not the current root" \
  bash -c "echo $EVERY | dart run tool/records.dart revoke-key --key - --revoked $NP --keys-file $K --public-key $RP"
expect_ok "the root revokes the everyday key" \
  bash -c "echo $ROOT | dart run tool/records.dart revoke-key --key - --revoked $EP --keys-file $K --public-key $RP"
expect_ok "check-keys accepts all three" R check-keys "$K" --public-key "$RP"
grep -c '"type"' "$K" | grep -q '^3$' && ok "three statements in the file" || bad "three statements in the file"
python3 - "$T/items.json" <<'PY'
import json,sys
p=sys.argv[1]; j=json.load(open(p)); j['items'][0]['version']='2026.11.1'; json.dump(j,open(p,'w'))
PY
expect_fail_says "the revoked key cannot sign" "not trusted for lychnion" \
  bash -c "echo $EVERY | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records --public-key $RP --keys $K t.model"
expect_fail "a record by the revoked key stops the next sign" \
  bash -c "echo $ROOT | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records --public-key $RP --keys $K t.model"
grep -q "revoked key" "$T/out" && ok "it says why" || bad "it says why"
rm "$T/records/t.model/2026.11.0.json"
expect_ok "the root signs once it is removed" \
  bash -c "echo $ROOT | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records --public-key $RP --keys $K t.model"

expect_fail_says "grant with a test key needs --keys-file" "needs --keys-file" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/req.json --expect-key $EP --public-key $RP"
expect_fail_says "and not Lychnion's own file" "needs --keys-file" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/req.json --expect-key $EP --public-key $RP --keys-file ./keys/../keys/lychnion.json"

# The offline root as an encrypted key backup (#118). The passphrase
# comes from a test file (LYCHNION_PASSPHRASE_FILE, tests only), one line
# per prompt.
PF="$T/pass"; B="$T/root.lychnion-key"
pass() { printf '%s\n' "$@" >"$PF"; }
pass "short" "short"
expect_fail_says "backup refuses a short passphrase" "shorter than" \
  bash -c "echo $ROOT | LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart backup --key - --out $B"
pass "correct horse battery" "correct horse batterY"
expect_fail_says "backup refuses differing passphrases" "differ" \
  bash -c "echo $ROOT | LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart backup --key - --out $B"
pass "correct horse battery" "correct horse battery"
expect_ok "backup writes the root's key backup" \
  bash -c "echo $ROOT | LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart backup --key - --out $B"
grep -q '"revocation"' "$B" && bad "the backup has no ready-made revocation" || ok "the backup has no ready-made revocation"
grep -q "$ROOT" "$B" && bad "the backup does not show the key" || ok "the backup does not show the key"
grep -q "even without the passphrase" "$B" && bad "the app's warning is gone" || ok "the app's warning is gone"
grep -q "neither sign nor revoke" "$B" && ok "the root's warning is in" || bad "the root's warning is in"
[ "$(python3 -c 'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777))' "$B")" = 0o600 ] \
  && ok "only the owner may read it" || bad "only the owner may read it"
[ -e "$B.part" ] && bad "no .part left" || ok "no .part left"
cp "$B" "$T/renamed.bak"
pass "correct horse battery"
expect_ok "a renamed backup opens (by its content)" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart public --key $T/renamed.bak"
expect_ok "a key from a pipe still works (--key <(...))" \
  bash -c "dart run tool/records.dart public --key <(printf %s $ROOT)"
grep -q "^$RP\$" "$T/out" && ok "to the right key" || bad "to the right key"
touch "$T/stale.lychnion-key.part"
pass "correct horse battery" "correct horse battery"
expect_fail_says "a stale .part from a stopped run is named" "delete it first" \
  bash -c "echo $ROOT | LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart backup --key - --out $T/stale.lychnion-key"
pass "correct horse battery" "correct horse battery"
expect_fail_says "backup needs the stick's folder to exist" "is the stick mounted" \
  bash -c "echo $ROOT | LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart backup --key - --out $T/nostick/r.lychnion-key"
expect_fail_says "the passphrase file is for tests only" "tests only" \
  bash -c "LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart public --key $B"
echo "$ROOT" >"$T/seed.lychnion-key"
expect_fail_says "a seed file named like a backup is refused" "Not a key backup" \
  R public --key "$T/seed.lychnion-key"
expect_fail_says "keygen --title needs --1password" "only with --1password" \
  R keygen --title lychnion-everyday-key
pass "correct horse battery" "correct horse battery"
expect_fail_says "backup never overwrites" "not overwritten" \
  bash -c "echo $ROOT | LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart backup --key - --out $B"
pass "correct horse battery"
expect_ok "public opens the backup" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart public --key $B"
grep -q "^$RP\$" "$T/out" && ok "to the root's public key" || bad "to the root's public key"
pass "wrong horse battery"
expect_fail_says "a wrong passphrase does not open it" "does not open" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart public --key $B"
# The same root again under a new passphrase (a stolen 1Password).
pass "correct horse battery" "a brand new passphrase" "a brand new passphrase"
expect_ok "backup makes the root again from a backup, new passphrase" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart backup --key $B --out $T/rekeyed.lychnion-key"
pass "a brand new passphrase"
expect_ok "the new backup opens with the new passphrase" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart public --key $T/rekeyed.lychnion-key"
grep -q "^$RP\$" "$T/out" && ok "to the same root" || bad "to the same root"
pass "correct horse battery"
expect_fail_says "and not with the old one" "does not open" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart public --key $T/rekeyed.lychnion-key"
THIRD=$(R keygen 2>"$T/tp"); TP=$(sed 's/public key: //' "$T/tp")
expect_ok "grant-request for a third key" \
  bash -c "echo $THIRD | dart run tool/records.dart grant-request --key - --scope data --public-key $RP --out $T/req3.json"
pass "correct horse battery"
expect_ok "the root grants from its key backup" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart grant --key $B --from $T/req3.json --expect-key $TP --keys-file $K --public-key $RP"

# Replacing the root (#144), both keys as key backups, as on the offline
# Mac. The new root goes straight from keygen into its backup.
NB="$T/newroot.lychnion-key"; NEWP="$T/newp"
pass "a new root passphrase" "a new root passphrase"
expect_ok "keygen | backup makes the new root's backup" \
  bash -c "dart run tool/records.dart keygen 2>$NEWP | LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart backup --key - --out $NB"
NRP=$(sed 's/public key: //' "$NEWP")
[ -n "$NRP" ] || bad "keygen printed the new root's public key"
cp "$K" "$T/keys-before-replace.json"
expect_fail_says "replace-request refuses a granted key as the new root" "already one of" \
  bash -c "echo $NARROW | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $K --out $T/x.json"
expect_fail_says "and the root itself" "already one of" \
  bash -c "echo $ROOT | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $K --out $T/x.json"
expect_fail_says "and a revoked key" "already one of" \
  bash -c "echo $EVERY | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $K --out $T/x.json"
expect_fail_says "replace-request refuses a --root that is not current" "not a current root" \
  bash -c "echo $ROOT | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $K --root $NP --out $T/x.json"
pass "a new root passphrase"
expect_ok "replace-request with the new root's backup" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart replace-request --key $NB --public-key $RP --keys-file $K --out $T/rreq.json"
grep -q "\"old\": \"$RP\"" "$T/rreq.json" && ok "the request names the current root" || bad "the request names the current root"
grep -q "\"new\": \"$NRP\"" "$T/rreq.json" && ok "and the new root" || bad "and the new root"
grep -q '"signature"' "$T/rreq.json" && bad "no root signature in the request yet" || ok "no root signature in the request yet"

pass "correct horse battery"
expect_fail_says "replace needs --expect-key" "Missing --expect-key" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart replace --key $B --from $T/rreq.json --keys-file $K --public-key $RP"
pass "correct horse battery"
expect_fail_says "replace refuses another --expect-key" "not the request made in" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart replace --key $B --from $T/rreq.json --expect-key $NP --keys-file $K --public-key $RP"
expect_fail_says "replace refuses a key that is not the request's root" "not the key given" \
  bash -c "echo $NARROW | dart run tool/records.dart replace --key - --from $T/rreq.json --expect-key $NRP --keys-file $K --public-key $RP"
expect_fail_says "replace refuses a grant request" "not a replace request" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/req.json --expect-key $EP --keys-file $K --public-key $RP"
python3 - "$T/rreq.json" "$T/rforged.json" <<'PY'
import json,sys
j=json.load(open(sys.argv[1])); j['signed']='2020-01-01T00:00:00+09:00'
json.dump(j,open(sys.argv[2],'w'))
PY
expect_fail_says "replace refuses a request changed after the countersignature" "countersignature is not valid" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/rforged.json --expect-key $NRP --keys-file $K --public-key $RP"
expect_fail_says "replace with a test key needs --keys-file" "needs --keys-file" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/rreq.json --expect-key $NRP --public-key $RP"
cmp -s "$K" "$T/keys-before-replace.json" && ok "refused replacements leave the keys file alone" || bad "refused replacements leave the keys file alone"

python3 - "$T/rreq.json" "$T/rextra.json" "$T/rother.json" "$T/rpadded.json" <<'PY'
import json,sys
j=json.load(open(sys.argv[1]))
json.dump({**j,'by':j['old']},open(sys.argv[2],'w'))
json.dump({**j,'publisher':'jp.test'},open(sys.argv[3],'w'))
json.dump({**j,'new':j['new']+'='},open(sys.argv[4],'w'))
PY
expect_fail_says "replace refuses a request with an extra field" "not a replace request" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/rextra.json --expect-key $NRP --keys-file $K --public-key $RP"
expect_fail_says "replace refuses another publisher's request" "not of lychnion" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/rother.json --expect-key $NRP --keys-file $K --public-key $RP"
expect_fail_says "replace refuses keys not in canonical form" "canonical form" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/rpadded.json --expect-key $NRP --keys-file $K --public-key $RP"
expect_fail_says "replace-request refuses a missing --keys-file" "no such keys file" \
  bash -c "echo $ROOT | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $T/missing.json --out $T/x.json"
# The documented order: the everyday key's request names the new root
# before the replacement is signed.
FIFTH=$(R keygen 2>"$T/5p"); FP=$(sed 's/public key: //' "$T/5p")
expect_ok "grant-request to the new root, before the replacement" \
  bash -c "echo $FIFTH | dart run tool/records.dart grant-request --key - --scope data,models --public-key $RP --root $NRP --out $T/req6.json"
pass "a new root passphrase"
expect_fail_says "the new root cannot grant before the replacement" "not the current root" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart grant --key $NB --from $T/req6.json --expect-key $FP --keys-file $K --public-key $RP"
pass "correct horse battery"
expect_ok "the root signs the replacement from its backup" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart replace --key $B --from $T/rreq.json --expect-key $NRP --keys-file $K --public-key $RP"
grep -q "grant the everyday key again" "$T/out" && ok "it says to grant again" || bad "it says to grant again"
expect_ok "check-keys accepts the replacement" R check-keys "$K" --public-key "$RP"
grep -q "no longer count" "$T/out" && ok "check-keys reports the old root's grants as lapsed" || bad "check-keys reports the old root's grants as lapsed"
python3 - "$T/items.json" <<'PY'
import json,sys
p=sys.argv[1]; j=json.load(open(p)); j['items'][0]['version']='2026.11.2'; json.dump(j,open(p,'w'))
PY
expect_fail_says "a key the old root granted no longer signs" "not trusted for lychnion" \
  bash -c "echo $THIRD | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records4 --public-key $RP --keys $K t.model"
expect_fail_says "a key the old root revoked stays untrusted" "not trusted for lychnion" \
  bash -c "echo $EVERY | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records5 --public-key $RP --keys $K t.model"
pass "a new root passphrase"
expect_fail_says "and needs no revocation by the new root (refused)" "not one it granted" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart revoke-key --key $NB --revoked $EP --keys-file $K --public-key $RP"
# The old root may do nothing more: a second successor would prove a theft.
OTHER=$(R keygen 2>"$T/op"); OP=$(sed 's/public key: //' "$T/op")
expect_ok "a request naming the old root (--root, from an older file)" \
  bash -c "echo $OTHER | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $T/keys-before-replace.json --out $T/rreq2.json"
expect_fail_says "the old root cannot replace again" "not a current root" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/rreq2.json --expect-key $OP --keys-file $K --public-key $RP"
expect_ok "grant-request for a fourth key, to the old root" \
  bash -c "echo $OTHER | dart run tool/records.dart grant-request --key - --scope data --public-key $RP --root $RP --out $T/req4.json"
expect_fail_says "the old root cannot grant" "not the current root" \
  bash -c "echo $ROOT | dart run tool/records.dart grant --key - --from $T/req4.json --expect-key $OP --keys-file $K --public-key $RP"
expect_fail_says "the new root cannot be replaced by a key already named" "already one of" \
  bash -c "echo $ROOT | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $K --out $T/x.json"
expect_ok "grant-request names the new root by itself" \
  bash -c "echo $THIRD | dart run tool/records.dart grant-request --key - --scope data,models --public-key $RP --keys-file $K --out $T/req5.json"
grep -q "\"old\": \"$NRP\"" "$T/req5.json" && ok "the new root" || bad "the new root"
pass "a new root passphrase"
expect_ok "the new root grants the key again" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart grant --key $NB --from $T/req5.json --expect-key $TP --keys-file $K --public-key $RP"
pass "a new root passphrase"
expect_ok "and the request made before it (the documented order)" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart grant --key $NB --from $T/req6.json --expect-key $FP --keys-file $K --public-key $RP"
expect_ok "check-keys accepts it" R check-keys "$K" --public-key "$RP"
expect_ok "the key granted again signs" \
  bash -c "echo $THIRD | dart run tool/records.dart sign --key - --items $T/items.json --records $T/records4 --public-key $RP --keys $K t.model"
# Replaced again: from the new root to a third (a chain of roots).
THIRDROOT=$(R keygen 2>"$T/3p"); R3P=$(sed 's/public key: //' "$T/3p")
expect_ok "replace-request for a third root" \
  bash -c "echo $THIRDROOT | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $K --out $T/rreq3.json"
grep -q "\"old\": \"$NRP\"" "$T/rreq3.json" && ok "names the second root" || bad "names the second root"
pass "a new root passphrase"
expect_ok "the second root replaces itself" \
  bash -c "LYCHNION_TEST=1 LYCHNION_PASSPHRASE_FILE=$PF dart run tool/records.dart replace --key $NB --from $T/rreq3.json --expect-key $R3P --keys-file $K --public-key $RP"
# A root whose named successor does not count (it revoked itself) stays
# current, but a second successor would still prove a theft.
K2="$T/keys-selfrevoked.json"; SUCC=$(R keygen 2>"$T/sp"); SP=$(sed 's/public key: //' "$T/sp")
expect_ok "replace-request for a successor of the test root" \
  bash -c "echo $SUCC | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $T/keys-before-replace.json --out $T/rreq-s.json"
cp "$T/keys-before-replace.json" "$K2"
expect_ok "the root names that successor" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/rreq-s.json --expect-key $SP --keys-file $K2 --public-key $RP"
cat >"$T/selfrevoke.dart" <<'DART'
import 'dart:io';
import 'package:lychnion_format/lychnion_format.dart';
Future<void> main(List<String> a) async {
  final f = File(a[1]);
  final all = await KeysFile.parse(f.readAsStringSync());
  final s = await KeyStatement.revoke(
      publisher: 'lychnion', key: await keyPairFromSeed(a[0]), signed: '2026-12-16');
  f.writeAsStringSync(KeysFile.encode([...all, s]));
}
DART
expect_ok "the successor revokes itself (test helper)" \
  dart --packages=.dart_tool/package_config.json "$T/selfrevoke.dart" "$SUCC" "$K2"
expect_ok "replace-request to the root, still current" \
  bash -c "echo $OTHER | dart run tool/records.dart replace-request --key - --public-key $RP --keys-file $K2 --out $T/rreq-o.json"
grep -q "\"old\": \"$RP\"" "$T/rreq-o.json" && ok "the root is still current" || bad "the root is still current"
expect_fail_says "but it cannot name a second successor" "already named a successor" \
  bash -c "echo $ROOT | dart run tool/records.dart replace --key - --from $T/rreq-o.json --expect-key $OP --keys-file $K2 --public-key $RP"
expect_ok "check-keys accepts the chain" R check-keys "$K" --public-key "$RP"
grep -c '"type": "replace"' "$K" | grep -q '^2$' && ok "two replacements in the file" || bad "two replacements in the file"

# Whose catalog `catalog --public-key` makes (#49). The built-in root's
# private key is not here, so the rule itself, with a test root.
cat >"$T/catalogof.dart" <<DART
import 'package:lychnion_format/lychnion_format.dart';
import 'file://$PWD/tool/records.dart';
Future<void> main() async {
  Future<(dynamic, String)> key() async {
    final p = await keyPairFromSeed((await newKeyPair()).seed);
    return (p, TrustedKeys.canonicalKey(await publicKeyOf(p)));
  }
  final (root, rootKey) = await key();
  final (every, everyKey) = await key();
  final (_, otherKey) = await key();
  final builtIn = TrustedKeys({'lychnion': [rootKey]});
  final grant = await KeyStatement.grant(
      publisher: 'lychnion', granter: root, newKey: every,
      scope: ['data', 'attestations'], signed: '2026-12-01');
  final revoke = await KeyStatement.revoke(
      publisher: 'lychnion', key: every, signed: '2026-12-02');
  void check(String what, CatalogOf want, String k, List<KeyStatement> s) {
    final got = catalogOf(k, builtIn, s);
    if (got != want) throw '\$what: \$got, not \$want';
  }
  check('root', CatalogOf.lychnion, rootKey, []);
  check('granted key', CatalogOf.lychnion, everyKey, [grant]);
  check('root with a grant', CatalogOf.lychnion, rootKey, [grant]);
  check('revoked key', CatalogOf.formerKey, everyKey, [grant, revoke]);
  check('key without a grant', CatalogOf.other, everyKey, []);
  check('another publisher', CatalogOf.other, otherKey, [grant, revoke]);
}
DART
expect_ok "a granted key makes Lychnion's catalog, a revoked one none" \
  dart --packages=.dart_tool/package_config.json "$T/catalogof.dart"

# Lychnion's own keys/lychnion.json, found next to the tool wherever it
# runs from. Only when the repository has none (CI, a clean checkout):
# the test file is removed again on exit.
if [ ! -e "$LK" ]; then
  made=1
  TOOL="$PWD/tool/records.dart"
  echo '{"keys": [{"bogus": 1}]}' >"$LK"
  expect_fail_says "a broken keys/lychnion.json stops check-records" "not a valid key statement" \
    R check-records records
  expect_fail_says "it is found from another folder" "not a valid key statement" \
    bash -c "cd '$T' && dart '$TOOL' check-keys"
  # Statements by a key outside Lychnion's chain (the test root's).
  cp "$K" "$LK"
  expect_fail_says "statements by a foreign key stop check-keys" "lead to" \
    R check-keys
  expect_fail_says "and every other command" "do not lead to" \
    R check-records records
  rm -f "$LK"
  expect_ok "no keys/lychnion.json: check-keys passes" R check-keys
else
  echo "SKIP: keys/lychnion.json exists; its own tests need a clean checkout"
fi

echo "passed $pass, failed $fail"
[ $fail -eq 0 ]
