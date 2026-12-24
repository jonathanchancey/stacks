# albedo

the ui and api use envoy oidc with the kaniop-managed client in
[`identity/oauth.yaml`](identity/oauth.yaml). only members of `albedo-users` receive the
required scopes. edit the membership with
`sops identity/group.sops.yaml` from this directory; keep usernames encrypted.
kaniop creates the client credential secret at runtime, outside sops.
the app waits for the group and client to be ready before publishing its route.

the web proxy in [`app/resources`](app/resources) forwards to albedo's loopback
listener, keeping its browser key inside the pod. it checks the public origin
before forwarding api requests and leaves artifact sandbox headers intact.
only the edge gateway can reach its service. members share one workspace.

keep preview urls private. anyone who can reach `/frame/` with the key in
the url can read that artifact, save its state and report errors without
signing in. the [frame listener](app/resources/nginx.conf) blocks chat posts
and forwards no cookies. if the route changes, update the
[edge access log filter](../../network/envoy-gateway/app/gateway.yaml)
to keep keys out of logs.

after rotating albedo's browser link, restart the deployment so the proxy loads
the new key. keep the home volume private and preserve it during recovery.

the `alert-watch` container waits for `~/alert-watch/watcher.py` on the home
volume. restore the whole directory to preserve delivery state. check the
container logs for errors and `~/alert-watch/readme.md` in the app container
for polling and retry behavior.

## ivy github app

store `github_app_id`, `github_client_id` and `github_private_key` (multiline pem)
at `kv/automation/albedo/ivy` in openbao. on an initialized store, [sign in as
an operator](../../openbao/readme.md) and apply the `albedo-ivy-policy` and
`albedo-ivy-role` requests from [server.hcl](../../openbao/server/app/server.hcl).
the [store](ivy/secretstore.yaml) needs mount metadata to verify the kv version.

flux waits for the [external secret](ivy/github-app.yaml) to sync before
updating albedo. check `kubectl -n automation describe externalsecret albedo-ivy`
if it stalls. only the `app` container mounts the files at
`/var/run/secrets/albedo-ivy`. all residents sharing that container can read them.
