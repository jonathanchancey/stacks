# wunbot

store `DISCORD_BOT_TOKEN` at `kv/media/wunbot` in openbao. on an initialized
store, [sign in as an operator](../../openbao/readme.md) and apply the
`wunbot-eso-policy` and `wunbot-eso-role` requests from
[server.hcl](../../openbao/server/app/server.hcl).

flux waits for the [external secret](credentials/discord.yaml) to sync before
updating wunbot. reloader restarts the bot when the token changes. if sync
fails, the last successful value stays available. check
`kubectl -n media describe externalsecret wunbot-eso` for errors.

once the deployment uses `wunbot-eso` and is ready, retire the old
`auth/kubernetes/role/wunbot` and `sys/policies/acl/wunbot` in openbao.
