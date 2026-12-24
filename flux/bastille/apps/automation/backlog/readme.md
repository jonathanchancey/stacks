# backlog

[the board](https://backlog.chancey.dev) uses [kanidm](identity/oauth.yaml) through
[envoy](identity/securitypolicy.yaml). edit `identity/group.sops.yaml` with sops
to change membership. members can edit the whole board.

## concurrent edits

the [gateway](app/resources/gateway.py) fetches main every 30 seconds. each tab
starts with a git revision. a save succeeds after a fast-forward push. if another
writer publishes first, even on a different task, copy the unsaved text, reload
and reapply only what is still needed. check the remote before retrying an
interrupted save. agents should use their own clones and follow the board's
`AGENTS.md`.

only [managed markdown records](app/resources/board_git.py) sync. keep the
[web config](app/resources/config.yml) aligned with the board's statuses, id
format and completion checklist. keep filesystem-only mode enabled. settings,
editor integration and plugin installation are unavailable through the gateway.

## maintenance

update the release url and linux amd64 checksum together in
[helmrelease.yaml](app/helmrelease.yaml). test sync from the stacks root with
`python3 -m unittest discover -s tools/tests/backlog`.

the gateway alone mounts the repository's write deploy key. to rotate it,
register a replacement on the board repository and update `data.identity` in
`app/git.sops.yaml` with sops. confirm a save before revoking the old key.

if the browser disconnects during a write, check main first. if the gateway
reports an uncertain upstream write and stays unready, restart the whole pod.
the new pod rebuilds its disposable copy from main.
