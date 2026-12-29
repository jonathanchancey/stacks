# memberof includes nested groups. request only the attributes used for access.
data "http" "members" {
  for_each = toset(["operators", "users"])

  url = join("", [
    "https://idm.chancey.dev/scim/v1/Entry?attributes=mail,account_valid_from,account_expire&filter=",
    urlencode("class eq \"person\" and memberof eq \"${each.key}@idm.chancey.dev\""),
  ])
  request_headers    = { Authorization = "Bearer ${var.kanidm_token}" }
  request_timeout_ms = 10000

  lifecycle {
    postcondition {
      condition = self.status_code == 200 && try(
        length(jsondecode(self.response_body).resources) == jsondecode(self.response_body).totalResults,
        false
      )
      error_message = "kanidm did not return a complete membership list."
    }
  }
}

locals {
  active_members = {
    for group, response in data.http.members : group => [
      for person in sensitive(jsondecode(response.response_body).resources) : person
      if(
        timecmp(try(person.account_valid_from, "1970-01-01T00:00:00Z"), plantimestamp()) <= 0 &&
        timecmp(try(person.account_expire, "9999-12-31T23:59:59Z"), plantimestamp()) > 0
      )
    ]
  }
  emails = {
    for group, people in local.active_members : group => flatten([
      for person in people : [for address in try(person.mail, []) : lower(address.value) if address.primary]
    ])
  }
}

resource "cloudflare_zero_trust_access_group" "users" {
  account_id = var.cloudflare_account_id
  name       = "users"
  include = [
    for email in sort(distinct(concat(local.emails.users, local.emails.operators))) :
    { email = { email = email } }
  ]

  lifecycle {
    # kanidm also returns 200 with no results when the reader loses its grant.
    precondition {
      condition     = length(local.emails.operators) > 0
      error_message = "no active operators with email. check kanidm membership and the reader grant."
    }
  }
}
