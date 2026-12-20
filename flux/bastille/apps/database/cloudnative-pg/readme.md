# cloudnative-pg

the [scheduled backups](cluster/kustomization.yaml) use the barman plugin.
the plugin also archives wal. keep the [`ObjectStore`](cluster/objectstore.yaml)
crd compatible with the installed operator. use the
[backup checks](../../../../../tools/resources/cloudnative-pg/readme.md)
to verify that the plugin can create a backup.

## recovery

1. identify the original `barmanObjectName` and `serverName` in the source
   cluster's plugin settings.
2. configure a separate cluster with that source under `externalClusters`.
   see the recovery example in [cluster.yaml](cluster/cluster.yaml).
3. set `bootstrap.recovery` to the source and the required recovery point.
   follow the [cloudnative-pg recovery procedure](https://cloudnative-pg.io/documentation/current/recovery/).
4. verify the restored data and run application queries before you switch connections.

## references

- [operator manual](https://cloudnative-pg.io/documentation/1.26/)
- [cluster chart](https://github.com/cloudnative-pg/charts/tree/main/charts/cluster)
- [api reference](https://cloudnative-pg.io/documentation/current/cloudnative-pg.v1/)
- [primary instances and replicas](https://cloudnative-pg.io/documentation/1.26/controller/#primary-instances-versus-replicas)
- [barman plugin migration](https://cloudnative-pg.io/plugin-barman-cloud/docs/migration/)
