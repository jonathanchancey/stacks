# kaniop

[the helmrelease](app/helmrelease.yaml) manages the kanidm operator and its crds.
follow the [upstream upgrade guide](https://github.com/pando85/kaniop/blob/v0.25.0/Documentation/src/upgrade/index.md#minimum-supported-upgrade-source)
before changing the chart version.

## verify the management endpoint

after upgrading to 0.25.2 or later, check that `kanidm-managed` has the
`kaniop.rs/management-writer` annotation set to `kanidm-managed-default-0`.
the EndpointSlice for the generated `kanidm-managed-mgmt-*` service in
`auth-system` must have a ready endpoint targeting that pod. the operator uses
this service for identity management. the gateway backend remains
`kanidm-managed`.

check that `status.ready` is true on the `KanidmOAuth2Client` resources
`automation/albedo` and `auth-system/openbao`.

## remove retired migration permissions

after upgrading from 0.20.0 to 0.25.0, run the
[cleanup script](../../../../../tools/resources/kaniop/cleanup-crd-migrator.sh)
with the `bastille` kubectl context available. helm leaves the migration hook
permissions behind. the script checks that the release is ready and the retired
jobs have finished, then removes and verifies the five release-specific objects.

```sh
nix develop --command bash tools/resources/kaniop/cleanup-crd-migrator.sh
```

retain migration backup secrets until they are no longer needed for recovery.
see [upstream's cleanup guide](https://github.com/pando85/kaniop/blob/v0.25.0/Documentation/src/upgrade/index.md#clean-up-migration-leftovers).
