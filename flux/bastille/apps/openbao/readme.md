# openbao

the singleton stores raft on ceph and unlocks with the sops-managed [static seal](server/app/seal.sops.yaml). keep the age identity and backup repository access recoverable outside bastille. retain the matching seal key for every retained backup. cert-manager issues the internal listener certificate independently of openbao.

[server.hcl](server/app/server.hcl) initializes an empty datastore. apply later policy or auth changes through the api as well. reserve workload creation, pod exec, secret access and operator token issuance in this namespace for trusted administrators and controllers. consumers authenticate remotely from their own namespaces.

for browser access, open [openbao](https://openbao.chancey.dev/), sign in to kanidm, choose the openbao application, then select sign in with the oidc provider. the [kanidm client](../auth-system/kanidm-managed/app/openbao.yaml) grants access to `openbao-operators` and skips interactive consent. the [authorization route](../auth-system/kanidm-managed/app/openbao-route.yaml) lets the popup follow kanidm’s 303 callback redirect. if the session expires before sign-in, start again from the openbao homepage. use [token sign-in](https://openbao.chancey.dev/ui/vault/auth?with=token) for direct administrative access.

to check browser sign-in, suppress the referrer and confirm the portal flow signs the operator into the original openbao tab. in a signed-out session, inspect the popup’s kanidm login response and the ordinary kanidm login page. both should send `Cross-Origin-Opener-Policy: same-origin`. only the 303 to the registered openbao callback should send `unsafe-none`.

to restore interactive consent, set `spec.disableConsentPrompt: false` on the openbao client and wait for kaniop to reconcile before removing the field.

for administrative access, request a short-lived token for `openbao/openbao-operator` with audience `openbao` and exchange it at `auth/kubernetes/login` with role `operator`. use tls with the [listener ca](../../components/openbao-ca/ca.crt). on first commissioning, create recovery shares at `sys/rotate/recovery/init` and escrow them encrypted outside the cluster before taking the baseline backup. keep their recovery location with the seal recovery instructions. test recovery shares on the restored pod with a loopback-only listener, enabling `disable_unauthed_generate_root_endpoints = false` there for the drill. revoke the generated token.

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
7. verify a known value and policy.
8. remove the temporary resources.
