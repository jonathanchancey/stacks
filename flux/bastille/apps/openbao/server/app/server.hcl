ui = true
api_addr = "https://openbao.openbao.svc:8200"
cluster_addr = "https://127.0.0.1:8201"

listener "tcp" {
  address = "0.0.0.0:8200"
  tls_cert_file = "/tls/tls.crt"
  tls_key_file = "/tls/tls.key"
}

storage "raft" {
  path = "/data"
  node_id = "openbao-0"
}

seal "static" {
  current_key_id = "bastille-1"
  current_key = "file:///seal/key"
}

audit "file" "stdout" {
  options {
    file_path = "stdout"
  }
}

initialize "bootstrap" {
  request "kv" {
    operation = "update"
    path = "sys/mounts/kv"
    data = { type = "kv", options = { version = "2" } }
  }
  request "auth" {
    operation = "update"
    path = "sys/auth/kubernetes"
    data = { type = "kubernetes" }
  }
  request "reviewer" {
    operation = "update"
    path = "auth/kubernetes/config"
    data = { kubernetes_host = "https://kubernetes.default.svc" }
  }
  request "operator-policy" {
    operation = "update"
    path = "sys/policies/acl/operator"
    data = { policy = "path \"*\" { capabilities = [\"create\", \"read\", \"update\", \"delete\", \"list\", \"sudo\", \"patch\"] }" }
  }
  request "operator-role" {
    operation = "update"
    path = "auth/kubernetes/role/operator"
    data = {
      bound_service_account_names = ["openbao-operator"]
      bound_service_account_namespaces = ["openbao"]
      audience = "openbao"
      token_policies = ["operator"]
      token_explicit_max_ttl = "10m"
    }
  }
  request "snapshot-policy" {
    operation = "update"
    path = "sys/policies/acl/snapshot"
    data = { policy = "path \"sys/storage/raft/snapshot\" { capabilities = [\"read\"] }" }
  }
  request "snapshot-role" {
    operation = "update"
    path = "auth/kubernetes/role/snapshot"
    data = {
      bound_service_account_names = ["openbao-snapshot"]
      bound_service_account_namespaces = ["openbao"]
      audience = "openbao"
      token_policies = ["snapshot"]
      token_explicit_max_ttl = "10m"
    }
  }
  request "wunbot-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/wunbot-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/media/wunbot" { capabilities = ["read"] }
EOF
    }
  }
  request "wunbot-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/wunbot-eso"
    data = {
      bound_service_account_names = ["wunbot-eso"]
      bound_service_account_namespaces = ["media"]
      audience = "openbao"
      token_policies = ["wunbot-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "miniflux-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/miniflux-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/media/miniflux" { capabilities = ["read"] }
EOF
    }
  }
  request "miniflux-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/miniflux-eso"
    data = {
      bound_service_account_names = ["miniflux-eso"]
      bound_service_account_namespaces = ["media"]
      audience = "openbao"
      token_policies = ["miniflux-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "albedo-ivy-policy" {
    operation = "update"
    path = "sys/policies/acl/albedo-ivy"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/automation/albedo/ivy" { capabilities = ["read"] }
EOF
    }
  }
  request "albedo-ivy-role" {
    operation = "update"
    path = "auth/kubernetes/role/albedo-ivy"
    data = {
      bound_service_account_names = ["albedo-ivy"]
      bound_service_account_namespaces = ["automation"]
      audience = "openbao"
      token_policies = ["albedo-ivy"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "albedo-sedge-policy" {
    operation = "update"
    path = "sys/policies/acl/albedo-sedge"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/automation/albedo/sedge" { capabilities = ["read"] }
EOF
    }
  }
  request "albedo-sedge-role" {
    operation = "update"
    path = "auth/kubernetes/role/albedo-sedge"
    data = {
      bound_service_account_names = ["albedo-sedge"]
      bound_service_account_namespaces = ["automation"]
      audience = "openbao"
      token_policies = ["albedo-sedge"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "tailscale-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/tailscale-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/tailscale/operator" { capabilities = ["read"] }
EOF
    }
  }
  request "tailscale-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/tailscale-eso"
    data = {
      bound_service_account_names = ["tailscale-eso"]
      bound_service_account_namespaces = ["tailscale"]
      audience = "openbao"
      token_policies = ["tailscale-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "escalation-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/escalation-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/auth-system/escalation" { capabilities = ["read"] }
EOF
    }
  }
  request "escalation-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/escalation-eso"
    data = {
      bound_service_account_names = ["escalation-eso"]
      bound_service_account_namespaces = ["auth-system"]
      audience = "openbao"
      token_policies = ["escalation-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "zitadel-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/zitadel-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/auth-system/zitadel" { capabilities = ["read"] }
EOF
    }
  }
  request "zitadel-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/zitadel-eso"
    data = {
      bound_service_account_names = ["zitadel-eso"]
      bound_service_account_namespaces = ["auth-system"]
      audience = "openbao"
      token_policies = ["zitadel-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "albedo-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/albedo-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/automation/albedo" { capabilities = ["read"] }
EOF
    }
  }
  request "albedo-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/albedo-eso"
    data = {
      bound_service_account_names = ["albedo-eso"]
      bound_service_account_namespaces = ["automation"]
      audience = "openbao"
      token_policies = ["albedo-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "backlog-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/backlog-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/automation/backlog" { capabilities = ["read"] }
EOF
    }
  }
  request "backlog-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/backlog-eso"
    data = {
      bound_service_account_names = ["backlog-eso"]
      bound_service_account_namespaces = ["automation"]
      audience = "openbao"
      token_policies = ["backlog-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "cert-manager-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/cert-manager-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/cert-manager/cert-manager" { capabilities = ["read"] }
EOF
    }
  }
  request "cert-manager-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/cert-manager-eso"
    data = {
      bound_service_account_names = ["cert-manager-eso"]
      bound_service_account_namespaces = ["cert-manager"]
      audience = "openbao"
      token_policies = ["cert-manager-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "kritika-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/kritika-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/kritika-system/kritika" { capabilities = ["read"] }
path "kv/data/kritika-system/kritika/postgres-owner" { capabilities = ["read"] }
path "kv/data/kritika-system/kritika/postgres-app" { capabilities = ["read"] }
path "kv/data/kritika-system/kritika/postgres-runner" { capabilities = ["read"] }
EOF
    }
  }
  request "kritika-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/kritika-eso"
    data = {
      bound_service_account_names = ["kritika-eso"]
      bound_service_account_namespaces = ["kritika-system"]
      audience = "openbao"
      token_policies = ["kritika-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "immich-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/immich-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/media/immich" { capabilities = ["read"] }
EOF
    }
  }
  request "immich-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/immich-eso"
    data = {
      bound_service_account_names = ["immich-eso"]
      bound_service_account_namespaces = ["media"]
      audience = "openbao"
      token_policies = ["immich-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "cloudflare-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/cloudflare-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/network/cloudflare" { capabilities = ["read"] }
EOF
    }
  }
  request "cloudflare-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/cloudflare-eso"
    data = {
      bound_service_account_names = ["cloudflare-eso"]
      bound_service_account_namespaces = ["network"]
      audience = "openbao"
      token_policies = ["cloudflare-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "cloudflared-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/cloudflared-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/network/cloudflared" { capabilities = ["read"] }
EOF
    }
  }
  request "cloudflared-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/cloudflared-eso"
    data = {
      bound_service_account_names = ["cloudflared-eso"]
      bound_service_account_namespaces = ["network"]
      audience = "openbao"
      token_policies = ["cloudflared-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "external-dns-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/external-dns-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/network/external-dns" { capabilities = ["read"] }
EOF
    }
  }
  request "external-dns-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/external-dns-eso"
    data = {
      bound_service_account_names = ["external-dns-eso"]
      bound_service_account_namespaces = ["network"]
      audience = "openbao"
      token_policies = ["external-dns-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "grafana-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/grafana-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/observability/grafana" { capabilities = ["read"] }
EOF
    }
  }
  request "grafana-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/grafana-eso"
    data = {
      bound_service_account_names = ["grafana-eso"]
      bound_service_account_namespaces = ["observability"]
      audience = "openbao"
      token_policies = ["grafana-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "grafana-mcp-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/grafana-mcp-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/observability/grafana-mcp" { capabilities = ["read"] }
EOF
    }
  }
  request "grafana-mcp-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/grafana-mcp-eso"
    data = {
      bound_service_account_names = ["grafana-mcp-eso"]
      bound_service_account_namespaces = ["observability"]
      audience = "openbao"
      token_policies = ["grafana-mcp-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "kube-prometheus-stack-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/kube-prometheus-stack-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/observability/kube-prometheus-stack" { capabilities = ["read"] }
EOF
    }
  }
  request "kube-prometheus-stack-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/kube-prometheus-stack-eso"
    data = {
      bound_service_account_names = ["kube-prometheus-stack-eso"]
      bound_service_account_namespaces = ["observability"]
      audience = "openbao"
      token_policies = ["kube-prometheus-stack-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
  request "kopia-eso-policy" {
    operation = "update"
    path = "sys/policies/acl/kopia-eso"
    data = {
      policy = <<EOF
path "sys/mounts/kv" { capabilities = ["read"] }
path "kv/data/storage/kopia" { capabilities = ["read"] }
EOF
    }
  }
  request "kopia-eso-role" {
    operation = "update"
    path = "auth/kubernetes/role/kopia-eso"
    data = {
      bound_service_account_names = ["kopia-eso"]
      bound_service_account_namespaces = ["storage"]
      audience = "openbao"
      token_policies = ["kopia-eso"]
      token_no_default_policy = true
      token_explicit_max_ttl = "2m"
    }
  }
}
