# heaps

[heaps-config](ks.yaml) manages the namespace, policies and flux objects from
stacks. the [source](app/gitrepository.yaml) and [workload reconciliation](app/ks.yaml)
in `flux-system` use the same name, `heaps`. the read-only deploy key stays in
[git.sops.yaml](app/git.sops.yaml). keep the sops age key out of `heaps`.

the source includes only plain workload manifests under `deploy/<app>/`.
flux generates the resource list. keep its filename filters aligned with
`./render` in the private repository. exclude kustomization files to prevent
controller-side fetches of remote bases.

[rbac](app/rbac.yaml) limits writes to deployments, services and http routes
in `heaps`. [admission](app/admission.yaml) limits sites to
`heaps-<name>.chancey.dev` on `network/edge`, or on `network/envoy-external`
for public sites. [network policy](app/networkpolicy.yaml) allows ingress from
those gateways on tcp 8080 and denies egress.

## public sites

public routes are reachable through cloudflare without a login. admission
requires a path prefix of at least 32 characters. it is the only secret, so
generate it with `openssl rand -hex 16`.

[rendezvous](app/rendezvous.yaml) can also reach one port on one tailnet
device, and reads downloads from the `rendezvous` folder in
[copyparty](../../storage/copyparty/readme.md). to remove it, first drop the
claim from the deployment in `heaps` and wait for the rollout. then delete that
file and its entry in the [kustomization](app/kustomization.yaml) together, and
the `tag:heaps` entries in the live [tailnet policy](../../tailscale/readme.md#enroll-the-operator).

## game servers

[rendezvous-career](rendezvous-career/server.yaml) and
[rendezvous-testing](rendezvous-testing/server.yaml) use `udp:8802` for gameplay.
their deployments and versions live in `heaps`. saves stay on claims that flux
never prunes.

share each device with its players. keep the existing tailnet grant for the owner
and `autogroup:shared` to `tag:heaps` on `udp:8802`. group recovery also needs
`tcp:8802` on that grant. both games have the same players. the tcp grant is
pending and must be confirmed separately before testing recovery over tailscale.

only testing exposes tcp through its service and network policy. the grant alone
does not enable recovery on career.

## release or pause

the source follows `main` in the private repository. review `./render` before
merging. flux picks up changes automatically on its next poll.

check the revision with `flux get source git heaps -n flux-system`. before
resuming a paused workload, verify that `heaps-config` is ready and check the
workload diff. after resuming, check `flux get kustomization heaps -n flux-system`
and route acceptance.

set `suspend: true` on the workload reconciliation in git to pause updates.
pause the source separately to stop fetching. existing workloads continue
running. roll back by reverting the change on `main`. pruning is off and the reconciler
cannot delete resources, so remove retired workloads explicitly.
