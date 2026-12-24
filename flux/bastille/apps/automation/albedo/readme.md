# albedo

the browser route uses envoy oidc with the kaniop-managed client in
[`identity/oauth.yaml`](identity/oauth.yaml). only members of `albedo-users` receive the
required scopes. edit the membership with
`sops identity/group.sops.yaml` from this directory; keep usernames encrypted.
kaniop creates the client credential secret at runtime, outside sops.
the app waits for the group and client to be ready before publishing its route.

the web proxy in [`app/resources`](app/resources) forwards to albedo's loopback
listener, keeping its browser key inside the pod. it checks the public origin
before forwarding api requests. only the edge gateway can reach its service.
this grants access to the shared albedo instance, not separate user workspaces.

[keyed artifact links](app/artifact-route.yaml) use a separate listener that
leaves the sandbox intact and never forwards the browser key. anyone who can
reach the gateway and has the full link can open the artifact and submit its
state or error reports. treat the link as a secret; edge access logs redact
frame paths. the app and chat submission stay on the oidc route.

after rotating albedo's browser link, restart the deployment so the proxy loads
the new key. keep the home volume private and preserve it during recovery.

the `alert-watch` container waits for `~/alert-watch/watcher.py` on the home
volume. restore the whole directory to preserve delivery state. check the
container logs for errors and `~/alert-watch/readme.md` in the app container
for polling and retry behavior.

## github apps

for each resident, store `github_app_id`, `github_client_id`, and
`github_private_key` (multiline pem) together in openbao at
`kv/automation/albedo/ivy` or `kv/automation/albedo/sedge`.
use non-empty strings for all three fields. in json, quote the numeric
`github_app_id` so sedge’s template can read it as a string.

on an initialized store, [sign in as an operator](../../openbao/readme.md) and
apply the matching `albedo-ivy-policy` and `albedo-ivy-role` or
`albedo-sedge-policy` and `albedo-sedge-role` requests in
[server.hcl](../../openbao/server/app/server.hcl). each secret store reads mount
metadata to verify the kv version.

flux waits for the [ivy](ivy/github-app.yaml) and [sedge](sedge/github-app.yaml)
external secrets to sync before updating albedo. if one stalls, run
`kubectl -n automation describe externalsecret` with its name, `albedo-ivy` or
`albedo-sedge`.

the `app` container mounts the files at `/var/run/secrets/albedo-ivy` and
`/var/run/secrets/albedo-sedge`. all residents sharing that container can read
both sets of files.
