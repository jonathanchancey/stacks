# kritika

[kritika](https://kritika.home-operations.com/) reviews pull requests through a github app. configuration lives in [the helmrelease](app/helmrelease.yaml); [the flux kustomizations](ks.yaml) reconcile the database separately from the app.

## credentials and startup

the helmrelease references github app credentials and an openrouter key from `app/secrets.sops.yaml`. decrypt it with sops on a trusted machine to update them; never commit plaintext credentials.

1. register a github app using [upstream's permissions and events](https://kritika.home-operations.com/setup/#register-the-github-app). use `https://kritika-webhook.chancey.dev/hooks/github` for webhooks. its public route accepts only `POST /hooks/github`; the dashboard at `https://kritika.chancey.dev` uses `network/envoy-internal`.
2. set `KRITIKA_GITHUB_CLIENT_ID`, `KRITIKA_GITHUB_PRIVATE_KEY`, and `KRITIKA_OPENROUTER_API_KEY` in the encrypted app secret. set the github webhook secret to its `KRITIKA_GITHUB_WEBHOOK_SECRET` value. keep the helmrelease's `config.apps.github.accounts` aligned with the installation accounts.
3. install the app on the intended repositories, then enable them on the account's repositories page in kritika. check database extensions and roles, bucket binding, and helmrelease readiness before testing a review.

indexing uses qwen3 embeddings through openrouter. model, dimensions, query prompt, and similarity threshold live under `config.embedding` in the helmrelease. after changing the model, dimensions, or document prompt, reindex enabled repositories from the queue page. see [upstream's embedding configuration](https://kritika.home-operations.com/models/#the-embedder).

rook creates the cache credentials in the `kritika-cache` secret. the bucket has a three-day expiry and a size cap; it is disposable cache, not a database backup.

preserve the [bound cache claim](app/objectbucketclaim.yaml) through app removal
or reinstall. with rook 1.21.2 and later, a new claim has a different uid and the
dynamic `ceph-bucket` class rejects the retained bucket owned by the old claim.
if only the bucket remains, use an administrator-managed
[existing-bucket storage class](https://rook.io/docs/rook/v1.21/Storage-Configuration/Object-Storage-RGW/ceph-object-bucket-claim/#storageclass)
to keep it, or approve deletion of the disposable cache before recreating the claim.

## chatgpt sign-in

reviews and [renovate confidence scores](app/helmrelease.yaml#L44) use a chatgpt plus or pro plan. scores are advisory: merge gating and automatic approvals are disabled. indexing uses separately billed openrouter embeddings; chatgpt cannot supply embeddings.

run these commands on the machine with your browser, using the same pod in both terminals:

```sh
kubectl -n kritika-system get pods -l app.kubernetes.io/name=kritika
kubectl -n kritika-system port-forward pod/POD_NAME 1455:1455 --address 127.0.0.1
```

```sh
kubectl -n kritika-system exec -it POD_NAME -- /kritika chatgpt login chatgpt
```

open the printed url and stop the forward after confirmation. tokens persist in postgres and refresh automatically; repeat sign-in if revoked. reviews and scores share your plan's allowance. see [upstream's plan documentation](https://kritika.home-operations.com/models/#chatgpt-plans).

## database and isolation

the dedicated cnpg cluster uses postgres 18 and vectorchord. preserve the owner and application credentials in `database/secrets.sops.yaml` with the database. runners report through the gateway. keep the vectorchord image version and `database/database.yaml` extension version aligned. image volumes require a compatible kubernetes/container runtime; see [upstream's database prerequisites](https://kritika.home-operations.com/database/).

two postgres instances use separate ceph volumes. replication is not a backup: no backup schedule is configured for this cluster. establish backups before relying on its review history and saved chatgpt session. the cluster is protected from flux pruning; removing its manifests does not delete it.

the chart's admission and network policies remain enabled. runners reach providers through kritika's gateway; only service pods get the extra ceph rgw egress rule. no `gvisor` runtime is assumed: add `runner.podTemplate.spec.runtimeClassName` only after installing and verifying a sandboxed runtime. fork reviews are excluded.

## database recovery

before an upgrade with a database migration, drain runner jobs and stop kritika
through gitops. [back up and test the restore](../../../../../tools/resources/cloudnative-pg/kritika-restore-test/readme.md),
then keep the encrypted backup and matching git revision through the upgrade.
after flux reconciles, check that a real review reaches github.

to roll back a migration, stop kritika and restore the backup to a separate
cluster. through gitops, switch the previous chart's database uris and network
policies to the restored read-write service before starting it. versions with
direct database access from runners also need the runner uri and postgres
access on tcp 5432. see [upstream's runner migration notes](https://github.com/home-operations/kritika/pull/1343).
