# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# Consumer root: provider requirements and configuration for the
# xd-ventures single-node Talos cluster. The cluster itself is the
# talos-cluster module (see main.tf); providers are configured here and
# inherited by the module (default, unaliased).

terraform {
  # The one OpenTofu release that every CI job and local run uses (#547).
  # dflook's plan, apply and drift actions read this value, and the other
  # workflows install it through .github/actions/setup-pinned-opentofu.
  # Keep it an exact version: with a range, dflook takes the newest
  # matching release without a pull request. Renovate proposes upgrades, and
  # the upgrade PR's Tofu Plan runs with the new release before merge.
  # Must stay >= 1.10 for native S3 state locking (use_lockfile in backend.tf).
  required_version = "1.13.14"

  required_providers {
    ovh = {
      source  = "ovh/ovh"
      version = "~> 2.10"
    }
    talos = {
      source  = "siderolabs/talos"
      version = "~> 0.12.0"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "~> 0.30.0"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 3.0"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 3.0"
    }
    shodan = {
      # Explicit registry hostname: this provider is not on the OpenTofu
      # registry mirror. Pinned to the patch series — pre-1.0 minors can break.
      source  = "registry.terraform.io/AdconnectDevOps/shodan"
      version = "~> 0.1.20"
    }
  }
}

provider "ovh" {
  # Configuration via environment variables:
  # - OVH_ENDPOINT
  # - OVH_APPLICATION_KEY
  # - OVH_APPLICATION_SECRET
  # - OVH_CONSUMER_KEY
  endpoint = var.ovh_endpoint
}

provider "talos" {
  # No authentication required for basic usage
}

# Tailscale provider (OAuth client via TAILSCALE_OAUTH_CLIENT_ID/SECRET env
# vars). Configured here and inherited by the talos-cluster module. See
# ADR-0008 for the authentication decision.
provider "tailscale" {
  # Auth configured via environment variables
}

# Shodan provider configuration
# Set api_key via TF_VAR_shodan_api_key in .env or -var flag
provider "shodan" {
  api_key = var.shodan_api_key
}

# Kubernetes provider configuration
# Uses kubeconfig from the Talos cluster (module output) after bootstrap
provider "kubernetes" {
  host                   = local.argocd_enabled ? local.k8s_host : null
  cluster_ca_certificate = local.argocd_enabled ? local.k8s_cluster_ca_certificate : null
  client_certificate     = local.argocd_enabled ? local.k8s_client_certificate : null
  client_key             = local.argocd_enabled ? local.k8s_client_key : null
}

# Helm provider configuration
# Uses same authentication as kubernetes provider
provider "helm" {
  kubernetes = {
    host                   = local.argocd_enabled ? local.k8s_host : null
    cluster_ca_certificate = local.argocd_enabled ? local.k8s_cluster_ca_certificate : null
    client_certificate     = local.argocd_enabled ? local.k8s_client_certificate : null
    client_key             = local.argocd_enabled ? local.k8s_client_key : null
  }
}
