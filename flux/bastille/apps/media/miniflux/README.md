# miniflux

the [helm release](app/helmrelease.yaml) stops the old pod before starting the
new version, which runs database migrations before serving requests. expect a
brief interruption during upgrades. flux retries a failed upgrade with the
selected version.

before you upgrade, confirm that you can recover the database.

## runtime credentials

the app reads runtime credentials from `miniflux-eso`. the
[external secret](credentials/runtime.yaml) syncs all five fields from
`kv/media/miniflux` in openbao. flux waits for the sync to be ready before
updating the app. reloader restarts the pod when the secret changes.

the `init-db` container reads the five `INIT_POSTGRES_*` keys from
`miniflux-secret`. keep the init keys in the [sops secret](app/secret.sops.yaml)
and out of the openbao record. when rotating the database password, update both
`DATABASE_URL` in openbao and `INIT_POSTGRES_PASS` in sops.

### recover runtime credentials

for a bad record, recover the last valid kv version that matches the active
credentials. for loss of the store, [restore openbao](../../openbao/readme.md#restore).
if the store lacks the miniflux grants,
[sign in as an operator](../../openbao/readme.md) and apply
`miniflux-eso-policy` and `miniflux-eso-role` from the
[bootstrap requests](../../openbao/server/app/server.hcl).

if you need to seed a missing record, copy the five runtime fields from
`miniflux-secret` only if all five still match the active credentials. otherwise
recover current values from their issuers or rotate the affected credentials.
write all five fields in one kv version without printing them or saving
plaintext files. check that `kubectl -n media get externalsecret miniflux-eso`
reports ready.

to roll back, verify the five runtime values in `miniflux-secret` and update
any stale copies in sops. replace the app's `envFrom` with five explicit
`secretKeyRef` entries from `miniflux-secret` so the setup password stays
in `init-db`. remove the app's `miniflux-eso` dependency in the same change.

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
