# cloudflared

before updating [the connector image](app/helmrelease.yaml), check the
tunnel's active replicas in cloudflare. leave room for old and new pods to
overlap within the [tunnel limit](https://developers.cloudflare.com/tunnel/configuration/).

after the deployment finishes, verify each new pod's `/ready` response shows
`readyConnections: 4`. check the pods individually because the deployment's
readiness probe can succeed with a single edge connection.

```sh
kubectl -n network get pods -l app.kubernetes.io/name=cloudflared -o name
kubectl get --raw /api/v1/namespaces/network/pods/POD_NAME:8080/proxy/ready
```
