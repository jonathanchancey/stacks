# hubble mcp

`observe_flows` reports recent hubble verdicts and drop reasons between two known kubernetes workload owners.

## connect your mcp client

1. build the binary with go 1.26.6 or later.

   ```sh
   cd tools/hubble-mcp
   mkdir -p "$HOME/.local/bin"
   go build -o "$HOME/.local/bin/hubble-mcp" .
   ```

2. use a bastille kubeconfig with access to port-forward the relay. keep the forward running in a separate terminal on the same machine as your mcp client.

   ```sh
   kubectl --context bastille -n kube-system port-forward --address 127.0.0.1 svc/hubble-relay 4245:80
   ```

   use a trusted workstation. kubernetes authorizes the port-forward using your
   kubeconfig identity. while the forward is open, any process on the machine
   can reach the full relay api over the unencrypted local port.

3. register `hubble-mcp` as a local stdio server using the binary's absolute path. if you change the local forward port, pass `-port` with the same port to `hubble-mcp`.

press `ctrl-c` in the port-forward terminal when you finish.

## query a workload pair

call `observe_flows` with both namespaces and the exact workload owner kinds and names reported by hubble. kinds are case-sensitive. swap `source` and `destination` to check the reverse direction.

```json
{
  "source": {"namespace": "web", "kind": "Deployment", "name": "frontend"},
  "destination": {"namespace": "data", "kind": "StatefulSet", "name": "backend"},
  "lookback_seconds": 60,
  "limit": 30,
  "drops_only": true
}
```

`lookback_seconds` defaults to 60 and accepts 1 to 300 seconds. `limit` defaults to 30 and accepts 1 to 100 rows. omit `drops_only` to include every verdict. each row contains a timestamp, verdict, and drop reason when applicable.

hubble reads retained events from per-node ring buffers. entries with missing workload owner metadata are outside this query, and an empty result cannot establish that traffic was absent. `observation_gap` flags reported peer or event loss, missing peer confirmation, an event outside the requested scope, or a query that stopped early.

rows follow relay stream order. when the tool returns results after hitting a limit or deadline, it sets both `truncated` and `observation_gap`. later matches may have been omitted. shorten the lookback or set `drops_only` to narrow the query.
