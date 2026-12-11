# OpenSSF Best Practices evidence

The owner can use the tables below to complete the **passing** questionnaire
for `tf-xd-venture-talos01`. On December 1, 2026 the public form showed
**0%** with all **67** passing answers marked unknown. The README badge reads
that public status directly. The separate OpenSSF Scorecard and the module
repository each have their own results. [Project questionnaire](https://www.bestpractices.dev/en/projects/12196/passing) · [Passing criteria and their identifiers](https://www.bestpractices.dev/en/criteria/0)

Use `tf-xd-venture-talos01` for the project name, the repository URL for its
homepage and source, and `Apache-2.0` for the license. The project deploys
a Talos Kubernetes cluster on OVH bare metal with OpenTofu and Tailscale.
GitHub lists HCL, Python, Shell and Makefile in descending source-byte order.
[Repository](https://github.com/xd-ventures/tf-xd-venture-talos01) · [Language inventory](https://api.github.com/repos/xd-ventures/tf-xd-venture-talos01/languages)

## Evidence visible to reviewers

| Criterion identifiers | Evidence for the owner to cite |
|---|---|
| `description_good`, `interact`, `contribution`, `contribution_requirements` | The README describes the deployment and setup. The contribution guide covers issues, branch and PR conventions, automated tests and checks. [README](../../README.md) · [Contributing](../../CONTRIBUTING.md) |
| `floss_license`, `floss_license_osi`, `license_location` | Apache License 2.0 is in the root of the source tree. [Project license](../../LICENSE) · [OSI license entry](https://opensource.org/license/apache-2-0) |
| `documentation_basics`, `documentation_interface` | The setup and recovery guides cover operation. The consumer root documents its typed inputs, defaults and outputs, including sensitive outputs. [Documentation index](../README.md) · [Inputs](../../infra/variables.tf) · [Outputs](../../infra/outputs.tf) |
| `sites_https`, `discussion`, `english`, `maintained` | GitHub serves the source, releases and searchable English-language issues over HTTPS. Public PRs and commits document ongoing maintenance. [Issue tracker](https://github.com/xd-ventures/tf-xd-venture-talos01/issues) · [Pull requests](https://github.com/xd-ventures/tf-xd-venture-talos01/pulls?q=is%3Apr+is%3Amerged) |
| `repo_public`, `repo_track`, `repo_interim`, `repo_distributed` | The public Git repository records author, date and changes. Feature branches and PRs expose intermediate revisions for review. [Commit history](https://github.com/xd-ventures/tf-xd-venture-talos01/commits/main/) · [Reviewed change](https://github.com/xd-ventures/tf-xd-venture-talos01/pull/480) |
| `version_unique`, `version_semver`, `version_tags`, `release_notes` | The consumer's v0.1.0 release has a versioned Git tag and human-written deployment highlights and setup instructions. [Release and artifacts](https://github.com/xd-ventures/tf-xd-venture-talos01/releases/tag/v0.1.0) |
| `report_process`, `report_tracker`, `report_archive` | Contributors can submit reports with the issue templates and search previous reports and responses. [Issue templates](../../.github/ISSUE_TEMPLATE/) · [Public archive](https://github.com/xd-ventures/tf-xd-venture-talos01/issues?q=is%3Aissue) |
| `vulnerability_report_process`, `vulnerability_report_private` | SECURITY.md describes the scope, private submission route and acknowledgment target. GitHub private vulnerability reporting is enabled. [Security policy](../../SECURITY.md) · [Private report form](https://github.com/xd-ventures/tf-xd-venture-talos01/security/advisories/new) |
| `build`, `build_common_tools`, `build_floss_tools` | The consumer distributes HCL and scripts as source. OpenTofu initializes and validates the root directly. Make, Python and shell are the contributor interfaces. The owner can cite this packaging model for the form's build applicability decision. [Makefile](../../Makefile) · [Development setup](../../CONTRIBUTING.md) |
| `test`, `test_invocation`, `test_continuous_integration`, `test_policy`, `tests_documented_added`, `tests_are_added` | The contribution guide calls for automated coverage of major behavior. Python unit tests run under pre-commit and the deployed cluster has TAP checks. Recent changes added regression cases for the etcd metric and running server version. [Contributor tests](../../CONTRIBUTING.md#4-run-checks-locally) · [Unit suite](../../scripts/tests/) · [etcd change](https://github.com/xd-ventures/tf-xd-venture-talos01/pull/464) · [Server-version change](https://github.com/xd-ventures/tf-xd-venture-talos01/pull/476) |
| `warnings`, `static_analysis`, `static_analysis_common_vulnerabilities`, `static_analysis_often` | PR checks run OpenTofu validation, TFLint, ShellCheck, secret scanning and Trivy. CodeQL analyzes Python and Actions on PRs and main. [Hook configuration](../../.pre-commit-config.yaml) · [PR validation](../../.github/workflows/pr-validation.yml) · [CodeQL](../../.github/workflows/codeql.yml) |
| `delivery_mitm`, `delivery_unsigned` | Source and releases are distributed over HTTPS. The release includes the SBOM archive and detached signature. The consumer records its provider checksums and pins the module release. [Release](https://github.com/xd-ventures/tf-xd-venture-talos01/releases/tag/v0.1.0) · [Dependency lock](../../infra/.terraform.lock.hcl) · [Module adoption](https://github.com/xd-ventures/tf-xd-venture-talos01/pull/478) |
| `crypto_published`, `crypto_call`, `crypto_floss` | The backup exporter invokes age for encryption. Talos supplies mTLS and the fabric uses Tailscale/WireGuard through upstream implementations. The owner should confirm this inventory covers their cryptographic configuration. [PV exporter](../../scripts/backup-zfs-pv.sh) · [Security model](../../SECURITY.md#security-model) · [Architecture](../ARCHITECTURE.md) |

## Answers requiring additional checks

| Criterion identifiers | Evidence available and decision still needed |
|---|---|
| `report_responses`, `enhancement_responses` | In the form's 2–12 month window for this review (December 1, 2025 through October 1, 2026), all 20 bug-labeled issues were closed. Of 17 enhancement-labeled issues, 15 were closed and the other two had comments. All were opened by organization members. Check unlabelled reports, duplicates and any other intake channel before giving a project-wide answer. [Bug search](https://github.com/xd-ventures/tf-xd-venture-talos01/issues?q=is%3Aissue+label%3Abug+created%3A2025-12-01..2026-10-01) · [Enhancement search](https://github.com/xd-ventures/tf-xd-venture-talos01/issues?q=is%3Aissue+label%3Aenhancement+created%3A2025-12-01..2026-10-01) |
| `vulnerability_report_response`, `release_notes_vulns` | The policy sets a seven-day acknowledgment target. The owner must check the actual private report dates in the last six months and whether any fixed project vulnerability had a public CVE at release time. [Policy](../../SECURITY.md#response-timeline) · [Published advisories](https://github.com/xd-ventures/tf-xd-venture-talos01/security/advisories) |
| `warnings_fixed`, `warnings_strict`, `test_most` | TFLint uses the recommended preset and fails at warning severity. A production plan still reported an OVH storage-resource deprecation. Functional tests run, but no project-wide branch/input coverage measurement was identified. [TFLint configuration](../../.tflint.hcl) · [Tracked provider warning](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/492) · [Testing strategy](../TESTING_STRATEGY.md) |
| `know_secure_design`, `know_common_errors` | The architecture and security decisions offer examples for discussion. A primary developer must confirm their own knowledge against the criterion details. [Architecture decisions](../adr/README.md) |
| `crypto_keylength`, `crypto_working`, `crypto_weaknesses`, `crypto_pfs`, `crypto_password_storage`, `crypto_random` | Confirm negotiated defaults, credential storage, random generation and applicability for the deployed Talos, Argo CD and VPN versions. The backup encryption example alone covers one data path. [Credential handling](../SECRET_ROTATION.md) · [Backup design](../adr/0018-backup-restore-and-disaster-recovery.md) |
| `vulnerabilities_fixed_60_days`, `vulnerabilities_critical_fixed`, `static_analysis_fixed`, `dynamic_analysis_fixed` | Review age, affected artifact, applicability and remediation dates in the restricted alert queues. A successful scan supplies a result for that run. SBOM coverage and advisory ownership have separate tracking. [Backup image inventory](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/485) · [Inventory completeness](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/487) · [Advisory triage](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/488) |
| `no_leaked_credentials` | Gitleaks runs in pre-commit. Confirm secret-scanning findings and actual credential validity privately before attesting. [Hooks](../../.pre-commit-config.yaml) · [Secret-scanning policy](../../.gitleaks.toml) |
| `dynamic_analysis`, `dynamic_analysis_enable_assertions`, `dynamic_analysis_unsafe` | The live suite exercises a deployed cluster. No instrumentation-based pre-release dynamic analysis is documented. GitHub's language inventory lists HCL, Python, Shell and Makefile. The owner can review the form's memory-unsafe language applicability separately. [Live checks](../TESTING_STRATEGY.md#automated-cluster-checks-in-the-repository) · [Language inventory](https://api.github.com/repos/xd-ventures/tf-xd-venture-talos01/languages) |

When submitting the form, record any required justifications and refresh
time-dependent evidence. Keep private reports, dependency alert details and
credential material out of public answers. [Maintainer attestation issue](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/467)

## Attributing supply-chain alerts

The `supply-chain` manifest combines the Python lockfile and scanned container
images. Select the successful `SBOM Generation` run on `main` that submitted
the snapshot under review. Set `run_id` to its numeric ID and download its
CycloneDX reports to a private directory.

```bash
set -euo pipefail
sbom_dir=$(mktemp -d)
sha=$(gh run view "$run_id" --json headSha --jq .headSha)
gh run download "$run_id" --name "sbom-$sha" --dir "$sbom_dir"
```

In the private Dependabot view, read the package ecosystem, name and affected
version range. Match all three against the versioned package URLs in every
`*.cdx.json`, using the ecosystem's naming and version rules. Each matching
report's `metadata.component.name` identifies the image or lockfile. A package
can appear at different versions in several images. For a compiled dependency,
the report's `dependencies` edges can identify the binary that includes it.

Check the available release of each owning artifact. Record the update or
upstream follow-up and verify the next published inventory after rollout.
Keep individual alert records and reachability assessments in the private
security view. [Published SBOM runs](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/workflows/sbom.yml)
