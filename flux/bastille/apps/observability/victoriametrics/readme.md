# metrics

edit the original `ServiceMonitor`, `PodMonitor`, `Probe` and `PrometheusRule`
resources. the [operator](../victoria-metrics-operator/app/helmrelease.yaml)
maintains their victoria equivalents across namespaces.

[vmagent](../victoria-collectors/app/vmagent.yaml) fills in missing `cluster`
labels. preserve existing values for ceph and database rules. control-plane
monitors use the `control-plane` scrape class for the projected account token.

[vmalert](../victoria-collectors/app/vmalert.yaml) sends alerts to alertmanager
and writes recordings to [victoriametrics](app/helmrelease.yaml) asynchronously.
allow an evaluation interval for dependent rules to see new recordings.

[grafana](../grafana/app/helmrelease.yaml) keeps the `prometheus` datasource uid.
if [metrics freshness](../gatus/app/resources/config.yaml) fails, check vmagent
at `/api/v1/targets`, its remote write queue and vmalert at `/api/v1/rules`.
