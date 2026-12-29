# openbao

to move an app's runtime credentials out of sops, follow the [migration checklist](migration.md).

the singleton stores raft on ceph and unlocks with the sops-managed [static seal](server/app/seal.sops.yaml). keep the age identity and backup repository access recoverable outside bastille. retain the matching seal key for every retained backup. cert-manager issues the internal listener certificate independently of openbao.

## sign-in

for browser access, open [openbao](https://openbao.chancey.dev/), sign in to kanidm, choose the openbao application, then select sign in with the oidc provider. the [kanidm client](../auth-system/kanidm-managed/app/openbao.yaml) grants access to `openbao-operators` and skips interactive consent. the [authorization route](../auth-system/kanidm-managed/app/openbao-route.yaml) lets the popup follow kanidm’s 303 callback redirect. if the session expires before sign-in, start again from the openbao homepage. use [token sign-in](https://openbao.chancey.dev/ui/vault/auth?with=token) for direct administrative access.

to check browser sign-in, suppress the referrer and confirm the portal flow signs the operator into the original openbao tab. in a signed-out session, inspect the popup’s kanidm login response and the ordinary kanidm login page. both should send `Cross-Origin-Opener-Policy: same-origin`. only the 303 to the registered openbao callback should send `unsafe-none`.

to restore interactive consent, set `spec.disableConsentPrompt: false` on the openbao client and wait for kaniop to reconcile before removing the field.

if kanidm is unavailable and kubernetes is running, request a short-lived token
for `openbao/openbao-operator` with audience `openbao`. exchange it at
`auth/kubernetes/login` with role `operator` over tls using the
[listener ca](../../components/openbao-ca/ca.crt).

## app credentials

each app keeps its runtime credentials in one record at
`kv/<namespace>/<app>`. field names match the keys in the synced secret.
credentials with their own readers go one level deeper, such as
`kv/kritika-system/kritika/postgres-app`.

the app's `credentials` directory lists the fields to sync into `<app>-eso`.
the [openbao-sync component](../../components/openbao-sync/kustomization.yaml)
adds a service account and store that log in with the app's role from
[server.hcl](server/app/server.hcl). changes sync within 10 minutes.

sops stays the source until the app reads its `-eso` secret. two records are
copies with no sync, because their consumers read a fixed secret name:
`kv/kube-system/csi-driver-smb` and `kv/rook-ceph/rook-ceph-operator`.

change fields with `bao kv patch`. write related ones in one command, such as
cloudflared's `TUNNEL_ID` and `TUNNEL_TOKEN`, so they sync together.
`bao kv put` replaces the whole record, and a missing field stops the sync.

## bootstrap

[server.hcl](server/app/server.hcl) initializes an empty datastore. apply later
policy or auth changes through the api as well. reserve workload creation,
pod exec, secret access and operator token issuance in this namespace for
trusted administrators and controllers. consumers authenticate remotely from
their own namespaces.

this kit supports one recovery share. on a new store with no recovery shares,
[initialize recovery](https://openbao.org/docs/api/system/rotate/init/) at
`sys/rotate/recovery/init` with `secret_shares=1` and `secret_threshold=1`.
escrow the 64 hex characters from `data.keys[0]` in the encrypted input below.
`keys_base64` uses a different encoding. verify the kit before taking the
baseline backup. if the store already requires a quorum, keep its separate
recovery procedure and threshold.

## offline recovery kit

the [kit](../../../../tools/scripts/openbao_recovery.py) holds the static seal
and its id, the kopia password and the recovery share. keep the paper key
separate. retain the matching raft archive, backup storage access, repository
settings (`KOPIA_FS_PATH` and `KOPIA_REPOSITORY`) and kubernetes bootstrap
material outside openbao and kanidm.

1. on an offline machine, generate a native post-quantum identity with
   `age-keygen -pq`. record the private line on paper and check the transcription.
   transfer only the public recipient.
2. put one `age1pq1` recipient and one or two `age1tagpq1` recipients in a file,
   one per line. install [age-plugin-yubikey](https://github.com/str4d/age-plugin-yubikey/releases/tag/v0.6.0)
   0.6.0 or later on the machine with the key. export each device's public
   recipient and identity stub. keep the stubs with the kit. each recipient
   can decrypt the kit independently.
3. from the repository root, pack to a new path on a local filesystem.
   `.private` must contain `bastille-openbao-recovery.sops.yaml`
   with the share in `data.recovery_key`.

   ```sh
   nix develop --command task openbao:pack -- --recipients .private/recipients.txt --output .private/kit.age
   nix develop --command task openbao:verify -- --kit .private/kit.age --identity .private/yubikey.txt --compare
   ```

4. verify each device separately. enter the piv pin, then touch the flashing
   key. if the pin is rejected, stop. guessing can block piv.
5. on the offline machine, verify the same file with a copy of the script,
   python 3 and age 1.4 or later. the dash prompts for the paper key without
   echoing it.

   ```sh
   python3 openbao_recovery.py verify --kit kit.age --identity -
   ```

offline verification checks that the supplied identity can decrypt and
authenticate the kit and that the payload has valid fields. `--compare` also
checks those fields against the current sops inputs and seal configuration.
prove recovery separately by restoring a matching snapshot in isolation.
test the recovery share on the restored pod using a loopback-only listener
with `disable_unauthed_generate_root_endpoints = false`. revoke the generated token.

if verification fails, check the recipient and inputs before packing to a fresh
path. keep the previous kit until each new recipient passes verification and
a snapshot restore succeeds. retain the kit that matches each backup.

run the synthetic tool tests from the repository root.

```sh
nix develop --no-update-lock-file --command python3 -B -m unittest discover -s tools/scripts -p test_openbao_recovery.py
```

## snapshots

the [snapshot job](server/app/snapshot.yaml) publishes complete raft archives
by atomic rename. volsync copies the published archive to kopia.
when you expand raft storage, allow space for two full archives plus overhead
on the staging claim.

if the mover repeatedly fails its `beforeSnapshot` check, follow the clone
pvc's `spec.dataSource.name` to the volume snapshot. compare
`status.creationTime` with the time the job published the first complete
`openbao.snap`. if the snapshot predates the archive, each retry
uses a clone that lacks the file.

1. confirm that the live staging claim contains the archive.
2. set `spec.paused: true` on the replication source.
3. wait for volsync to release the stale clone.
4. set `spec.paused: false` to resume backups.
5. verify that the new kopia snapshot contains a nonempty `openbao.snap`
   and has no file errors. even a paused or empty run can advance the
   last-sync timestamp.

## restore

keep the production service selector and raft claim out of the drill.
after storage loss, pause scheduled copies and select a complete snapshot from
before the loss. a new, empty store can pass health checks and publish snapshots.

`pack` and `verify` work on macos and linux. plaintext extraction requires
linux with procfs and a tmpfs directory you own with mode `0700`. disable
swap on the rescue machine before extraction. with `/dev/shm` mounted as
tmpfs, run these commands beside the script and the kit. enter the paper key
at the hidden prompt. for a yubikey, replace `-` with its identity stub path.

```sh
umask 077
work=$(mktemp -d /dev/shm/openbao.XXXXXXXX) || exit 1
python3 openbao_recovery.py extract --kit kit.age --identity - --output "$work/kit.json"
```

use `seal_key_b64` as the kubernetes secret's `data.key` and match
`seal_key_id` to the static seal configuration. `recovery_key` authorizes
emergency access after unsealing. keep plaintext out of logs, arguments and
git. remove `"$work/kit.json"` as soon as you finish using it.

if `openbao-volsync-secret` is missing, create a temporary secret in the
restore namespace. supply the saved `KOPIA_FS_PATH` and `KOPIA_REPOSITORY`
and set `KOPIA_PASSWORD` from `kopia_password`. pipe the manifest directly
to `kubectl create -f -`. set `spec.kopia.repository` on the
`ReplicationDestination` to the temporary secret's name. delete that secret
after the restore.

1. [restore the archive to a new pvc](../../components/volsync/backup/readme.md#recovery).
   use these values for `sourceIdentity`.

   ```yaml
   sourceName: openbao
   sourceNamespace: openbao
   sourcePVCName: openbao-snapshots
   ```

2. start a temporary server in the openbao namespace. use the same seal,
   listener, configuration and reviewer service account. give it empty raft
   storage and mount the recovered claim read-only. use distinct labels
   so the live service cannot select the temporary pod.
3. connect to the temporary pod over loopback tls.
4. exchange an operator service account token there.
5. run `bao operator raft snapshot restore /recovered/openbao.snap`.
6. after the restore replaces the temporary roles, authenticate again.
7. restart the isolated server and confirm that it unseals unattended.
   check the expected kv entries, service account bindings and oidc role.
8. remove the temporary resources. after a production recovery, confirm that
   every affected external secret syncs before resuming scheduled copies.
