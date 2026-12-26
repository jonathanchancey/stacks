# heaps

[heaps-config](ks.yaml) manages the namespace, policies and flux objects from
stacks. the [source](app/gitrepository.yaml) and [workload reconciliation](app/ks.yaml)
in `flux-system` use the same name, `heaps`. the read-only deploy key stays in
[git.sops.yaml](app/git.sops.yaml). keep the common sops component out of `heaps`.

the source includes only plain workload manifests under `deploy/<app>/`.
flux generates the resource list. keep its filename filters aligned with
`./render` in the private repository. exclude kustomization files to prevent
controller-side fetches of remote bases.

[rbac](app/rbac.yaml) limits writes to deployments, services and http routes
in `heaps`. [admission](app/admission.yaml) limits sites to
`heaps-<name>.chancey.dev` on `network/edge`. [network policy](app/networkpolicy.yaml)
allows ingress from that gateway on tcp 8080 and denies egress.

## release or pause

the source follows `deploy/bastille` in the private repository. review the
merged commit and its `./render` output before advancing that branch with
`git push origin <reviewed-sha>:refs/heads/deploy/bastille`. use fast-forwards
only. public renders use an empty local source, which requires a branch ref.

check the revision with `flux get source git heaps -n flux-system`. before
resuming a paused workload, verify that `heaps-config` is ready and check the
workload diff. after resuming, check `flux get kustomization heaps -n flux-system`
and route acceptance.

set `suspend: true` on the workload reconciliation in git to pause updates.
pause the source separately to stop fetching. existing workloads continue
running. roll back by promoting a revert. pruning is off and the reconciler
cannot delete resources, so remove retired workloads explicitly.
