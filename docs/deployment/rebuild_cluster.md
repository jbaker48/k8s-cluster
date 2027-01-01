# Complete Cluster Rebuild Guide

This guide covers rebuilding the Kubernetes cluster from scratch, including all prerequisites, the exact sequence of operations, and troubleshooting common issues.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Pre-Rebuild Checklist](#pre-rebuild-checklist)
3. [Cluster Teardown](#cluster-teardown)
4. [Bootstrap Sequence](#bootstrap-sequence)
5. [Post-Bootstrap Verification](#post-bootstrap-verification)
6. [Troubleshooting](#troubleshooting)
7. [Dependency Reference](#dependency-reference)

---

## Prerequisites

### Required Tools

All tools are managed by mise. Install them with:

```bash
mise trust
mise install
```

Every tool the tasks call is declared in `.mise.toml`, including `kubectl`,
`talosctl`, `talhelper`, `flux`, `helm`, `helmfile`, `kustomize`, `sops`,
`age`, `yq`, `jq`, `task`, `kubeconform`, `yamllint`, `minijinja-cli`,
`stern`, `pre-commit` and `cloudflared`.

Confirm they resolve through mise and not a system package manager, since a
Homebrew binary earlier in `PATH` will shadow the pinned version:

```bash
mise doctor
mise which talhelper
```

### Required Files

Before rebuilding, ensure these files exist:

| File | Purpose | How to Create |
|------|---------|---------------|
| `age.key` | SOPS decryption key | Must exist from original setup |
| `.sops.yaml` | SOPS configuration | Should exist in repo |
| `kubernetes/bootstrap/talos/talsecret.sops.yaml` | Talos secrets | Generated on first bootstrap or restore from backup |
| `kubernetes/flux/vars/cluster-secrets.sops.yaml` | Cluster secrets | Must exist (encrypted) |

### Network Requirements

| Component | IP/Range | Purpose |
|-----------|----------|---------|
| Control Plane VIP | 10.20.0.250 | Kubernetes API endpoint |
| talos01 | 10.20.0.14 | Control plane node |
| talos02 | 10.20.0.15 | Control plane node |
| talos03 | 10.20.0.16 | Control plane node |
| talos04 | 10.20.0.17 | Worker node |
| Pod Network | 10.69.0.0/16 | Container networking |
| Service Network | 10.96.0.0/16 | Kubernetes services |

---

## Pre-Rebuild Checklist

### 1. Backup Critical Data

```bash
# Snapshot all VolSync-enabled apps
task volsync:snapshot NS=media APP=plex
task volsync:snapshot NS=home APP=home-assistant-v2
# ... repeat for all apps with VolSync

# Verify backups completed
kubectl get replicationsources -A
```

### 2. Document Current State (Optional)

```bash
# Save current Flux state
flux get kustomizations -A > /tmp/flux-state.txt
flux get helmreleases -A >> /tmp/flux-state.txt

# Save PVC information
kubectl get pvc -A > /tmp/pvc-state.txt
```

### 3. Verify Secrets Are Accessible

```bash
# Test SOPS decryption
sops -d kubernetes/flux/vars/cluster-secrets.sops.yaml > /dev/null && echo "Secrets OK"

# Verify age key
test -f age.key && echo "Age key OK"
```

---

## Cluster Teardown

### Option A: Full Reset (Recommended for Clean Rebuild)

This resets all nodes to maintenance mode and wipes cluster state:

```bash
# WARNING: This destroys the entire cluster
task talos:reset
```

Wait for all nodes to reboot into maintenance mode (can take 2-3 minutes per node).

### Option B: Partial Reset (Keep Talos Secrets)

If you want to preserve Talos secrets for faster rebuild:

```bash
# Reset without wiping secrets
task talos:reset -- --force
```

### Storage (Miroir)

Storage is now Miroir (it replaced Rook-Ceph in November 2026). On a rebuild, wipe the
Miroir data disks before Miroir starts. On each node, identify them with
`talosctl -n <ip> get discoveredvolumes`, then run
`talosctl -n <ip> wipe disk <device>`. Never wipe the install disk. For a
volume reported as outdated, see `docs/runbooks/miroir-volume-outdated.md`.

---

## Bootstrap Sequence

The bootstrap follows a strict 3-phase sequence. **Do not skip phases or run out of order.**

### Phase 1: Bootstrap Talos

This phase provisions the Talos Linux OS layer and establishes the Kubernetes control plane.

```bash
task bootstrap:talos
```

**What happens:**
1. Generates `talsecret.sops.yaml` if it doesn't exist
2. Encrypts secrets with SOPS
3. Generates machine configurations from `talconfig.yaml`
4. Applies configuration to all nodes
5. Bootstraps etcd cluster
6. Generates kubeconfig

**Expected duration:** 3-5 minutes

**Verification:**
```bash
# Check nodes are responding
talosctl -n 10.20.0.14 health

# Nodes will show NotReady (no CNI yet)
kubectl get nodes
```

### Phase 2: Bootstrap Apps (Helmfile)

This phase deploys essential system components before Flux takes over.

```bash
task bootstrap:apps
```

**What happens:**
1. Waits for nodes to reach `Ready=False` state
2. **Creates privileged namespaces** (miroir-system, observability, network, etc.)
3. Deploys Helmfile releases in order:
   - `prometheus-operator-crds` (observability)
   - `cilium` (kube-system) - CNI
   - `coredns` (kube-system) - DNS
   - `spegel` (kube-system) - Registry mirror
   - `flux` (flux-system) - GitOps controller
4. Waits for all nodes to become Ready

**Expected duration:** 5-10 minutes

**Verification:**
```bash
# Nodes should now be Ready
kubectl get nodes

# Cilium should be running
kubectl -n kube-system get pods -l app.kubernetes.io/name=cilium

# CoreDNS should be running
kubectl -n kube-system get pods -l app.kubernetes.io/name=coredns
```

### Phase 3: Bootstrap Flux

This phase configures Flux to take over GitOps management.

```bash
task bootstrap:flux
```

**What happens:**
1. Applies GitHub deploy key (if exists)
2. Creates `sops-age` secret for decryption
3. Applies encrypted cluster secrets
4. Applies cluster settings ConfigMap
5. Applies Flux configuration (starts GitOps reconciliation)

**Expected duration:** 2-3 minutes (Flux starts), 15-30 minutes (full reconciliation)

**Verification:**
```bash
# Check Flux components
flux check

# Watch Flux reconciliation
flux get kustomizations -A --watch
```

---

## Post-Bootstrap Verification

### 1. Check Core Infrastructure (First 5-10 minutes)

```bash
# External Secrets (must be healthy first)
flux get kustomization external-secrets -n flux-system
kubectl -n external-secrets get pods

# OpenEBS
flux get kustomization openebs -n flux-system
kubectl -n openebs-system get pods

# Miroir
flux get kustomization miroir -n flux-system
kubectl -n miroir-system get pods
```

### 2. Check Storage (10-20 minutes)

```bash
# Storage pools and classes are configured
flux get kustomization miroir-config -n flux-system

# Every node should list its pool, and every volume should be Ready
kubectl get miroirnodes
kubectl get miroirvolumes

# Verify storage classes exist
kubectl get storageclasses
```

**Expected storage classes:**
- `miroir-replicated` (default) - Two replicas on different nodes
- `miroir-local` - One replica
- `openebs-hostpath` - Local node storage

### 3. Check Networking

```bash
# Ingress controllers
kubectl -n network get pods

# Certificates
kubectl get certificates -A

# External DNS (if using)
kubectl -n network logs -l app.kubernetes.io/name=external-dns
```

### 4. Check Applications

```bash
# Overall Flux status
flux get kustomizations -A | grep -v "True"

# Any failed HelmReleases
flux get helmreleases -A | grep -v "True"

# Pods not running
kubectl get pods -A | grep -v Running | grep -v Completed
```

### 5. Restore Data from Backups

Once storage is healthy, restore application data:

```bash
# Example: Restore Plex from 3rd previous snapshot
task volsync:restore NS=media APP=plex PREVIOUS=3

# Example: Restore Home Assistant
task volsync:restore NS=home APP=home-assistant-v2 PREVIOUS=1
```

---

## Troubleshooting

### Nodes Not Becoming Ready

**Symptom:** `kubectl get nodes` shows NotReady

**Check Cilium:**
```bash
kubectl -n kube-system get pods -l app.kubernetes.io/name=cilium
kubectl -n kube-system logs -l app.kubernetes.io/name=cilium-agent --tail=50
```

**Check kubelet:**
```bash
talosctl -n 10.20.0.14 logs kubelet
```

### Flux Kustomization Stuck

**Symptom:** Kustomization shows `False` or stuck reconciling

```bash
# Get detailed status
flux get kustomization <name> -n flux-system

# Check events
kubectl describe kustomization <name> -n flux-system

# Force reconciliation
flux reconcile kustomization <name> -n flux-system --with-source
```

### External Secrets Not Syncing

**Symptom:** ExternalSecrets show error status

```bash
# Check ClusterSecretStore
kubectl get clustersecretstore

# Check ExternalSecret status
kubectl get externalsecrets -A

# View external-secrets operator logs
kubectl -n external-secrets logs -l app.kubernetes.io/name=external-secrets
```

### Miroir Volumes Not Healthy

**Symptom:** A volume is not `Ready`, or shows fewer replicas than expected

```bash
kubectl get miroirnodes
kubectl get miroirvolumes
kubectl describe miroirvolume <name>
kubectl -n miroir-system get pods
```

For a volume reported as outdated, see
[miroir-volume-outdated.md](../runbooks/miroir-volume-outdated.md).

### Stuck Resources with Finalizers

If resources won't delete during teardown:

```bash
# Generic resource (replace with actual resource)
kubectl patch <resource> <name> -n <namespace> -p '{"metadata":{"finalizers":[]}}' --type=merge
```

### HelmRelease Stuck in "Not Ready"

```bash
# Get HelmRelease status
flux get helmrelease <name> -n <namespace>

# Check Helm history
helm history <name> -n <namespace>

# Force upgrade
flux reconcile helmrelease <name> -n <namespace> --force

# Nuclear option: uninstall and let Flux reinstall
flux suspend helmrelease <name> -n <namespace>
helm uninstall <name> -n <namespace>
flux resume helmrelease <name> -n <namespace>
```

### Namespace Privilege Issues

**Symptom:** Pods failing with security context errors

Privileged namespaces are created during `bootstrap:apps`. If a namespace is missing privilege labels:

```bash
# Check namespace labels
kubectl get namespace <name> -o yaml | grep pod-security

# Manually add privilege labels if missing
kubectl label namespace <name> \
  pod-security.kubernetes.io/enforce=privileged \
  pod-security.kubernetes.io/audit=privileged \
  pod-security.kubernetes.io/warn=privileged
```

---

## Dependency Reference

### Bootstrap Dependency Chain

```
Phase 1: task bootstrap:talos
├── Generate talsecret.sops.yaml
├── Generate machine configs
├── Apply configs to nodes
├── Bootstrap etcd
└── Generate kubeconfig

Phase 2: task bootstrap:apps
├── Wait for nodes (Ready=False)
├── Create privileged namespaces ← CRITICAL
│   ├── miroir-system (privileged)
│   ├── observability (privileged)
│   ├── network (privileged)
│   ├── openebs-system (privileged)
│   ├── volsync-system (privileged)
│   ├── tools (privileged)
│   ├── database (privileged)
│   ├── home (privileged)
│   └── media (privileged)
├── Helmfile releases:
│   ├── prometheus-operator-crds
│   ├── cilium (depends on crds)
│   ├── coredns (depends on cilium)
│   ├── spegel (depends on coredns)
│   └── flux (depends on coredns, spegel)
└── Wait for nodes (Ready=True)

Phase 3: task bootstrap:flux
├── Apply GitHub deploy key
├── Create sops-age secret
├── Apply cluster-secrets
├── Apply cluster-settings
└── Apply Flux config → GitOps takes over
```

### Flux Infrastructure Dependencies

```
external-secrets
    └── external-secrets-stores ── [Most applications]

snapshot-controller
    ├── volsync ── [Apps with VolSync backups]
    └── miroir-config (also needs miroir) ── [Apps using Miroir storage]

openebs
    └── cloudnative-pg-cluster (also needs cloudnative-pg)

cert-manager
    └── cert-manager-issuers
            └── certificates-import
                    └── envoy-gateway
```

### Privileged Namespaces

These namespaces require `pod-security.kubernetes.io/enforce: privileged`:

| Namespace | Reason |
|-----------|--------|
| `miroir-system` | Storage needs kernel and disk access |
| `observability` | Prometheus node exporters need host access |
| `network` | Cilium CNI needs eBPF/network access |
| `openebs-system` | Storage operator needs host path access |
| `volsync-system` | Backup movers need privileged access |
| `tools` | Device plugins need host device access |
| `database` | Database operators may need elevated access |
| `home` | Home automation apps need device access |
| `media` | Media apps need transcoding/device access |

---

## Quick Reference Commands

```bash
# Full rebuild from scratch
task talos:reset
# Wait for nodes to reboot...
task bootstrap:talos
task bootstrap:apps
task bootstrap:flux

# Check overall status
flux get kustomizations -A
kubectl get pods -A | grep -v Running

# Force full reconciliation
task reconcile

# Storage status
kubectl get miroirnodes,miroirvolumes

# Unlock stuck VolSync repos
task volsync:unlock
```

---

## Recovery Scenarios

### Scenario: Single Node Failure

**See [rebuild_node.md](./rebuild_node.md) for the full procedure.** Rebuilding
one node is not a scaled-down cluster rebuild — it has its own constraints:

- All three nodes are etcd members, so a second node must never be wiped while
  one is down, or the API becomes read-only and the node cannot rejoin.
- `openebs-hostpath` data is node-local and is destroyed by a wipe. `miroir-local`
  volumes with their only replica there are lost too; `miroir-replicated` survives.
- A rebuilt node needs its CloudNativePG instance replaced by hand before the
  database will recover.

### Scenario: Complete Cluster Loss (Disaster Recovery)

1. Ensure you have:
   - `age.key` (CRITICAL - cannot recover without this)
   - Git repository access
   - Network infrastructure (DHCP/DNS)
2. Follow full [Bootstrap Sequence](#bootstrap-sequence)
3. Restore data from off-cluster backups (VolSync restic repos)

### Scenario: Miroir Pool Disk Loss

`miroir-replicated` volumes keep running from their other replica. Volumes on
`miroir-local` whose only replica was on that disk are lost.

1. Replace the disk and update that node in
   `kubernetes/apps/miroir-system/miroir/config/miroirnode.yaml`
2. Watch the replicas resync: `kubectl get miroirvolumes`
3. If both replicas of a volume are lost, restore the app from its VolSync backup
