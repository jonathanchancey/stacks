data "cloudflare_zero_trust_organization" "team" {
  account_id = var.cloudflare_account_id
}

data "cloudflare_zero_trust_access_identity_providers" "login" {
  account_id = var.cloudflare_account_id

  lifecycle {
    postcondition {
      condition = try(length(trimspace(one([
        for idp in self.result : idp.id if idp.type == "google"
      ]))) > 0, false)
      error_message = "configure exactly one google identity provider in cloudflare access."
    }
  }
}

locals {
  google = one([
    for idp in data.cloudflare_zero_trust_access_identity_providers.login.result : idp.id if idp.type == "google"
  ])
}

resource "cloudflare_zero_trust_access_policy" "users" {
  account_id = var.cloudflare_account_id
  name       = "users-google"
  decision   = "allow"
  include    = [{ group = { id = cloudflare_zero_trust_access_group.users.id } }]
  require    = [{ login_method = { id = local.google } }]
}

resource "cloudflare_zero_trust_access_application" "copyparty" {
  account_id                 = var.cloudflare_account_id
  name                       = "copyparty"
  type                       = "self_hosted"
  domain                     = "share.chancey.dev"
  app_launcher_visible       = false
  session_duration           = "1h"
  http_only_cookie_attribute = true
  allowed_idps               = [local.google]
  auto_redirect_to_identity  = true
  policies                   = [{ id = cloudflare_zero_trust_access_policy.users.id, precedence = 1 }]
}

output "access_domain" {
  value = data.cloudflare_zero_trust_organization.team.auth_domain
  precondition {
    condition     = can(regex("^[a-z0-9-]+[.]cloudflareaccess[.]com$", data.cloudflare_zero_trust_organization.team.auth_domain))
    error_message = "expected a cloudflare access team domain."
  }
}

output "copyparty_aud" {
  value = cloudflare_zero_trust_access_application.copyparty.aud
  precondition {
    condition     = can(regex("^[a-f0-9]{64}$", cloudflare_zero_trust_access_application.copyparty.aud))
    error_message = "expected a copyparty application audience tag."
  }
}
