# miniflux

the [helm release](app/helmrelease.yaml) stops the old pod before starting the
new version, which runs database migrations before serving requests. expect a
brief interruption during upgrades. flux retries a failed upgrade with the
selected version.

before you upgrade, confirm that you can recover the database.

## runtime credentials

the [external secret](credentials/runtime.yaml) syncs five app credentials
from `kv/media/miniflux` in openbao to `media/miniflux-eso`. only `init-db`
reads the five `INIT_POSTGRES_*` keys from the [sops secret](app/secret.sops.yaml).
keep those keys out of openbao.

flux waits for `miniflux-eso` to report `Ready`. this confirms a sync.
postgres and kanidm can still reject stale credentials. before merging a
switch to this secret, compare all five synced values with the working
credentials byte for byte without printing them.

### rotate the database password

reloader can restart the pod when either secret changes. schedule downtime.

1. set `spec.values.controllers.miniflux.replicas` to `0` in git and wait
   for the pod to terminate.
2. update `DATABASE_URL` in openbao and `INIT_POSTGRES_PASS` in sops.
   wait for both secrets to sync. privately check that the decoded password
   in the url and the init password both match the new value.
3. restore the replica count in git. check that `init-db` succeeds and
   miniflux becomes ready.

### recover runtime credentials

1. recover a valid kv version. if the store is lost, retrieve the record
   from an [isolated snapshot restore](../../openbao/readme.md#restore)
   before removing the temporary server. use the five runtime fields in
   `media/miniflux-secret` as a seed only if they still match the active
   credentials. replace stale values through their issuers.
2. if the live or replacement store lacks the grants,
   [sign in as an operator](../../openbao/readme.md) and apply
   `miniflux-eso-policy` and `miniflux-eso-role` from the
   [bootstrap requests](../../openbao/server/app/server.hcl).
3. write all five verified fields together to `kv/media/miniflux` on the
   [store used by eso](credentials/secretstore.yaml). avoid printing them
   or saving plaintext files. wait for a fresh sync and compare all five
   values in `media/miniflux-eso` with the recovered record.

### roll back to sops

to roll back, verify the five runtime values in `miniflux-secret` and update
any stale copies in sops. replace the app's `envFrom` with five explicit
`secretKeyRef` entries from `miniflux-secret` so the setup password stays
in `init-db`. remove the app's `miniflux-eso` dependency in the same change.

## downgrade across a schema change

1. recover the pre-upgrade point into a separate cluster using the
   [database recovery procedure](../../database/cloudnative-pg/readme.md#recovery).
2. set `spec.values.controllers.miniflux.replicas` to `0` in git. if the sync
   is unready, remove the app's [dependency on `miniflux-eso`](ks.yaml) in
   the same change so flux can apply it. wait for every miniflux pod to terminate.
3. restore only the miniflux database from the recovery cluster.
4. once the sync recovers, restore the dependency. if it remains unavailable,
   [roll back to sops](#roll-back-to-sops) before restarting.
5. revert the image and restore the original replica count in the same git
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
