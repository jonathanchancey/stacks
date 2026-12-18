# albedo

the browser route uses envoy oidc with the kaniop-managed client in
[`identity/oauth.yaml`](identity/oauth.yaml). only members of `albedo-users` receive the
required scopes. edit the membership with
`sops identity/group.sops.yaml` from this directory; keep usernames encrypted.
kaniop creates the client credential secret at runtime, outside sops.
the app waits for the group and client to be ready before publishing its route.

the web proxy in [`app/resources`](app/resources) forwards to albedo's loopback
listener, keeping its browser key inside the pod. it checks the public origin
before forwarding api requests and preserves the artifact sandbox.
only the edge gateway can reach its service. members share one workspace.

previews use the same [oidc policy](identity/securitypolicy.yaml) as the app.
the policy sets `SameSite=None` for all albedo login cookies so sandboxed
media requests can include them. envoy checks the origin of writes and
nginx blocks cross-site api requests.

sign in again after changing the cookie policy. browsers that block
third-party cookies can still block playback. albedo omits credentials
when saving preview state or reporting errors, so those requests fail.

after rotating albedo's browser link, restart the deployment so the proxy loads
the new key. keep the home volume private and preserve it during recovery.
