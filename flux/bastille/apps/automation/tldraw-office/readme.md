# tldraw office

join `https://tldraw.chancey.dev` from the desktop app or open it in a browser on
the internal network. by default anyone who can reach the server can use
the workspace without signing in.

request a [server license](https://office.tldraw.com/license) and add it under
`License key…` in the workspace menu. the workspace is read-only until a valid
key is installed.

the `tldraw-office` pvc holds the workspace, settings, and license. volsync
backs up the pvc. see the [upstream operations guide](https://office.tldraw.com/docs/operations)
for file-level backups and recovery.

## sharing with friends

cloudflare access admits friends to the **whole workspace**, even when you
send a link to one file. share browser links. the desktop client may not
handle the access login.

### prepare access

1. enable [google](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/google/)
   or [email pin](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/one-time-pin/)
   in zero trust. both work if configured. the [opentofu token](../../../../../docs/cloudflare.md)
   needs identity provider read and access application and policy edit permissions.
2. create a reusable access group for friends with an include rule for exact
   email addresses. start with your own. make sure the approver can sign in
   to the access app launcher.
3. add a sops-encrypted secret named `tldraw-access` to the
   [cloudflare kustomization](../../network/cloudflare/app/kustomization.yaml).
   set `tldraw_friends_group_id` to the group id and `tldraw_approver` to the
   approver's email. before publishing, check that `tldraw-office` lists
   [the friends policy before the request policy](../../network/cloudflare/terraform/tldraw.tf).

### publish after approval

on a separate branch, stage the routing change with the zero trust team
name (without `.cloudflareaccess.com`) and the tldraw application audience tag.

```sh
nix develop --command task bastille:stage-tldraw-sharing TEAM="$TEAM" AUD="$AUD"
```

review the diff. merging moves the hostname from the internal gateway to the
tunnel, including for lan users. [cloudflared](../../../../../tools/taskfiles/bastille/files/tldraw-ingress.tmpl.yaml)
checks the token against the tldraw audience. test a new request and an
approved edit in separate browser sessions. to roll back, revert the routing
change before removing the access secret.

### admit or remove a friend

send a browser link. new visitors sign in and request access.
[emailed approvals](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/temporary-auth/)
last up to 24 hours. for ongoing access, verify the requester's address with
them and add it to the group in cloudflare. have them reopen the link.
to remove access, remove the address and [revoke the user's sessions](https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/session-management/).
