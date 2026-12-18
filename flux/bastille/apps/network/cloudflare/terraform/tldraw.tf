variable "tldraw_approver" {
  type      = string
  sensitive = true
  default   = null
}

variable "tldraw_friends_group_id" {
  type    = string
  default = null
}

locals {
  tldraw_enabled = var.tldraw_friends_group_id != null
  tldraw_idps = [
    for idp in flatten(data.cloudflare_zero_trust_access_identity_providers.tldraw[*].result) :
    idp.id if contains(["google", "onetimepin"], idp.type)
  ]
}

data "cloudflare_zero_trust_access_identity_providers" "tldraw" {
  count      = local.tldraw_enabled ? 1 : 0
  account_id = var.cloudflare_account_id
}

resource "cloudflare_zero_trust_access_policy" "tldraw_friends" {
  count      = local.tldraw_enabled ? 1 : 0
  account_id = var.cloudflare_account_id
  name       = "tldraw-friends"
  decision   = "allow"
  include    = [{ group = { id = var.tldraw_friends_group_id } }]
}

resource "cloudflare_zero_trust_access_policy" "tldraw_request" {
  count      = local.tldraw_enabled ? 1 : 0
  account_id = var.cloudflare_account_id
  name       = "tldraw-request"
  decision   = "allow"
  include    = [for id in local.tldraw_idps : { login_method = { id = id } }]

  purpose_justification_required = true
  purpose_justification_prompt   = "who are you joining on tldraw?"
  approval_required              = true
  approval_groups = [{
    approvals_needed = 1
    email_addresses  = [var.tldraw_approver]
  }]

  lifecycle {
    precondition {
      condition     = length(local.tldraw_idps) > 0 && can(regex("^[^@ ]+@[^@ ]+$", var.tldraw_approver))
      error_message = "configure google or email pin and a tldraw approver before enabling requests."
    }
  }
}

resource "cloudflare_zero_trust_access_application" "tldraw" {
  count                = local.tldraw_enabled ? 1 : 0
  account_id           = var.cloudflare_account_id
  name                 = "tldraw-office"
  type                 = "self_hosted"
  domain               = "tldraw.chancey.dev"
  app_launcher_visible = false
  session_duration     = "24h"
  allowed_idps         = local.tldraw_idps

  policies = [
    { id = cloudflare_zero_trust_access_policy.tldraw_friends[0].id, precedence = 1 },
    { id = cloudflare_zero_trust_access_policy.tldraw_request[0].id, precedence = 2 },
  ]
}
