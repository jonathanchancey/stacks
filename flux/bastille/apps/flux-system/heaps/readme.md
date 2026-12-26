# heaps

[heaps-config](ks.yaml) manages the namespace, policies and flux objects from
stacks. the [source](app/gitrepository.yaml) and [workload reconciliation](app/ks.yaml)
in `flux-system` start suspended. the read-only deploy key stays in
[git.sops.yaml](app/git.sops.yaml). keep the common sops component out of `heaps`.

[rbac](app/rbac.yaml) limits writes to deployments, services and http routes
in `heaps`. [admission](app/admission.yaml) limits sites to
`heaps-<name>.chancey.dev` on `network/edge`. [network policy](app/networkpolicy.yaml)
allows ingress from that gateway on tcp 8080 and denies egress.

## enable or pause

1. review `deploy/` on the private repository's `main`. keep resources local
   and secret-free. the flux controller builds them outside the pod network policy.
2. check that `heaps-config` is ready and the admission policies are enforced.
   remove `suspend: true` from the source in a separate change. check the fetched
   revision with `flux get source git heaps -n flux-system`.
3. review the rendered workload against the cluster before removing
   `suspend: true` from the workload reconciliation. check
   `flux get kustomization heaps -n flux-system` and route acceptance.

to pause updates, set `suspend: true` on the workload reconciliation in git.
pause the source too to stop fetching. existing workloads continue running.
revert updates in the private repository. pruning is off and the reconciler
cannot delete resources, so remove retired workloads explicitly.
