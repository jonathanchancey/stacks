# amp orbs

run [.agents/setup](setup) from the repository root. it installs nix, builds
the `toolchain` profile at `~/.local/state/stacks/orb-tools` and caches the
[development shell](../tools/readme.md). inside this repository, login
shells load the cache and select the orb kubeconfig if it exists.

after you change `flake.nix`, `flake.lock` or `tools/nix`, rerun `.agents/setup`.
open a new login shell or use `nix develop --command` immediately.

## connect to bastille

without project credentials, [.agents/resume](resume) skips the tunnel.
to set up read-only orb access, use the amp cli from a workstation with
bastille as its current kubectl context. you need permission to read the
`cloudflare-amp-stacks` secret in `network` and update the amp project.

1. run [`nix develop --command task amp:sync-access-token`](../tools/taskfiles/amp/taskfile.yaml)
   to copy the [cloudflare service token](../flux/bastille/apps/network/cloudflare/readme.md)
   into amp project secrets.
2. set the project variable `KUBE_CA_DATA` to the base64 ca from this command.

   ```sh
   kubectl config view --raw --minify --flatten -o jsonpath='{.clusters[0].cluster.certificate-authority-data}'
   ```

3. in an existing orb, run `amp orb restart-processes` to load the new credentials.
4. if the tunnel does not start, run `.agents/resume`.
5. in a new login shell, verify access with `kubectl auth whoami` and `kubectl get pods -A`.
   `kubectl auth can-i list secrets -A` must return `no`.

## diagnose access failures

`.agents/resume` writes the kubeconfig and starts the private `bastille-api`
tunnel. it uses python and cloudflared from the `toolchain` profile.
if the listener fails, inspect `amp orb service logs bastille-api`.
never expose the tunnel through a portal or disable kubernetes tls verification.

cloudflare checks the service token. [`.agents/kube-token`](kube-token) supplies
short-lived tokens for the current thread. the [api server](../flux/bastille/talos/patches/controlplane.yaml)
maps the workload identity to `amp:stacks`. the [role binding](../flux/bastille/apps/auth-system/roles/app/amp-clusterrolebinding.yaml)
grants the group the `view` role. the orb gets no access to kubernetes
secrets or the talos api through this setup.
