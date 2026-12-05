# miniflux

the [helm release](app/helmrelease.yaml) stops the old pod before starting the
new version, which runs database migrations before serving requests. expect a
brief interruption during upgrades. flux retries a failed upgrade with the
selected version.

before upgrading, confirm a recoverable database point. to downgrade across a
schema change, follow the [database recovery procedure](../../../../../docs/bastille-backups.md#recovery)
to a separate cluster, then restore only the miniflux database to the
pre-upgrade point before reverting the image.
