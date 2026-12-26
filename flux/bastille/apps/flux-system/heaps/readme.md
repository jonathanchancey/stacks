# heaps

[heaps-config](ks.yaml) manages the namespace, policies and flux objects from
stacks. the [source](app/gitrepository.yaml) and [workload reconciliation](app/ks.yaml)
in `flux-system` start suspended. the read-only deploy key stays in
[git.sops.yaml](app/git.sops.yaml). keep the common sops component out of `heaps`.

the source includes only plain workload manifests under `deploy/<app>/`.
flux generates the resource list. keep its filename filters aligned with
`./render` in the private repository. exclude kustomization files to prevent
controller-side fetches of remote bases.

[rbac](app/rbac.yaml) limits writes to deployments, services and http routes
in `heaps`. [admission](app/admission.yaml) limits sites to
`heaps-<name>.chancey.dev` on `network/edge`. [network policy](app/networkpolicy.yaml)
allows ingress from that gateway on tcp 8080 and denies egress.

## enable or pause

1. verify that `heaps-config` is ready and the admission policies are enforced.
   review the private repository's merged commit and its `./render` output.
2. set `spec.ref.commit` to that full sha alongside `branch: main` and remove
   `suspend: true` from the source only. confirm the artifact matches the pin
   with `flux get source git heaps -n flux-system`.
3. check the diff against the cluster at the pinned revision. remove
   `suspend: true` from the workload reconciliation in a separate change.
   check `flux get kustomization heaps -n flux-system` and route acceptance.
4. advance the pin for reviewed releases. remove the pin only when ready to
   deploy every change on `main` automatically.

to pause updates, set `suspend: true` on the workload reconciliation in git.
pause the source too to stop fetching. existing workloads continue running.
roll back to a known good commit. pruning is off and the reconciler cannot
delete resources, so remove retired workloads explicitly.
