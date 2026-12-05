# kritika encrypted restore check

run from the repository root with `nix develop`. set `RECOVERY_DIR` to a
protected directory outside the checkout and `AGE_IDENTITY_FILE` to the
authorized recovery identity. pause kritika writes before taking the final
pre-upgrade backup so the source and restored data can be compared.

```bash
set -euo pipefail
umask 077
work=$(mktemp -d "${RECOVERY_DIR:?}/kritika-pre-upgrade.XXXXXX")
archive=$work/kritika.dump.age
recipient=$(yq -er '.creation_rules[0].key_groups[0].age[0]' .sops.yaml)
source_pod=$(kubectl --context bastille -n kritika-system get cluster kritika-postgres \
  -o jsonpath='{.status.currentPrimary}')
kubectl --context bastille -n kritika-system exec "$source_pod" -c postgres -- \
  pg_dump --format=custom --dbname=kritika |
  age --recipient "$recipient" --output "$archive.partial"
age --decrypt --identity "${AGE_IDENTITY_FILE:?}" "$archive.partial" >/dev/null
mv -- "$archive.partial" "$archive"
```

the isolated cluster uses the production postgres image, extensions, and
database roles. it has no kritika deployment or postgres network ingress.
create a fresh test namespace and copy only the database credentials from
the [encrypted source](../../../../flux/bastille/apps/kritika-system/kritika/database/secrets.sops.yaml).

```bash
restore=tools/resources/cloudnative-pg/kritika-restore-test
credentials=flux/bastille/apps/kritika-system/kritika/database/secrets.sops.yaml
kustomize build --load-restrictor=LoadRestrictionsNone "$restore" |
  yq 'select(.kind == "Namespace")' | kubectl --context bastille create -f -
kustomize build --load-restrictor=LoadRestrictionsNone "$restore" |
  yq 'select(.kind == "NetworkPolicy")' | kubectl --context bastille apply -f -
sops decrypt "$credentials" |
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
age --decrypt --identity "$AGE_IDENTITY_FILE" "$archive" |
  kubectl --context bastille -n kritika-restore-test exec -i "$restore_pod" -c postgres -- \
  pg_restore --create --exit-on-error --dbname=postgres
```

restore without suppressing owners or privileges. compare the database owner,
roles, policies, grants, and representative row counts while the source is
quiescent. keep verification output out of git.

```bash
kubectl --context bastille -n kritika-system exec -i "$source_pod" -c postgres -- \
  psql -XAt --dbname=kritika < "$restore/verify.sql" > "$work/source.check"
kubectl --context bastille -n kritika-restore-test exec -i "$restore_pod" -c postgres -- \
  psql -XAt --dbname=kritika < "$restore/verify.sql" > "$work/restore.check"
cmp -s "$work/source.check" "$work/restore.check"
rm -- "$work/source.check" "$work/restore.check"
```

after the check, delete the test namespace, including its credentials and
database volumes. retain the encrypted archive and its matching git revision
through the rollback window. discard a partial archive and recreate the test
namespace before retrying a failed restore.

```bash
kubectl --context bastille delete namespace \
  -l 'kubernetes.io/metadata.name=kritika-restore-test,stacks.chancey.dev/cleanup=required'
```
