# cloudflare access

[tofu-controller](app/terraform.yaml) applies the [access policies](terraform/access.tf)
and writes the `amp-stacks` service token to `network/cloudflare-amp-stacks`.
follow the [orb setup](../../../../../.agents/readme.md#connect-to-bastille)
to copy the token to amp.

external-dns owns records that it creates from cluster resources.
do not manage those records in opentofu.

## bootstrap

create [the sops secret](app/secrets.sops.yaml) once.
after a cluster rebuild, reuse the same [b2 backend](terraform/providers.tf)
and passphrase. opentofu stores encrypted state at
`s3://<bucket>/bastille/apps/network/cloudflare/terraform.tfstate`.

| key | value |
| --- | --- |
| `cloudflare_api_token` | api token scoped to the cloudflare account |
| `cloudflare_account_id` | account id from the cloudflare dashboard url |
| `bucket` | b2 state bucket in `us-east-005` |
| `access_key`, `secret_key` | b2 application key restricted to that bucket |
| `state_passphrase` | random passphrase of at least 16 characters for state and plans |

## run a plan by hand

suspend the `Terraform` resource first to prevent concurrent applies.
`flux suspend` does not cover this resource.

```sh
kubectl -n network patch terraform cloudflare --type merge -p '{"spec":{"suspend":true}}'
```

from [terraform/](terraform), use the same credentials as the controller.
export `BUCKET`, `ACCESS_KEY` and `SECRET_KEY` for the backend.

```sh
export TF_VAR_cloudflare_api_token=... TF_VAR_cloudflare_account_id=... TF_VAR_state_passphrase=...
tofu init -backend-config="bucket=$BUCKET" -backend-config="access_key=$ACCESS_KEY" -backend-config="secret_key=$SECRET_KEY"
tofu plan
```

when you finish, set `spec.suspend` back to `false`.
