variables {
  access_api_token      = "test"
  cloudflare_account_id = "11111111111111111111111111111111"
  kanidm_token          = "test"
  state_passphrase      = "test-only-passphrase"
}

mock_provider "cloudflare" {
  mock_data "cloudflare_zero_trust_organization" {
    defaults = { auth_domain = "test.cloudflareaccess.com" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        {
          id                      = "pin"
          type                    = "onetimepin"
          config                  = null
          name                    = "pin"
          read_only               = false
          saml_certificate_set    = null
          saml_certificate_set_id = null
          scim_config             = null
        },
        {
          id                      = "google-id"
          type                    = "google"
          config                  = null
          name                    = "google"
          read_only               = false
          saml_certificate_set    = null
          saml_certificate_set_id = null
          scim_config             = null
        },
      ]
    }
  }
  mock_resource "cloudflare_zero_trust_access_application" {
    defaults = { aud = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" }
  }
}

mock_provider "http" {
  mock_data "http" {
    defaults = {
      status_code   = 200
      response_body = <<-JSON
      {
        "totalResults": 5,
        "resources": [
          { "mail": [{ "primary": false, "value": "alias@example.invalid" }, { "primary": true, "value": "User@example.invalid" }] },
          { "mail": [{ "primary": true, "value": "operator@example.invalid" }] },
          { "mail": [{ "primary": true, "value": "past@example.invalid" }], "account_expire": "2001-01-01T00:00:00Z" },
          { "mail": [{ "primary": true, "value": "future@example.invalid" }], "account_valid_from": "9999-01-01T00:00:00Z" },
          {}
        ]
      }
      JSON
    }
  }
}

run "active_primary_addresses_and_google_only" {
  command = plan

  assert {
    condition = [for rule in cloudflare_zero_trust_access_group.users.include : rule.email.email] == [
      "operator@example.invalid", "user@example.invalid"
    ]
    error_message = "expected only distinct primary emails of active users and operators."
  }
  assert {
    condition = (
      one(cloudflare_zero_trust_access_application.copyparty.allowed_idps) == "google-id" &&
      one(cloudflare_zero_trust_access_policy.users.require).login_method.id == "google-id"
    )
    error_message = "both the application and the policy must require google."
  }
}

run "lost_read_grant" {
  command = plan
  override_data {
    target = data.http.members
    values = {
      status_code   = 200
      response_body = "{\"totalResults\":0,\"resources\":[]}"
    }
  }
  expect_failures = [cloudflare_zero_trust_access_group.users]
}

run "partial_result" {
  command = plan
  override_data {
    target = data.http.members
    values = {
      status_code   = 200
      response_body = "{\"totalResults\":1,\"resources\":[]}"
    }
  }
  expect_failures = [data.http.members]
}

run "no_google" {
  command = plan
  override_data {
    target = data.cloudflare_zero_trust_access_identity_providers.login
    values = { result = [] }
  }
  expect_failures = [data.cloudflare_zero_trust_access_identity_providers.login]
}

run "empty_reader_token" {
  command = plan
  variables {
    kanidm_token = " "
  }
  expect_failures = [var.kanidm_token]
}
