# development

enable `nix-command` and `flakes` in nix. run `nix develop` for an interactive
shell, or run a single command from the repository root.

```bash
nix develop --command task test-all CLUSTER=bastille NAMESPACE=default
nix develop --command task flux:test-ns CLUSTER=bastille NAMESPACE=automation
nix flake check --no-update-lock-file
```

set `CLUSTER` and `NAMESPACE` to run without a kubeconfig. otherwise, tasks
use your kubectl context. flate still downloads charts and sources.

## validate manifests

`task conform` checks the manifests in git. `task conform-rendered` also
checks helm output. `task test-all` runs both checks and the flux tests.
use the rendered manifests for review only. do not apply them.

[flate](scripts/flate.sh) uses an [empty local source](scripts/fixtures/heaps/deploy/fixture/service.yaml)
for `heaps`. validate private workloads in their own repository.

when you upgrade the cluster, update the kubernetes version, api capabilities
and image platforms in [flate.yaml](flate.yaml). if a template needs a value
from sops or openbao, add a dummy value to [flate-supply.yaml](flate-supply.yaml).

## update the toolchain

the default [shell](../flake.nix) and [ci](../.github/workflows/readme.md)
use the same [flate package](nix/flate.nix). renovate updates the version
only. update the hashes for all platforms in the same change.

update [flake.lock](../flake.lock) to refresh nixpkgs and its `cacert` bundle.
the shell and `toolchain` wrappers set `NIX_SSL_CERT_FILE`, `SSL_CERT_FILE`,
`SSL_CERT_DIR` and `REQUESTS_CA_BUNDLE` to nix store paths.
explicit ca settings such as kubeconfig ca data still apply.
host tools and separate virtual environments keep their own defaults.

during `nix flake check`, the [trust test](nix/check-trust.py) must reject
all twelve chains from the [emudhra advisory](https://emudhra.we-have-a-problem.com/).
the test uses the disclosure date so expired certificates cannot hide a
trust regression. the cluster has a [separate bundle](../flux/bastille/components/public-ca/readme.md).

if you use an orb, [refresh its cached shell](../.agents/readme.md) after
you change the toolchain.

## analyze repository history

the `theseus` shell adds [git-of-theseus](nix/git-of-theseus.nix) to the
default tools. the first run builds or downloads the history tools.
run `nix develop .#theseus` or call the
[history tasks](taskfiles/theseus/taskfile.yaml) directly.

```bash
nix develop .#theseus --command task theseus:all CLUSTER=bastille NAMESPACE=default
```
