variable "cloudflare_account_id" {
  type = string
}

variable "state_passphrase" {
  type      = string
  sensitive = true
}

variable "access_api_token" {
  type      = string
  sensitive = true
  nullable  = false
  validation {
    condition     = length(trimspace(var.access_api_token)) > 0
    error_message = "set the cloudflare access api token."
  }
}

variable "kanidm_token" {
  type      = string
  sensitive = true
  nullable  = false
  validation {
    condition     = length(trimspace(var.kanidm_token)) > 0
    error_message = "set the read-only kanidm token."
  }
}
