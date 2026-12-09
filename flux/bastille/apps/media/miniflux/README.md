# miniflux

use the [local mcp server](../../../../../tools/miniflux-mcp/readme.md) to
search stored entries or pull recent posts for a digest.

the [helm release](app/helmrelease.yaml) stops the old pod before starting the
new version, which runs database migrations before serving requests. expect a
brief interruption during upgrades. flux retries a failed upgrade with the
selected version.

before upgrading, confirm a recoverable database point. to downgrade across a
schema change:

1. recover the pre-upgrade point into a separate cluster using the
   [database recovery procedure](../../../../../docs/bastille-backups.md#recovery).
2. set `spec.values.controllers.miniflux.replicas` to `0` in git. wait for flux
   to reconcile and every miniflux pod to terminate.
3. restore only the miniflux database from the recovery cluster.
4. revert the image and restore the original replica count in the same git
   change so the older image starts against the restored database.
