# copyparty

[file sharing](https://copyparty.chancey.dev) for files on the nas. people sign in
with [kanidm](identity/oauth.yaml), and only `operators` get in. they can read,
change and delete every file.

## storage

files live in `copyparty/` on the [nfs export](app/helmrelease.yaml). copyparty
creates the directory. the pod must run as the user that owns the export, or
uploads fail. volsync does not back up these files, so protect them with
snapshots on the nas.

the `copyparty` pvc holds the search index and thumbnails. copyparty rebuilds
them if the pvc is lost. files added directly on the nas appear in search after
a restart.

## access

[envoy](identity/securitypolicy.yaml) checks the `copyparty_access` claim on every
request. [add or remove people](../../auth-system/kanidm-managed/readme.md#access-groups)
in kanidm. a removed member loses access within 15 minutes, when their token expires.

[copyparty.conf](app/resources/copyparty.conf) gives everyone who reaches the pod
full access. the [network policy](app/networkpolicy.yaml) admits only envoy, so
keep it in place. webdav and command-line clients cannot complete the browser sign-in.
