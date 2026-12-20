# public ca bundle

the [component](kustomization.yaml) creates a configmap in each namespace
that includes it. selected clients mount the configmap at `/etc/ssl/certs`.
`SSL_CERT_FILE` selects `ca-certificates.crt`. `SSL_CERT_DIR` limits directory
lookups to that mount so clients skip the image's old roots.
envoy uses the same file for system trust and oidc token requests.

barman requires a secret for [`endpointCA`](../../apps/database/cloudnative-pg/cluster/objectstore.yaml).
the [database kustomization](../../apps/database/kustomization.yaml) creates
it from the same file. the plugin sets `AWS_CA_BUNDLE` so backup clients
use this bundle in place of botocore's roots.

## update the bundle

[ca-bundle.crt](ca-bundle.crt) is an unmodified copy of
[`cacert-2026-10-20.pem`](https://curl.se/ca/cacert-2026-10-20.pem).
its sha256 is `796f1389bfea13c0ed78f663b765baaff54a508e5483786bd6ece73c5e3e3cbe`.

1. download a dated [mozilla bundle from curl](https://curl.se/docs/caextract.html).
2. verify the published sha256 before you replace the file. preserve the mpl-2.0 license.
3. verify that openssl rejects each of the twelve [emudhra chains](https://emudhra.we-have-a-problem.com/).

   ```sh
   openssl verify -purpose sslserver -no-CApath -no-CAstore -CAfile BUNDLE -untrusted CHAIN CHAIN
   ```

4. from the repository root, run `rg public-ca-bundle flux/bastille` to find every reference.
5. update the date in the configmap name, the database secret name and all references.
   keep the old resources until all clients switch. the new mount names
   trigger a rollout so controllers reload cached roots.
6. run the [root check](../../../../tools/scripts/check-public-ca.py) and the manifest tests from the repository root.

   ```sh
   nix develop --command python3 tools/scripts/check-public-ca.py flux/bastille/components/public-ca/ca-bundle.crt
   nix develop --command task test-all CLUSTER=bastille NAMESPACE=default
   ```

7. verify git, registry, acme, identity provider, cloud api and backup connections.
8. inspect the barman pod volumes. if the `endpointCA` mount is absent, recreate the pods.
9. verify that backups succeed.

## bootstrap and recovery

[seed the configmaps](../../bootstrap/readme.md) before you install cert-manager
and flux. `bastille-apps` then manages the namespace resources.

if a pod cannot mount its trust store, restore the missing resource or key
from `ca-bundle.crt` before you restart the controller. keep the mount mandatory
and tls verification enabled.

if a service fails verification, inspect its full certificate chain.
update the service certificate or the reviewed bundle. never restore a compromised root.

this bundle does not change private kubernetes or runner mtls authorities.
talos nodes, api server oidc, ci containers and embedded trust stores use
separate trust settings.
