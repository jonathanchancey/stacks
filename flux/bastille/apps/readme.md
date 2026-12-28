# apps

each directory is a namespace with one directory per app.

```text
<namespace>/
  namespace.yaml          labels and annotations. kustomize fills in the name
  kustomization.yaml      the namespace name and its apps
  <app>/
    ks.yaml               what flux applies, and after which apps
    app/
      kustomization.yaml  the manifests to apply
      helmrelease.yaml    chart, version and values
```

## add an app

1. copy [reloader](kube-system/reloader/ks.yaml). change `name`, `path` and `targetNamespace`.
2. in its [helmrelease](kube-system/reloader/app/helmrelease.yaml), change `name`, the chart `url` and `tag`, and `values`.
   for app-template charts, keep `verify` as in [mosquitto](automation/mosquitto/app/helmrelease.yaml).
3. list `./<app>/ks.yaml` in the namespace's `kustomization.yaml`.
4. from the repository root, run `nix develop --command task test-all CLUSTER=bastille`.

keep fields in alphabetical order, with helm `values` last.

## what to leave out of ks.yaml

- `metadata.namespace`, and `namespace` under `dependsOn` for apps in the same
  namespace. the namespace's `kustomization.yaml` supplies it.
- `decryption`, `retryInterval`, `timeout` and helm remediation.
  [config/ks.yaml](../config/ks.yaml) sets them for every app and overrides a local value.
- `postBuild`, unless a manifest or component reads a `${VARIABLE}`.

if other apps depend on this one, add `wait: true` to check everything it applies,
or `healthChecks` to check only the resources you list. `wait` overrides
`healthChecks`. without either, dependents start as soon as the manifests are
applied. for custom resources, see how [kritika](kritika-system/kritika/ks.yaml)
checks its database.

## before you rename or move

flux deletes whatever disappears from git. renaming a flux kustomization, or
moving it to another namespace, can delete everything it manages except objects
marked `prune: disabled`. changing a helmrelease's name, `releaseName` or chart
name uninstalls the old release first.
