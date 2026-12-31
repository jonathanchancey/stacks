# bootstrap

after tofu apply task to:

- fetch talosconfig output and merge kubeconfig
- apply crds, ns, and secrets

run from this directory before starting flux. set `SOPS_AGE_KEY_FILE` to a
private file with one [required flux identity](sops.md) per line. include
the legacy identity while the checkout still needs it. seed `sops-age` for
the controller and the temporary reader if this revision uses one.

```bash
kubectl apply -f namespace.yaml
kubectl create namespace cert-manager --dry-run=client -o yaml | kubectl apply -f -
for namespace in cert-manager flux-system; do
  kubectl kustomize ../components/public-ca | kubectl apply --namespace "$namespace" -f -
done
parent_reader=$(yq -er 'select(.metadata.name == "bastille-apps") |
  .spec.decryption.secretRef.name' ../config/ks.yaml) || exit 1
kubectl create secret generic sops-age --namespace flux-system \
  --from-file=age.agekey="${SOPS_AGE_KEY_FILE:?set the flux identity file}" || exit 1
if [[ "$parent_reader" != sops-age ]]; then
  kubectl create secret generic "$parent_reader" --namespace flux-system \
    --from-file=age.agekey="$SOPS_AGE_KEY_FILE" || exit 1
fi
kubectl create secret generic github-token-auth-ro \
        --namespace flux-system \
        --from-literal=username=jonathanchancey \
        --from-literal=password=(bw get password "flux-stacks-github-pat") \
        --dry-run=client \
        -o yaml | kubectl apply -f -
# renovate: datasource=github-releases depName=kubernetes-sigs/gateway-api
kubectl apply --server-side -f https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.6.1/experimental-install.yaml

# renovate: datasource=github-releases depName=prometheus-operator/prometheus-operator
kubectl apply --server-side -f https://github.com/prometheus-operator/prometheus-operator/releases/download/v0.83.0/stripped-down-crds.yaml

# ceph and kube-system label
kubectl label namespace rook-ceph pod-security.kubernetes.io/enforce=privileged
kubectl label namespace kube-system pod-security.kubernetes.io/enforce=privileged
```

seed the [public ca bundle](../components/public-ca/readme.md#bootstrap-and-recovery)
before you install cert-manager and flux. their pods need it to start.

then run `helmfile sync` from this directory, with helmfile 1.5.2 or newer. the
[releases](helmfile.yaml) read their chart, version and values from each app's
`helmrelease.yaml`, so bootstrap and flux install the same thing.

# cilium note

before reloader, ensure changes propagated with

```bash
kubectl -n kube-system rollout restart deployment/cilium-operator
kubectl -n kube-system rollout restart ds/cilium
```

# cloudflare

cloudflare-tunnel-id-secret

```yaml
---
apiVersion: v1
kind: Secret
metadata:
    name: cloudflare-tunnel-id-secret
    namespace: network
stringData:
    CLOUDFLARE_TUNNEL_ID: BLANK
```
