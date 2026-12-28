# move an app's runtime credentials to openbao

stage the sync in one pr. switch one app in a second pr after the live
values match. retire old copies in a later pr once recovery works.
keep the credentials unchanged throughout the move.

for each pr, run `nix develop --command task test-all CLUSTER=bastille`,
inspect the rendered diff and resolve review findings. merge the approved
revision after ci passes. verify flux applied that revision before continuing.

## choose the next credential

- [ ] prefer a single app token. the
      [external secrets operator](../external-secrets/external-secrets/app/helmrelease.yaml)
      covers every namespace. it can read and change every kubernetes
      secret, so limit access to its namespace to cluster administrators.
- [ ] trace each field to its issuer and every consumer. check the rendered
      pod for `envFrom`, individual keys, file mounts, init containers and
      sidecars. check helm values, jobs and reload annotations too.
- [ ] move only runtime fields the app needs. leave operator-issued secrets
      with their controllers. keep setup credentials separate and preserve
      independent access to the seal, backups and cluster bootstrap.
- [ ] run a read-only operation that needs the credential, such as an
      authenticated search. record the expected result and normal response
      time. agree on acceptable downtime and a rollback deadline.

## pr 1. stage a second secret

- [ ] add a dedicated role and policy to [server.hcl](server/app/server.hcl).
      bind the role to one service account and namespace. allow reads of
      `sys/mounts/kv` and the exact kv data path. verify that the policy
      denies writes and reads of a neighboring record using synthetic data.
- [ ] plan for an openbao restart when `server.hcl` changes. several apps
      can share this staging pr if each has its own grants and record.
      bootstrap runs only on an empty store. with operator approval,
      [apply the same grants](readme.md) to the live store.
- [ ] copy the working fields together into one kv version. use a create-only
      write for a new path. stop on an existing record or conflicting values.
      keep plaintext out of files, arguments, logs and git.
- [ ] add a separate [flux kustomization](../storage/kopia/ks.yaml) and
      [credentials directory](../storage/kopia/credentials). attach the
      [openbao-sync component](../../components/openbao-sync/kustomization.yaml)
      for the service account and namespaced store. use a distinct target
      secret and an explicit list of fields. leave the app untouched.
- [ ] use [one property](../media/wunbot/credentials/discord.yaml) for a
      single token. read [related fields together](../media/miniflux/credentials/runtime.yaml)
      so they come from one version. test missing, empty and deleted data.
      the sync must fail and preserve the last good secret. test that
      extra fields stay out of the target.
- [ ] after merge, verify automatic unseal, a read-only store and a fresh
      `SecretSynced` result. compare the exact target key set and every byte
      against the working fields in memory. report only differences by name.
      stop if anything differs or the original app restarted unexpectedly.

## pr 2. switch one app

- [ ] recheck the values before merge. add the sync to the app's
      `dependsOn` in `ks.yaml` if it needs the secret to start. leave it out
      if openbao or external secrets depend on the app, or if only a route
      policy reads the secret. change only the intended references, wherever
      they are: the helmrelease, another manifest such as an issuer or security
      policy, or `substituteFrom` in `ks.yaml`. keep the old secret and its
      owner intact.
- [ ] after merge, inspect the running pod's references. repeat the original
      operation and compare the result and response time. a healthy pod or a
      login redirect alone cannot prove that the issuer accepts the credential.
- [ ] wait for the next scheduled refresh. verify the values still match
      and an unchanged secret caused no extra restart.

if a check fails or the deadline passes, verify the old values still work.
restore only the required references and remove the new sync dependency
in the same git change. repeat the original check. see the
[miniflux rollback](../media/miniflux/README.md#roll-back-to-sops).

## cleanup pr. retire unused copies

- [ ] confirm no consumer still needs the old copies. prove a backup taken
      after staging can [restore the record in isolation](readme.md#restore),
      or verify an independent way to reissue it.
- [ ] remove only the unused fields and obsolete grants. preserve any
      remaining setup keys. verify the app and its next sync again.
      schedule [rotation](../media/miniflux/README.md#rotate-the-database-password)
      separately if the old values must stop working.
