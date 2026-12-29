# copyparty

[file sharing](https://copyparty.chancey.dev) for files on the nas.
[envoy](identity/securitypolicy.yaml) signs people in with
[kanidm](identity/oauth.yaml). members can read, change and delete every file.

## membership

git creates the `copyparty-users` group and leaves its members to kanidm.

```sh
kanidm group add-members copyparty-users <account> --name idm_admin
```

## storage

files live in `copyparty/` on the [nfs export](app/helmrelease.yaml). copyparty
creates the directory. the pod must run as the user that owns the export, or
uploads fail. volsync does not back up these files, so protect them with
snapshots on the nas.

the `copyparty` pvc holds the search index and thumbnails. copyparty rebuilds
them if the pvc is lost. files added directly on the nas appear in search after
a restart.

## access

[copyparty.conf](app/resources/copyparty.conf) gives everyone who reaches the pod
full access. the [network policy](app/networkpolicy.yaml) admits only envoy, so
keep it in place. webdav and command-line clients cannot complete the browser sign-in.
