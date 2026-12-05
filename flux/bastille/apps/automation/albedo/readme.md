# albedo

the browser route uses envoy oidc with the kaniop-managed client in
[`identity/oauth.yaml`](identity/oauth.yaml). only members of `albedo-users` receive the
required scopes. edit the membership with
`sops identity/group.sops.yaml` from this directory; keep usernames encrypted.
kaniop creates the client credential secret at runtime, outside sops.
the app waits for the group and client to be ready before publishing its route.

the web proxy in [`app/resources`](app/resources) forwards to albedo's loopback
listener, keeping its browser key inside the pod. it checks the public origin
before forwarding api requests and leaves artifact sandbox headers intact.
only the edge gateway can reach its service. this grants access to the shared
albedo instance; it does not create separate user workspaces.

after rotating albedo's browser link, restart the deployment so the proxy loads
the new key. keep the home volume private and preserve it during recovery.

## moth

[moth’s charter](residents/moth/AGENTS.md) and [thermal reader](residents/moth/thermals.py)
live in git. from this directory, run `sh residents/moth/sync.sh` to install or
refresh them on the home volume. the session and its `notebook.md` live on that
volume. after a charter edit, run `/reload session` in moth.

on first setup, open a fresh session named `moth` with
`/home/albedo/residents/moth` as its workspace and select the configured model
profile. check the charter in `/instructions`. in moth’s `/extensions`, choose
`persistent-agent` under `this session` so long conversations compact into dated
first-person memories.

to connect discord, enable `discord` under `all sessions` and reload moth.
open `/discord` and bind the bot to the existing moth session. enable the
message content intent in the discord developer portal. once the bot is online,
choose a private channel, `after the turn`, and `mentions only`. mention the
bot in that channel and ask what question it left in its notebook.
