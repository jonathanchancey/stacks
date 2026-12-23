# miniflux

the [helm release](app/helmrelease.yaml) stops the old pod before starting the
new version, which runs database migrations before serving requests. expect a
brief interruption during upgrades. flux retries a failed upgrade with the
selected version.

before you upgrade, confirm that you can recover the database.

## runtime credentials

the [external secret](credentials/runtime.yaml) syncs the five runtime fields
from `kv/media/miniflux` to `miniflux-eso`. keep `INIT_POSTGRES_*` out of this
record. the [helm release](app/helmrelease.yaml) still uses `miniflux-secret`.

the [bootstrap requests](../../openbao/server/app/server.hcl) grant read access
on a fresh store. for an initialized store or after restoring a snapshot that
predates these requests, [sign in as an
operator](../../openbao/readme.md) and apply the `miniflux-eso-policy` and
`miniflux-eso-role` requests through the api.

to seed the record, copy only the five fields named in the external secret from
`media/miniflux-secret` into a single kv version. pass the decoded values
directly to openbao without printing them or writing plaintext files. restore
all five fields together. before switching the app, check that
`kubectl -n media get externalsecret miniflux-eso` reports ready and compare
the synced values with `miniflux-secret` without printing them.

## downgrade across a schema change

1. recover the pre-upgrade point into a separate cluster using the
   [database recovery procedure](../../database/cloudnative-pg/readme.md#recovery).
2. set `spec.values.controllers.miniflux.replicas` to `0` in git. wait for flux
   to reconcile and every miniflux pod to terminate.
3. restore only the miniflux database from the recovery cluster.
4. revert the image and restore the original replica count in the same git
   change so the older image starts against the restored database.

## home-ops daily

[import](https://miniflux.chancey.dev/import) [home-ops-daily.opml](home-ops-daily.opml)
to add the feed under `homelab`. the file selects the application proxy for this
subscription. the proxy listens on pod loopback and answers only
`http://home-ops-daily.invalid/feed.atom`. leave it unchecked for other feeds.

before changing the application proxy, check for existing subscriptions with
`fetch_via_proxy` enabled and no `proxy_url`. clear that setting on unrelated
feeds before rollout.

the [daily container](app/resources/daily.py) ranks public commit subjects from
the `k8s-at-home` and `kubesearch` topics at 12:00 utc. it checks up to 100
commits per repository, sampling the top 25 active repositories by stars and
rotating 15 more. edit `TOPICS` for weekly coverage and `NOISE` for exclusions.

miniflux stores past entries. the container rebuilds the latest issue on startup.
if the feed is stale, check `kubectl logs -n media deploy/miniflux -c daily`.
when github quota runs low, the feed shows the smaller sample and retries
after an hour.
