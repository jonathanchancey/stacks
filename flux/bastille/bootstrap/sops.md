# flux decryption keys

use [openbao and external secrets](../apps/openbao/migration.md) for runtime
credentials. the [root creation rules](../../../.sops.yaml) cover sops yaml
and binary files under `apps` and `components`. leave talos secrets and their
separate rules unchanged.

## before changing a secret

check the [flux kustomization](../config/ks.yaml). an explicit `secretRef`
selects a secret in the kustomization's namespace. otherwise the
[controller](../apps/flux-system/flux-instance/app/helm/values.yaml) uses
its own namespace. keep identities out of namespaces watched by eso.
confirm that the reader has the approved flux identity before changing a file.

### migrate a legacy file

from the repository root in `nix develop`, set `file` to the tracked path.
set `SOPS_AGE_KEY_FILE` to a private file with both identities and
`NEW_IDENTITY_FILE` to a file with only the new one. confirm the recipient
change when prompted. `updatekeys` keeps the data key, so rotate it on disk
before editing any values.

```bash
(
  set -eu
  export SOPS_AGE_KEY_FILE="${SOPS_AGE_KEY_FILE:?}"
  test -r "${NEW_IDENTITY_FILE:?}"
  sops updatekeys "$file"
  sops rotate --in-place "$file"
  clean=$(mktemp -d)
  trap 'rmdir "$clean"' EXIT
  env -i PATH="$PATH" HOME="$clean" XDG_CONFIG_HOME="$clean" \
    SOPS_AGE_KEY_FILE="$NEW_IDENTITY_FILE" sops decrypt "$file" >/dev/null
)
```

stop if any step fails. sops also loads keys from the environment and user
directories. the empty environment and home isolate the new identity.
verify flux reconciliation after deployment. retain the old identity for
historical backups.

[ci](../../../tools/scripts/check_sops.py) checks every document in a changed
sops file against the flux public recipient and checks the age envelope.
it cannot authenticate a file or prove which private key opens it. review
creation rule changes separately from encrypted values.

## change the flux identity

keep an independently encrypted backup of the new identity. verify recovery
and compare the public recipient from `age-keygen -y` with the approved one.
keep both identities available while existing ciphertext needs them.

1. seed a temporary secret in `flux-system` with both identities. point
   `bastille-apps` at it and verify reconciliation. the parent manages
   its usual input, so an edit to that input alone can be overwritten.
2. encrypt the [common](../components/common/sops/secret.sops.yaml) and
   [privileged](../components/privileged/sops/secret.sops.yaml) reader secrets
   to the new public recipient only. include both identities in each secret.
3. verify the parent and child readers, restore the parent's original
   reference and check reconciliation again. remove the temporary secret
   only after the normal reader works. enable new writes last.

for a fresh install, [seed the readers](readme.md) before starting flux.
always seed `flux-system/sops-age`. if the checked-out `bastille-apps`
references a temporary secret, seed that name too. if a handoff fails,
keep the working reader in place and revert dependent writes before
removing any identity.
