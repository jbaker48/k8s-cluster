# SSO with Pocket ID Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Passkey single sign-on through Pocket ID for Grafana, the DSM web login and Prowlarr.

**Architecture:** Pocket ID runs in a new `security` namespace (created in Task 1) with SQLite on a VolSync-backed PVC, on the internal gateway only. Grafana and DSM use their own OIDC clients. Prowlarr is gated by an Envoy Gateway `SecurityPolicy`.

**Tech Stack:** Flux, app-template 5.3.0, Envoy Gateway 1.10.1, External Secrets (Doppler), VolSync, Pocket ID 3.4.0.

**Spec:** `docs/superpowers/specs/2026-12-25-sso-pocket-id-design.md`

## Global Constraints

- One PR per task from a branch off `main`. The owner merges; agents never do. The next task starts only after the previous one is merged and verified.
- Work in a separate worktree: the main checkout has uncommitted Talos changes that must not be committed.
- Pocket ID is at `https://id.${SECRET_DOMAIN}`, parent `envoy-internal` only. Nothing here is attached to `envoy-external`.
- No LDAP. DSM accounts are local. Doppler and External Secrets stay as they are.
- Local admin logins for Grafana and DSM keep working without Pocket ID.
- Secret values are added to Doppler by the owner and never printed.
- Steps marked **(owner)** are done by the owner in a UI. Steps marked **(live, ask first)** change the cluster outside Git.
- Every YAML file starts with `---` and a schema header, as in `AGENTS.md`.
- Before each commit: `task validate:consistency`, `yamllint -c .yamllint.yaml kubernetes/` and `kustomize build` of each changed app all pass.

## Review Focus

1. Sonarr or Radarr reaches Prowlarr by its public hostname: the gate would break sync. Expected: sync keeps working (Task 4).
2. The NAS, Envoy or Grafana cannot resolve or reach `id.${SECRET_DOMAIN}`. Expected: found before anything depends on it (Task 1).
3. A Pocket ID user has the same email as the Grafana local admin. Expected: both logins still work (Task 2).
4. A user has no email set, or their username differs from DSM's in case or spelling. Expected: a documented requirement, not a second account (Tasks 2 and 3).
5. The only admin loses their passkey. Expected: a tested recovery command (Task 1).

---

### Task 1: Deploy Pocket ID

**Files:**
- Create: `kubernetes/apps/security/pocket-id/ks.yaml`
- Create: `kubernetes/apps/security/pocket-id/app/{kustomization,helmrelease,ocirepository,externalsecret}.yaml`
- Create: `kubernetes/apps/security/{kustomization,namespace}.yaml` (the namespace is not on `main`; the Kustomization lists `./pocket-id/ks.yaml`)
- Create: `docs/runbooks/pocket-id.md`
- Add to the PR: the spec and this plan

**Interfaces:**
- Produces: issuer `https://id.${SECRET_DOMAIN}`; Deployment and Service `pocket-id` in `security`, port 1411; groups `admins` and `users`.

- [ ] **Step 1 (owner):** Add `POCKET_ID_ENCRYPTION_KEY` to Doppler (project `k3s-cluster`, config `prd`), generated with `openssl rand -base64 32`.

- [ ] **Step 2: Write the manifests**

Copy the shape of `kubernetes/apps/media/prowlarr/`.

