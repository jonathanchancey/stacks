"""read the last twelve complete five-minute buckets from prometheus."""

import csv
import json
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen


def main():
    step = 300
    end = int(time.time()) // step * step
    start = end - 11 * step
    query = 'max(max_over_time(node_hwmon_temp_celsius{job="node-exporter",chip=~".*coretemp.*|.*k10temp.*|.*zenpower.*"}[5m]))'
    params = urlencode({"query": query, "start": start, "end": end, "step": step})
    url = "http://kube-prometheus-stack-prometheus.observability.svc:9090/api/v1/query_range"
    with urlopen(f"{url}?{params}", timeout=10) as response:
        result = json.load(response)
    if result["status"] != "success":
        raise RuntimeError("prometheus could not read the thermal series")

    series = result["data"]["result"]
    values = dict(series[0]["values"]) if series else {}
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["bucket_end_utc", "max_cpu_celsius"])
    for timestamp in range(start, end + 1, step):
        instant = datetime.fromtimestamp(timestamp, timezone.utc)
        writer.writerow([instant.isoformat(), values.get(timestamp, "")])


if __name__ == "__main__":
    main()
