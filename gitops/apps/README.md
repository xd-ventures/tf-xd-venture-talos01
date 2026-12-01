# apps/

One ArgoCD `Application` manifest per cluster add-on. The app-of-apps root
(`../bootstrap/root-app.yaml`) syncs this directory recursively, so any
`Application` here is managed by ArgoCD automatically.

Current apps:
- `guestbook.yaml` — upstream example proving the GitOps loop (#319); retire
  once real add-ons are established.
- `zfs-localpv.yaml` — OpenEBS ZFS-LocalPV CSI over the existing pool (#320).
- `storage-classes.yaml` — StorageClass + VolumeSnapshotClass from
  `../manifests/storage/` (#320).

Conventions:
- One file per app, named after the app (e.g. `zfs-localpv.yaml`).
- Pin chart/image versions (Renovate-managed) — no floating tags.
- Scope each app to its own namespace with `CreateNamespace=true`.

## Application ownership

OpenTofu installs the Argo CD Helm release. The root Application reconciles
child Applications, including the guestbook, from Git. Read sync and health
directly with `kubectl -n argocd get application guestbook`.

When upgrading a legacy checkout, remove `argocd_deploy_guestbook` from its
tfvars. If `tofu state list` shows `argocd_application.guestbook[0]`, forget
that address with `tofu state rm 'argocd_application.guestbook[0]'` before
applying the provider removal. This preserves the Application for GitOps.
