# AGENTS.md

Guidance for AI coding agents working in this repository. `CLAUDE.md` is a symlink to this file.

## Overview

Self-hosted Kubernetes cluster: **Talos Linux** nodes, **Flux CD** GitOps, **SOPS (age)** and External Secrets for secrets, **Cilium** CNI, **Miroir** replicated storage, **VolSync** backups. All changes go through Git; Flux reconciles the cluster from `main`.

## Repository map

- `kubernetes/apps/<namespace>/<app>/` - one Flux Kustomization (`ks.yaml`) plus `app/` resources per app
- `kubernetes/bootstrap/talos/` - `talconfig.yaml`, `talenv.yaml` (overrides versions), `talsecret.sops.yaml`
- `kubernetes/bootstrap/helmfile.yaml` - bootstrap charts installed before Flux
- `kubernetes/flux/` - root `apps.yaml`, `config/`, `repositories/`, `vars/` (cluster-settings, cluster-secrets)
- `kubernetes/components/` and `kubernetes/templates/volsync/` - shared Kustomize components and VolSync templates
- `.taskfiles/` and `Taskfile.yaml` - task definitions; `scripts/` - validation and fix scripts
- `.github/` - workflows, `renovate.json5`, labels
- `docs/` - runbooks and notes; `docs/sre-agent/` is archived

## Commands

```bash
mise trust && mise install      # install tools
task --list-all                 # list every task
task validate:all               # YAML, Kustomize, Flux, consistency checks
task validate:consistency       # schema and required-property checks
task maintain:consistency       # auto-fix formatting/schemas, then validate
kustomize build kubernetes/apps/<ns>/<app>/app >/dev/null
```

Live-cluster tasks (only when the user asks): `task reconcile`, `task talos:generate-config` (render only), `task talos:apply-node IP=<ip>`, `task talos:upgrade-node IP=<ip>`, `task talos:upgrade-k8s`, `task talos:reset`, `task bootstrap:talos|apps|flux`.

VolSync: `task volsync:snapshot NS=<ns> APP=<app>`, `task volsync:restore NS=<ns> APP=<app> PREVIOUS=<n>`, `task volsync:unlock`, `task volsync:unlock-local NS=<ns> APP=<app>`, `task volsync:state-suspend|state-resume`.

Read-only inspection: `kubectl get pods -A`, `flux get kustomizations -A`, `flux get helmreleases -A`, `talosctl health`.

## App structure

```text
kubernetes/apps/<namespace>/<app>/
  ks.yaml                  # Flux Kustomization
  app/kustomization.yaml   # Kustomize resource list
  app/helmrelease.yaml     # most apps use the bjw-s app-template
  app/externalsecret.yaml  # optional
  app/ocirepository.yaml   # optional chart source
```

New app: create the directory, add the app to the namespace `kustomization.yaml`, run `task validate:all`.

Every YAML file starts with `---` and a schema header:

| File | Schema |
|---|---|
| Flux Kustomization (`ks.yaml`) | `https://raw.githubusercontent.com/fluxcd-community/flux2-schemas/main/kustomization-kustomize-v1.json` |
| App Kustomization | `https://json.schemastore.org/kustomization` |
| app-template HelmRelease | `https://raw.githubusercontent.com/bjw-s/helm-charts/main/charts/other/app-template/schemas/helmrelease-helm-v2.schema.json` |
| Other HelmRelease | `https://raw.githubusercontent.com/fluxcd-community/flux2-schemas/main/helmrelease-helm-v2.json` |
| GitHub workflow | `https://json.schemastore.org/github-workflow.json` |
| Taskfile | `https://taskfile.dev/schema.json` |

## Conventions

- 2-space YAML, 4-space shell, LF endings, final newline, no trailing whitespace (`.editorconfig`)
- Key order `apiVersion`, `kind`, `metadata`, `spec`; comments on their own line above, not inline
- Names are kebab-case and match the app name; use `app.kubernetes.io/name` and `instance` labels
- Cluster variables are `${VAR_NAME}` substitutions from `kubernetes/flux/vars/`
- Shell scripts: `set -euo pipefail`, errors to stderr
- Flux Kustomization requires `targetNamespace`, `interval` (30m), `retryInterval` (1m), `timeout` (10m), `commonMetadata`, `sourceRef`, `prune`; use `dependsOn` and `healthChecks` where relevant
- HelmRelease requires `chartRef`, `interval` (1h), `install.remediation.retries: 3`, `upgrade.cleanupOnFail: true` with `remediation.strategy: rollback` and `retries: 3`
- ExternalSecrets use `secretStoreRef` (usually `doppler-secrets`)
- Do not use `helmrelease-helm-v2beta2` schemas or commented-out apps

## Secrets and operational safety

- Never commit plaintext secrets, `age.key`, `kubeconfig`, or decrypted `*.sops.yaml` content; edit encrypted files only with `sops` and never print plaintext.
- Editing the repo does not authorise live cluster changes. Do not run reconcile, apply, upgrade, reset, suspend or restore commands unless the user asks.
- Treat these as data-loss risks and call them out: PVC or storage class changes, VolSync or ReplicationSource changes, CloudNative-PG clusters, `prune`/`suspend`, and renaming resources (a rename deletes and recreates).
- Never commit directly to `main`; use a branch and PR.

## Validation and CI

Run `task validate:all` before proposing a change. CI runs `flux-diff` (rendered diff of the PR) and `lint` (yamllint and actionlint) on pull requests; both must pass.

## Merge policy

- Agents never merge PRs; the owner merges.
- `ai-review` (in-cluster runner `k8s-cluster-ci` calling litellm) comments on PRs. It is **advisory only** and never merges.
- Merges are by humans, plus Renovate-native automerge for a narrow allowlist defined in `.github/renovate.json5` (trusted-org image digests, selected low-risk patches, GitHub Actions minor/patch), gated on CI checks passing.
- Talos, Kubernetes, Cilium, Flux and all major updates never automerge; this is enforced by deterministic Renovate `packageRules`, not agent judgment. Do not widen automerge rules without explicit approval.
- Post-merge safety is Flux HelmRelease rollback remediation plus existing alerting. There is no custom health-gate or auto-revert.

## Task guidance

Skills live in `.agents/skills/` (`.claude/skills` links to it).

- Reviewing a Renovate or dependency PR: use `renovate-review`.
- Reviewing any PR (the AI Review workflow loads this): follow `.agents/instructions/pr-review.instructions.md`.

## Workflow

Track work in GitHub issues on this repo; raise anything you find as an issue with its evidence. `k8s-*` IDs in code and docs are retired Beads IDs; see `.archive/agent-workflow/README.md`.

Use non-interactive flags for file operations (`cp -f`, `mv -f`, `rm -f`, `rm -rf`): these commands may be aliased to `-i` and hang waiting for input.

Archived planning docs: `docs/sre-agent/` (superseded by #1248).
