# albedo

the browser route uses envoy oidc with the kaniop-managed client in
[`identity/oauth.yaml`](identity/oauth.yaml). only members of `albedo-users` receive the
required scopes. edit the membership with
`sops identity/group.sops.yaml` from this directory. keep usernames encrypted.
kaniop creates the client credential secret at runtime, outside sops.
the app waits for the group and client to be ready before publishing its route.

the web proxy in [`app/resources`](app/resources) forwards to albedo's loopback
listener, keeping its browser key inside the pod. it checks the public origin
before forwarding api requests and leaves artifact sandbox headers intact.
only the edge gateway can reach its service. members share one workspace.

the signed-in page fetches preview files through the api and passes them to
a sandboxed iframe. [the init script](app/resources/previews.py) selects this
renderer from the bundled web client. all paths stay behind oidc.

if previews stop working after an image update, check the `previews` init
container logs. an unrecognized bundle falls back to the upstream renderer.
check the mode import in `ArtifactView-*.js` and the sandbox policy in the
web package's `_headers` against [nginx.conf](app/resources/nginx.conf).

after rotating albedo's browser link, restart the deployment so the proxy loads
the new key. keep the home volume private and preserve it during recovery.
