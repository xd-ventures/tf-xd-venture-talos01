# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# Temporary state recovery for #449. Remove after the first clean drift plan,
# before bootstrapping a new cluster. The live release survived the failed apply.
import {
  for_each = var.argocd_enabled ? toset(["argocd"]) : toset([])
  to       = helm_release.argocd[0]
  id       = "argocd/argocd"
}
