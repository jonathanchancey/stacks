# kanidm upgrade restore

these fixtures are outside flux. use them while the live server still runs the
image pinned in [verify.yaml](verify.yaml). confirm that the `kanidm-managed`
ReplicationSource reports a fresh `status.lastSyncTime` and a
`Successful` `status.latestMoverStatus.result`. privately record the snapshot
identifier from the `Created snapshot with root` line in
`status.latestMoverStatus.logs`. set `KANIDM_RESTORE_AS_OF` to a utc timestamp
just after the backup. run from the repository root with the bastille context.

```sh
kubectl --context bastille create -f tools/resources/kanidm/restore-pvc.yaml
jq -n --arg time "${KANIDM_RESTORE_AS_OF:?set the restore cutoff}" \
  '{spec:{kopia:{restoreAsOf:$time}}}' |
  kubectl patch --local -f tools/resources/kanidm/restore.yaml --type merge --patch-file /dev/stdin -o yaml |
  kubectl --context bastille create -f -
```

capture the selected snapshot as soon as the mover starts. volsync deletes its
job and pod after the manual sync.

```sh
kubectl --context bastille -n auth-system wait --for=create \
  job/volsync-dst-kanidm-upgrade-restore --timeout=30s
kubectl --context bastille -n auth-system logs --follow \
  job/volsync-dst-kanidm-upgrade-restore -c kopia |
  grep -E 'Selected snapshot with id:|Snapshot restore completed successfully'
```

if the mover is already gone, run this query against the loki datasource in
grafana explore for the restore's time range:

```logql
{namespace="auth-system",pod=~"volsync-dst-kanidm-upgrade-restore-.*"} |~ "Selected snapshot with id:|Snapshot restore completed successfully"
```

confirm the selected snapshot identifier matches the intended backup and the
mover reported success. wait for the destination's `status.lastManualSync` to
equal `kanidm-upgrade-restore`, then verify the restored database opens with
the old server:

```sh
kubectl --context bastille create -f tools/resources/kanidm/verify.yaml
kubectl --context bastille -n auth-system wait job/kanidm-upgrade-verify \
  --for=condition=Complete --timeout=5m
```

the job requires a nonempty restored database, copies it into scratch space, and
opens it with kanidm's offline server configuration test. it uses a generated
test certificate and starts no listener. the isolated claim remains available
through the rollback window.

remove the labeled resources when validation and rollback monitoring finish:

```sh
kubectl --context bastille delete -f tools/resources/kanidm/verify.yaml -f tools/resources/kanidm/restore.yaml
kubectl --context bastille delete -f tools/resources/kanidm/restore-pvc.yaml
```