| Setting | Value |
|---|---|
| Flux `targetNamespace` | `security` |
| `dependsOn` | `miroir-config`, `external-secrets-stores`, `volsync` |
| `postBuild.substitute` | `APP: pocket-id`, `VOLSYNC_CAPACITY: 1Gi`, `VOLSYNC_SCHEDULE: "35 * * * *"` |
| Kustomize resources | the three app files and `../../../../templates/volsync` |
| HelmRelease retries and rollback | as `AGENTS.md` requires (not Prowlarr's `-1`) |
| Controller strategy | `Recreate`, one replica |
| Image | `ghcr.io/pocket-id/pocket-id:v3.4.0@sha256:a8ea109244b62dec1384f70715ba6a9b1a3a155f86c6bcf8792a08915f85611d` |
| Env | `APP_URL=https://id.${SECRET_DOMAIN}`, `TRUST_PROXY=10.69.0.0/16`, `ENCRYPTION_KEY` from Secret `pocket-id-secret` |
| User | `runAsUser`, `runAsGroup`, `fsGroup` 568 (the VolSync mover's UID), non-root |
| Container security | read-only root, no privilege escalation, drop `ALL` |
| Volumes | existing claim `pocket-id` at `/app/data`; `emptyDir` at `/tmp` |
| Probes | HTTP `/healthz` on 1411 |
| Route | `id.${SECRET_DOMAIN}`, `envoy-internal`, section `https` |
| ExternalSecret | `pocket-id` → Secret `pocket-id-secret`, key `ENCRYPTION_KEY` from `POCKET_ID_ENCRYPTION_KEY` |

- [ ] **Step 3: Check the render**

Run: `kustomize build kubernetes/apps/security/pocket-id/app | grep '^kind:' | sort`
Expected: `ExternalSecret` (2), `HelmRelease`, `OCIRepository`, `PersistentVolumeClaim`, `ReplicationDestination`, `ReplicationSource`. Then the Global Constraints checks pass.

- [ ] **Step 4: Write the runbook**

Cover: first-time setup at `/signup/setup`; creating users (username, email, group, two passkeys); recovery with `kubectl -n security exec deploy/pocket-id -- /app/pocket-id one-time-access-token <username>`; that the backup needs `POCKET_ID_ENCRYPTION_KEY`.

- [ ] **Step 5: Commit, open the PR, wait for the owner to merge**

Commit message: `feat(security): deploy Pocket ID`

- [ ] **Step 6: Verify the deployment**

Run: `flux get kustomizations -A | grep pocket-id; kubectl -n security get pods,pvc,httproute`
Expected: Ready `True`, pod `Running`, PVC `Bound`.

- [ ] **Step 7: Verify in-cluster reachability**

Run: `kubectl -n observability exec deploy/grafana -c grafana -- sh -c 'curl -sS "${GF_SERVER_ROOT_URL/grafana./id.}/.well-known/openid-configuration"'`
Expected: JSON whose `issuer` is `https://id.<domain>`. If the shell rejects the substitution, pass the URL literally. On a DNS or connection failure, stop and report: the fix is a design change (cluster DNS), not part of this task.

- [ ] **Step 8 (owner):** Complete `/signup/setup`, create groups `admins` and `users`, set an email on each user, register two passkeys.

- [ ] **Step 9 (live, ask first):** Run the recovery command from the runbook and confirm its link signs in.

- [ ] **Step 10 (live, ask first):** `task volsync:snapshot NS=security APP=pocket-id`
Expected: the ReplicationSource reports `Successful`.

### Task 2: Grafana login

**Files:**
- Modify: `kubernetes/apps/observability/grafana/app/helmrelease.yaml` (`grafana.ini`, `envFromSecrets`)
- Modify: `kubernetes/apps/observability/grafana/app/externalsecret.yaml`

**Interfaces:**
- Consumes: the issuer and group `admins` from Task 1.

- [ ] **Step 1 (owner):** Create client `Grafana` in Pocket ID: client ID `grafana` (advanced options), callback `https://grafana.<domain>/login/generic_oauth`, PKCE on, all users allowed. Add its secret to Doppler as `OIDC_GRAFANA_CLIENT_SECRET`. If the UI will not take a custom ID, use the generated ID in Step 3; it is not secret.

- [ ] **Step 2:** Add ExternalSecret `grafana-oidc` → Secret `grafana-oidc-secret` with key `GF_AUTH_GENERIC_OAUTH_CLIENT_SECRET`, and add that Secret to `envFromSecrets`.

- [ ] **Step 3:** Add to `grafana.ini`, leaving `auth.anonymous` and the login form unchanged:

```yaml
auth.generic_oauth:
  enabled: true
  name: Pocket ID
  client_id: grafana
  scopes: openid profile email groups
  auth_url: https://id.${SECRET_DOMAIN}/authorize
  token_url: https://id.${SECRET_DOMAIN}/api/oidc/token
  api_url: https://id.${SECRET_DOMAIN}/api/oidc/userinfo
  use_pkce: true
  allow_sign_up: true
  login_attribute_path: preferred_username
  role_attribute_path: contains(groups[*], 'admins') && 'GrafanaAdmin' || 'Viewer'
  allow_assign_grafana_admin: true
```

- [ ] **Step 4:** Run the Global Constraints checks, commit `feat(grafana): sign in with Pocket ID`, open the PR, wait for merge.

- [ ] **Step 5 (owner):** Verify: an `admins` user signs in as server admin; a `users` user is Viewer; the local admin still signs in with its password. If the local admin shares an email with a Pocket ID user and sign-in fails with "user already exists", change the local admin's email in Grafana and retest.

- [ ] **Step 6:** Record in the runbook that every user needs an email address.

### Task 3: DSM web login

**Files:**
- Create: `docs/runbooks/synology-sso.md`

**Interfaces:**
- Consumes: the issuer and Pocket ID usernames from Task 1.

- [ ] **Step 1 (owner):** Confirm DSM is reached at an HTTPS hostname with a browser-trusted certificate, and that the NAS can open `https://id.<domain>/.well-known/openid-configuration` (over SSH with `curl`). If either fails, stop and report.

- [ ] **Step 2:** Write the runbook: Pocket ID client `Synology` with the DSM HTTPS URL as callback; DSM Control Panel → Domain/LDAP → SSO Client → OpenID Connect, profile OIDC, well-known URL, application ID and secret, account type local, username claim `preferred_username`; local accounts named exactly as the Pocket ID usernames, lowercase; one local administrator kept for password sign-in. Source: https://pocket-id.org/docs/client-examples/synology

- [ ] **Step 3 (owner):** Follow it.

- [ ] **Step 4 (owner):** Verify: passkey sign-in lands in the matching DSM account; a Pocket ID user with no DSM account is refused; the local administrator signs in with a password; an SMB share still mounts.

- [ ] **Step 5:** Correct the runbook where DSM differed, commit `docs: add Synology SSO runbook`, open the PR.

### Task 4: Gate Prowlarr at the gateway

**Files:**
- Create: `kubernetes/apps/media/prowlarr/app/securitypolicy.yaml`
- Modify: `kubernetes/apps/media/prowlarr/app/externalsecret.yaml`, `kustomization.yaml`

**Interfaces:**
- Consumes: the issuer and group `admins` from Task 1.
- Produces: SecurityPolicy `prowlarr-oidc` on HTTPRoute `prowlarr`.

- [ ] **Step 1 (owner):** In Prowlarr → Settings → Apps, set each app's "Prowlarr Server" to `http://prowlarr.media.svc.cluster.local`, then test each app. In Sonarr, Radarr and Lidarr, confirm indexer URLs now use that address. List any client outside the cluster that calls the Prowlarr API by hostname; if there is one, stop and add an API path exemption to this task.

- [ ] **Step 2 (owner):** Create client `Prowlarr` in Pocket ID: client ID `prowlarr`, callback `https://prowlarr.<domain>/oauth2/callback`, allowed group `admins` only. Add its secret to Doppler as `OIDC_PROWLARR_CLIENT_SECRET`.

- [ ] **Step 3:** Add ExternalSecret `prowlarr-oidc` → Secret `prowlarr-oidc-secret` with key `client-secret`.

- [ ] **Step 4:** Create the policy and list it in the Kustomization:

```yaml
---
# yaml-language-server: $schema=https://kubernetes-schemas.pages.dev/gateway.envoyproxy.io/securitypolicy_v1alpha1.json
apiVersion: gateway.envoyproxy.io/v1alpha1
kind: SecurityPolicy
metadata:
  name: prowlarr-oidc
spec:
  targetRefs:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      name: prowlarr
  oidc:
    provider:
      issuer: https://id.${SECRET_DOMAIN}
    clientID: prowlarr
    clientSecret:
      name: prowlarr-oidc-secret
    redirectURL: https://prowlarr.${SECRET_DOMAIN}/oauth2/callback
    logoutPath: /logout
```

- [ ] **Step 5:** Run the Global Constraints checks, commit `feat(prowlarr): require Pocket ID at the gateway`, open the PR, wait for merge.

- [ ] **Step 6: Verify**

Run: `kubectl -n media get securitypolicy prowlarr-oidc -o jsonpath='{.status.ancestors[0].conditions[?(@.type=="Accepted")].status}'`
Expected: `True`.

- [ ] **Step 7 (owner):** Verify: an `admins` passkey reaches Prowlarr; a `users` account is refused; app tests in Settings → Apps pass; a search in Sonarr returns results.

### Task 5: Remove Prowlarr's own login and run the outage test

**Files:**
- Modify: `kubernetes/apps/media/prowlarr/app/helmrelease.yaml`
- Modify: `docs/runbooks/pocket-id.md`

- [ ] **Step 1:** Add env `PROWLARR__AUTH__METHOD: External`. Run the Global Constraints checks, commit `feat(prowlarr): leave authentication to the gateway`, open the PR, noting that any pod in the cluster can then reach the UI without a login. Wait for merge.

- [ ] **Step 2 (owner):** Verify: one passkey prompt and no Prowlarr login; app tests still pass.

- [ ] **Step 3 (live, ask first):** `kubectl -n security scale deploy/pocket-id --replicas=0`. Confirm in a private window that the Grafana and DSM local admins sign in. Restore with `--replicas=1` and confirm the pod is Ready.

- [ ] **Step 4:** Add the outage behaviour to the runbook (Prowlarr is unavailable to new sessions while Pocket ID is down), commit `docs: record Pocket ID outage behaviour`, open the PR.
