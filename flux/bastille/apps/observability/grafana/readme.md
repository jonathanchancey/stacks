# grafana dashboards

edit dashboards in git. the grafana operator can overwrite changes in the ui.
if you delete a `GrafanaDashboard`, the operator deletes its dashboard.
keep the uid stable so links still work.

## add a dashboard

1. add a `GrafanaDashboard` to the app's `dashboards/` directory.
   use a pinned upstream revision when possible. see [volsync](../../storage/volsync/dashboards/grafanadashboard.yaml).
2. match the [grafana instance](instance/grafana.yaml) with `dashboards: grafana` under `spec.instanceSelector.matchLabels`.
   set `spec.allowCrossNamespaceImport: true` if the dashboard is outside `observability`.
3. map upstream inputs to the [data source uids](app/helmrelease.yaml).
   `prometheus` queries victoriametrics. `loki` queries loki.
   mappings cannot replace hard-coded uids in upstream queries.
4. include the resource in [dashboards/kustomization.yaml](../../storage/volsync/dashboards/kustomization.yaml).
   use a separate [flux kustomization](../../storage/volsync/ks.yaml) for `dashboards/`; leave the app's kustomization pointed at its existing directory.
5. if the dashboard does not appear, inspect its `DashboardSynchronized` condition.

if upstream lacks the dashboard or needs corrections, use local json or jsonnet.
remove cached results and local selections from exports before you commit them.
disable flux substitution to preserve grafana variables. see the
[thermals configmap](../kube-prometheus-stack/dashboards/kustomization.yaml).

keep the dashboard sidecar disabled so only the operator manages dashboards.
keep the empty file providers in the [helm release](app/helmrelease.yaml).
after a restore, they release ownership of older dashboards without deleting them.
