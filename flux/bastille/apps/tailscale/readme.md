# private gateway access

the [subnet routers](connector/connector.yaml) advertise two private gateway
addresses. the https grant covers every hostname on each gateway, including
new ones. [tailscale also permits ping](https://github.com/tailscale/tailscale/blob/v1.106.6/wgengine/filter/filter.go#L519-L521).
keep both routes private to the owner. share individual apps through separate proxies.

## enroll the operator

1. review the [tailnet policy](https://tailscale.com/docs/reference/syntax/grants).
   grants and acls add together. remove or narrow any rule that lets
   non-owners reach either gateway, including the default allow-all rule.
   check wildcards, aliases and broader subnets before merging these entries.

   ```json
   {
     "tagOwners": {
       "tag:k8s-operator": [],
       "tag:k8s": ["tag:k8s-operator"],
       "tag:bastille-router": ["tag:k8s-operator"],
       "tag:heaps": ["tag:k8s-operator"]
     },
     "grants": [
       {
         "src": ["autogroup:owner"],
         "dst": ["10.12.0.10/32", "10.12.0.11/32"],
         "ip": ["tcp:443"]
       },
       {
         "src": ["tag:heaps"],
         "dst": ["100.77.183.77/32"],
         "ip": ["tcp:1969"]
       }
     ]
   }
   ```

   `tag:heaps` belongs to the [rendezvous egress proxy](../flux-system/heaps/app/rendezvous.yaml).

2. create an [oauth client](https://tailscale.com/docs/kubernetes-operator/install-operator)
   with write access to `General/Services`, `Devices/Core` and `Keys/Auth Keys`.
   scope each permission to `tag:k8s-operator`.
3. on an existing [openbao store](../openbao/readme.md), apply
   `tailscale-eso-policy` and `tailscale-eso-role` from
   [server.hcl](../openbao/server/app/server.hcl). bootstrap runs only on
   an empty store. changing the server configuration restarts openbao.
4. write `client_id` and `client_secret` together to `kv/tailscale/operator`.
   use a create-only write for first enrollment. keep plaintext out of git,
   shell history and command arguments.

## enable the routes

keep an independent recovery connection until you have tested both routers.
[flux](ks.yaml) waits for the credential sync before installing the operator,
then checks that both routers have tailnet addresses.

```sh
kubectl -n tailscale get externalsecret,helmrelease
kubectl get connector bastille -o yaml
kubectl -n tailscale get pods -l tailscale.com/parent-resource=bastille -o wide
```

1. check that both pods run on different nodes. match the devices in
   `status.devices` to the [machines page](https://login.tailscale.com/admin/machines).
2. before approving either route, run [policy tests](https://tailscale.com/docs/reference/syntax/policy-file#tests)
   for tcp port 443 on both addresses. require `accept` for the owner and
   `deny` for representative non-owners, including tagged devices and
   members of any groups with subnet access.
3. approve only the two gateway routes on **both** devices. route approval
   and the access grant are separate. leave exit nodes off.
4. outside the lan, verify that both test clients accept routes. on linux,
   run `tailscale set --accept-routes`. test a sign-in through each gateway
   as the owner and confirm an ungranted identity cannot connect.
   test each router alone before relying on [failover](https://tailscale.com/docs/features/route-selection).

## rotate or disconnect

to rotate, write the replacement pair in one kv version. wait for a fresh
sync to `operator-oauth`, then restart the operator and verify it can manage
devices before revoking the old client.

to stop routing, disable the routes on both machines and remove the grant.
for permanent removal, delete the connector through git first. let the
operator remove its devices before uninstalling it and revoking its client.
