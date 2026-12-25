# kritika encrypted restore check

from the repo root in `nix develop`, set these paths before taking a backup.

- `RECOVERY_DIR` is a private directory outside git.
- `ARCHIVE_IDENTITY_FILE` contains one dedicated native age identity.
  retain it separately from the archive and flux.
- `CREDENTIALS_IDENTITY_FILE` contains the sops identity for the database
  credentials in the selected revision.

stop kritika writes before taking a backup for rollback.

```bash
set -euo pipefail
umask 077
work=$(mktemp -d "${RECOVERY_DIR:?}/kritika-pre-upgrade.XXXXXX")
archive=$work/kritika.dump.age
recipient=$(age-keygen -y "${ARCHIVE_IDENTITY_FILE:?}")
source_pod=$(kubectl --context bastille -n kritika-system get cluster kritika-postgres \
  -o jsonpath='{.status.currentPrimary}')
kubectl --context bastille -n kritika-system exec "$source_pod" -c postgres -- \
  pg_dump --format=custom --dbname=kritika |
  age --recipient "$recipient" --output "$archive.partial"
age --decrypt --identity "$ARCHIVE_IDENTITY_FILE" "$archive.partial" >/dev/null
mv -- "$archive.partial" "$archive"
```

for an existing backup, use its original `ARCHIVE_IDENTITY_FILE` and set
`archive` to the encrypted dump. check out its git revision and select
the matching `CREDENTIALS_IDENTITY_FILE`. restore into the isolated cluster.

```bash
set -euo pipefail
umask 077
restore=tools/resources/cloudnative-pg/kritika-restore-test
credentials=flux/bastille/apps/kritika-system/kritika/database/secrets.sops.yaml
kustomize build --load-restrictor=LoadRestrictionsNone "$restore" |
  yq 'select(.kind == "Namespace")' | kubectl --context bastille create -f -
kustomize build --load-restrictor=LoadRestrictionsNone "$restore" |
  yq 'select(.kind == "NetworkPolicy")' | kubectl --context bastille apply -f -
SOPS_AGE_KEY_FILE="${CREDENTIALS_IDENTITY_FILE:?}" sops decrypt "$credentials" |
  yq '.metadata.namespace = "kritika-restore-test" |
      .metadata.labels."stacks.chancey.dev/cleanup" = "required"' |
  kubectl --context bastille create -f -
kustomize build --load-restrictor=LoadRestrictionsNone "$restore" |
  yq 'select(.kind != "Namespace" and .kind != "NetworkPolicy")' |
  kubectl --context bastille apply -f -
kubectl --context bastille -n kritika-restore-test wait --for=condition=Ready \
  cluster/kritika-postgres --timeout=10m
kubectl --context bastille -n kritika-restore-test wait --for=jsonpath='{.status.applied}'=true \
  databaserole/kritika-app databaserole/kritika-runner --timeout=5m
restore_pod=$(kubectl --context bastille -n kritika-restore-test get cluster kritika-postgres \
  -o jsonpath='{.status.currentPrimary}')
age --decrypt --identity "${ARCHIVE_IDENTITY_FILE:?}" "$archive" |
  kubectl --context bastille -n kritika-restore-test exec -i "$restore_pod" -c postgres -- \
  pg_restore --create --exit-on-error --dbname=postgres
```

for a fresh backup, compare the restored database with the source while
writes are still stopped. skip this comparison for historical backups.
if role memberships differ, restore them from the role configuration.

```bash
kubectl --context bastille -n kritika-system exec -i "$source_pod" -c postgres -- \
  psql -XAt --dbname=kritika < "$restore/verify.sql" > "$work/source.check"
kubectl --context bastille -n kritika-restore-test exec -i "$restore_pod" -c postgres -- \
  psql -XAt --dbname=kritika < "$restore/verify.sql" > "$work/restore.check"
cmp -s "$work/source.check" "$work/restore.check"
rm -- "$work/source.check" "$work/restore.check"
```

check the application login and a query over loopback.

```bash
SOPS_AGE_KEY_FILE="${CREDENTIALS_IDENTITY_FILE:?}" sops decrypt "$credentials" |
  yq -er 'select(.metadata.name == "kritika-postgres-app") | .stringData.password' |
  kubectl --context bastille -n kritika-restore-test exec -i "$restore_pod" -c postgres -- \
  sh -c '
    IFS= read -r PGPASSWORD || exit 1
    export PGPASSWORD PGSSLMODE=require
    psql -XAtw --set=ON_ERROR_STOP=1 --host=127.0.0.1 --username=kritika_app \
      --dbname=kritika --command="select count(*) >= 0 from public.reviews"
  ' | grep -Fxq t
```

remove the test namespace and keep the encrypted archive with its git revision.

```bash
kubectl --context bastille delete namespace \
  -l 'kubernetes.io/metadata.name=kritika-restore-test,stacks.chancey.dev/cleanup=required'
```
