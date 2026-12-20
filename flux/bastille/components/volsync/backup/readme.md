# volsync backups for existing pvcs

this [component](kustomization.yaml) adds a `ReplicationSource` to an app.
the app keeps control of its pvc. volsync copies a snapshot to an encrypted
kopia repository on nfs. for postgresql, use
[cloudnative-pg recovery](../../../apps/database/cloudnative-pg/readme.md#recovery).

1. add the component to the app's flux kustomization. see [albedo](../../../apps/automation/albedo/ks.yaml).
2. set `APP` under `spec.postBuild.substitute`.
3. if the claim name differs from `APP`, set `VOLSYNC_SOURCE_PVC` to the claim name.
4. set `VOLSYNC_SCHEDULE` to spread backups across the hour.
5. add the source to the [expected backups](../../../apps/storage/volsync/app/prometheusrule.yaml)
   so a missing source triggers an alert.

set retention in the [source template](replicationsource.yaml).
the mover mounts a `ReadWriteOnce` clone so the filesystem can replay its journal.
preserve the mover's file access permissions. an `fsGroup` can change file
ownership on the clone. snapshots do not guarantee consistency across volumes
or services.

## recovery

never use a live pvc for a restore test. the
[volsync v0.17.11 mover](https://github.com/perfectra1n/volsync/blob/v0.17.11/mover-kopia/entry.sh)
can report success with no files if no snapshot qualifies. it can also ignore
permission errors.

use the kanidm [pvc](../../../../../tools/resources/kanidm/restore-pvc.yaml)
and [destination](../../../../../tools/resources/kanidm/restore.yaml) as examples.
adapt the names and namespace to your app.

1. in the app's repository, select a complete snapshot with no file errors.
2. create a separate pvc for the restore.
3. in the `ReplicationDestination`, set `repository` and `sourceIdentity` to match the original source.
4. set `destinationPVC` to the new claim. keep `copyMethod: Direct` and
   `enableFileDeletion: false`.
5. for a specific recovery point, set `restoreAsOf` before you create the destination.
6. create the destination. verify which snapshot the mover selected.
7. inspect the restored files, ownership and configuration. verify database integrity.
8. run the app in isolation before you change production connections.
9. remove only the test resources.

a paused operation can consume a manual trigger without copying data.
after you resume the operation, use a new trigger. clear completed manual
source triggers so scheduled backups resume.

## maintain backups

if you change the [admission policies](../../../apps/storage/volsync/app/mutatingadmissionpolicy.yaml),
make each patch safe to repeat on `CREATE` and `UPDATE`. preserve unrelated
init containers.

if the [dashboard](../../../apps/storage/volsync/dashboards/grafanadashboard.yaml)
has no data, inspect the [vmagent permissions](../../../apps/storage/volsync/app/metrics-rbac.yaml)
and the [data source uid](../../../apps/observability/grafana/readme.md).
volsync requires authenticated scrapes.

keep the kopia password and sops recovery key available outside the cluster.
encryption cannot prevent deletion. keep independent copies or protected snapshots.

run only one [maintenance job](../../../apps/storage/kopia/app/kopiamaintenance.yaml)
at a time. for the first run, use the generated `CronJob`.
run [read-only full-file verification](../../../apps/storage/kopia/app/verification.yaml)
and restore tests separately. see [kopia verification](https://kopia.io/docs/advanced/consistency/).
