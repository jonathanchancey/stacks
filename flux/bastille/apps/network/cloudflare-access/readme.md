# google sign-in for copyparty

both stages are off until listed in [network](../kustomization.yaml).
`copyparty.chancey.dev` keeps its kanidm login.

## sync access

[opentofu](terraform/users.tf) reads the primary emails of active people in
kanidm's `users` and `operators`, including nested members. it updates the
cloudflare `users` group every ten minutes. [the policy](terraform/access.tf)
requires that group and google sign-in. reuse the policy only for apps with
per-person permissions.

1. [configure and test google](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/google/)
   in cloudflare zero trust. the sync expects exactly one google provider.
2. set each person's primary email in kanidm to their lowercase google login.
   verify ownership before granting membership. keep at least one active
   operator with an email. never reassign an address while it owns files.
3. create a [read-only service account token](https://kanidm.github.io/kanidm/stable/accounts/service_accounts.html)
   for a member of `idm_account_mail_read`. this grant can read mail across the
   directory. the sync queries only the two groups.
4. use `bao kv patch` on [`kv/network/cloudflare`](../../openbao/readme.md#app-credentials)
   to add `kanidm_token` and `access_api_token`. scope the cloudflare token to
   the account with write access to [apps and policies](https://developers.cloudflare.com/api/zero-trust/access/policies/methods/create/)
   and [organizations, identity providers and groups](https://developers.cloudflare.com/api/zero-trust/access/rule-groups/methods/create/).
   the [encrypted state and plans](terraform/providers.tf) contain the kanidm
   token and directory results. restrict access to the backend and passphrase.
5. add `./cloudflare-access/ks.yaml` to the network resources. check
   `kubectl -n network get externalsecret cloudflare-access-eso` and
   `kubectl -n network get terraform cloudflare-access` for readiness.
   verify group membership and the google-only policy in cloudflare.

run `tofu init -backend=false` and `tofu test` in [terraform](terraform)
to test the policy with [mock providers](terraform/access.tftest.hcl).

## publish the share

keep the private ingress policy. configure copyparty with `auth-ord: idp`
and `idp-h-usr: x-idp-email`. both gateways must supply the same verified
address. confirm anonymous requests fail and test folder permissions with
two accounts. only then add the [opt-in pod label](share/networkpolicy.yaml)
`chancey.dev/copyparty-identity: email` to copyparty in git.

after approval, add `./cloudflare-access/share/ks.yaml` to the network
resources. this publishes `share.chancey.dev` through the existing
[tunnel](../cloudflared/app/resources/config.yaml). [envoy](share/securitypolicy.yaml)
checks the access token against the team and application from opentofu.
check that the public link asks for google, an unlisted account is refused
and a member sees only their files and the shared folder.

## remove access

remove the person from every qualifying group. allow for the next sync and
an [application session](https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/session-management/)
of up to an hour. a failed sync leaves the old list in force, including
when kanidm returns no operators. for urgent removal, revoke the person's
sessions in cloudflare and take the share offline if the list is stale.

to take the share offline, remove `./cloudflare-access/share/ks.yaml` first.
confirm the route and dns record are gone before removing access controls.
removing the sync alone leaves cloudflare resources in place.
