---
name: renovate-review
description: Use when reviewing a Renovate (or other dependency-bump) pull request in this GitOps cluster repo. Covers identifying every version change, classifying it, checking flux-diff output and upstream release notes, finding consumers of renamed or removed things, and escalating risky changes.
---

# Reviewing a Renovate PR

Never fabricate tool results or release-note content. If you could not verify something, say "unverified" and why.

## 1. Enumerate every change

Read the full PR diff, not just the title. List each changed dependency with old and new version, and classify it:

- OCIRepository chart tag (`kubernetes/apps/**/app/ocirepository.yaml`)
- Container image tag or digest (HelmRelease values, manifests)
- Other HelmRelease values or Helm repository versions
- Talos or Kubernetes version (`kubernetes/bootstrap/talos/talconfig.yaml`, `kubernetes/bootstrap/talos/talenv.yaml`)
- Bootstrap charts (`kubernetes/bootstrap/helmfile.yaml`)
- GitHub Actions (`.github/workflows/`)

Grouped PRs bundle several of these; review each separately.

## 2. Check rendered impact

Read the `flux-diff` CI output on the PR (`gh pr checks`, `gh run view --log`). It shows what Flux will actually change. If it is missing or failed, report that as missing evidence. Locally, `kustomize build kubernetes/apps/<ns>/<app>/app` and `task validate:all` help.

## 3. Verify upstream

Open the upstream release notes or changelog for every chart and image between old and new versions (use `gh release view` or the project's changelog; skip nothing a major or minor bump passes through). Do not rely on Renovate's PR description alone. Look for breaking changes, renamed or removed values, CRD changes, default changes, migrations, and security notes. For charts, also check whether the app version moved.

## 4. Search for consumers

If anything is renamed, removed or re-labelled, grep the repo for consumers: selectors, ServiceMonitors and PrometheusRules, alerts, NetworkPolicies, HTTPRoutes, `dependsOn`, `healthChecks`, `valuesFrom`, and ExternalSecret templates.

## 5. Talos and Kubernetes

Compare against `kubernetes/bootstrap/talos/talconfig.yaml` and `talenv.yaml` (talenv takes precedence). Check the Talos support matrix for the Kubernetes version, Talos release notes, and that Cilium and other system charts support the target. These never automerge; always recommend human review and a node-by-node rollout (`task talos:upgrade-node`, `task talos:upgrade-k8s`, run only by the user).

## 6. Escalate

Flag for human attention, with the evidence: storage or data-loss risk (Miroir, OpenEBS, PVCs, VolSync, CloudNative-PG), CRD changes, security relaxations (permissions, NetworkPolicy, RBAC, privileged settings), anything that changes `prune` or `suspend` behaviour, and major version bumps.

## 7. Report

- Digest-only or trusted-image digest bumps: keep it to a few lines (what changed, CI status, verdict).
- Otherwise: changes found, evidence checked, what is unverified, risks, and a verdict (approve, needs human, or blocked) with reasons.
- The AI review is advisory; a human or Renovate's allowlisted automerge performs the merge.
