# bastille thermals

use the node selector to compare nodes. select a detail metric to see its
history. the filterable inventory table shows all current values, even zero
and negative readings. it also shows limits and alarm flags.

edit queries and node filters in [thermals.json](thermals.json).
follow the [dashboard instructions](../../grafana/readme.md).
new sensors on selected nodes appear automatically.

## find a missing reading

1. use `talosctl` to inspect `/sys/class/hwmon` and `/sys/class/thermal` on the node.
2. inspect `node_scrape_collector_success` for the `hwmon` and `thermal_zone` collectors.
3. review the [node-exporter settings](../app/helm/values.yaml).

sensor availability depends on the hardware and kernel drivers. some
motherboard inputs have no wiring or calibration. thermal zones can repeat
cpu package readings. nvme device numbers can change.

the dashboard does not infer voltage scaling or safe temperature limits.
metric names give the exporter units. other fields show raw values.
the [hwmon collector](https://github.com/prometheus/node_exporter/blob/v1.11.1/collector/hwmon_linux.go)
scales `node_hwmon_temp_crit_alarm_celsius` as a temperature. the sensor
reports an alarm flag.
