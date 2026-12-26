# Home Assistant Sign-in with Pocket ID Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** People sign in to Home Assistant with their Pocket ID passkey, and the passwordless network login is gone.

**Architecture:** The `hass-oidc-auth` custom integration, installed with HACS and configured in YAML as a public PKCE client. This repo supplies the discovery URL; `jbaker48/home-assistant-config` holds the auth config. New and old logins run side by side until everyone is linked.

**Tech Stack:** Home Assistant 2026.12.3, hass-oidc-auth 1.4.0, Pocket ID, Flux, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-26-home-assistant-sso-design.md`

## Global Constraints

- One PR per code task. The owner merges; agents never do. A task starts only when the previous one is merged and verified.
- Steps marked **(owner)** are done by the owner in a UI. Steps marked **(live, ask first)** change the cluster outside Git.
- `k8s-cluster` branches from `main`. `home-assistant-config` branches from `origin/ha-v2-config`, in its own worktree.
- Every merge to a config path in `home-assistant-config` restarts Home Assistant (about 70s down, 60s more to repopulate).
- Pocket ID client ID `home-assistant`, public client with PKCE, no secret.
- Callback `https://hass.<domain>/auth/oidc/callback`.
- Groups `admins` and `users`; anyone in neither is refused.
- Secrets are never printed. Do not read Home Assistant's `.storage/auth*` files: they hold session tokens.

## Review Focus

1. A Home Assistant username differs from the Pocket ID username, even in case. Linking is an exact match. Expected: sign-in refused, no second user (Task 1 prerequisite, Task 3 check).
2. The wall tablet relies on `trusted_networks` today. Expected: it is on its own account before that is removed (Task 4).
3. Pocket ID is down when Home Assistant restarts. Expected: it starts and the emergency account signs in (Task 5).
4. The integration is missing, for example after a volume restore. Expected: password login still works, and the runbook says to reinstall through HACS (Task 1 runbook).
5. Sessions created by the passwordless login outlive its removal. Expected: found and signed out (Task 5).

---

### Task 1: Prerequisites and discovery URL (`k8s-cluster`)

**Files:**
- Modify: `kubernetes/apps/home/home-assistant-v2/app/helmrelease.yaml` (`containers.app.env`)
- Create: `docs/runbooks/home-assistant-sso.md`
- Add to the PR: the spec and this plan

**Interfaces:**
- Produces: env var `SECRET_OIDC_DISCOVERY_URL` in the Home Assistant container.

- [ ] **Step 1 (owner):** Confirm, and stop if any fails:
  - the owner account signs in with its password at `https://hass.<domain>/?skip_oidc_redirect=true` (today, without the query string);
  - each person's Home Assistant username (Settings → People → Users) equals their Pocket ID username exactly; change the Pocket ID one if not;
  - browsers and phone apps use `https://hass.<domain>`;
  - whether anything besides people, including the tablet, relies on the passwordless login.
- [ ] **Step 2: Check Home Assistant reaches Pocket ID (live, ask first)**

Run: `kubectl -n home exec deploy/home-assistant-v2 -c app -- python3 -c "import urllib.request,sys;print(urllib.request.urlopen(sys.argv[1],timeout=10).status)" https://id.<domain>/.well-known/openid-configuration`
Expected: `200`.

- [ ] **Step 3:** Add `SECRET_OIDC_DISCOVERY_URL: https://id.${SECRET_DOMAIN}/.well-known/openid-configuration` to the container env.
- [ ] **Step 4:** Write the runbook: add a person (same username in both; set `require_existing_user: false` for their first sign-in, or create the Home Assistant user first and enable linking briefly); phone sign-in with the 6-digit code; emergency sign-in at `/?skip_oidc_redirect=true`; reinstall the integration through HACS after a restore; upgrade the integration and the CI pin together.
- [ ] **Step 5:** Run `task validate:all`. Expected: pass. Commit `feat(home-assistant): pass the Pocket ID discovery URL`, open the PR, wait for merge.
- [ ] **Step 6: Verify**

Run: `kubectl -n home exec deploy/home-assistant-v2 -c app -- printenv SECRET_OIDC_DISCOVERY_URL`
Expected: the discovery URL.

### Task 2: Client and integration

**Interfaces:**
- Produces: client `home-assistant`; integration `auth_oidc` 1.4.0 in `/config/custom_components`.

- [ ] **Step 1 (owner):** In Pocket ID create client `Home Assistant`: client ID `home-assistant`, the callback above, Public Client, PKCE, allowed groups `admins` and `users`.
- [ ] **Step 2 (owner):** In HACS install "OpenID Connect/SSO Authentication" 1.4.0. Do not add it under Devices & Services: configuration is YAML.
- [ ] **Step 3 (live, ask first):** `kubectl -n home exec deploy/home-assistant-v2 -c app -- grep '"version"' /config/custom_components/auth_oidc/manifest.json`
Expected: `1.4.0`.

### Task 3: Enable Pocket ID beside current logins (`home-assistant-config`)

**Files:**
- Modify: `configuration.yaml` (new top-level `auth_oidc`)
- Modify: `.github/workflows/validate-config.yml`

**Interfaces:**
- Consumes: `SECRET_OIDC_DISCOVERY_URL` (Task 1), the client and integration (Task 2).

- [ ] **Step 1: Add the config**

```yaml
auth_oidc:
  client_id: home-assistant
  discovery_url: !env_var SECRET_OIDC_DISCOVERY_URL
  display_name: Pocket ID
  roles:
    admin: admins
    user: users
  features:
    automatic_user_linking: true
    require_existing_user: true
```

`auth_providers` is not touched in this task.

- [ ] **Step 2: Open a draft PR and see CI fail**

Expected: "Config Validation" fails, because `custom_components` is gitignored and `auth_oidc` is not found. If it passes, check_config is not validating this key: say so in the PR.

- [ ] **Step 3:** In the workflow add `SECRET_OIDC_DISCOVERY_URL=https://id.example.com/.well-known/openid-configuration` to both stub lists and the step `env`, and before the validation step add:

```yaml
      - name: Install hass-oidc-auth for config validation
        run: |
          curl -fsSL -o /tmp/oidc.zip https://github.com/christiaangoossens/hass-oidc-auth/releases/download/v1.4.0/hass-oidc-auth.zip
          echo "b0d27b8128ccc9bdca9f0962fd5fa44c5c790c34fa6c01851b73a8ac4b43a0fb  /tmp/oidc.zip" | sha256sum -c -
          mkdir -p custom_components/auth_oidc
          unzip -q /tmp/oidc.zip -d custom_components/auth_oidc
```

- [ ] **Step 4:** Push. Expected: "Config Validation" passes. Mark the PR ready, note it changes authentication, wait for the owner to merge.
- [ ] **Step 5 (owner):** Each person opens `https://hass.<domain>`, chooses Pocket ID, and confirms they see their own dashboards and keep their admin or user rights. Repeat on their phone app with the code. A refused sign-in means the usernames differ.
- [ ] **Step 6:** Check the logs for `auth_oidc` errors and `Denied` or `Not linking` warnings. Expected: none unexplained.

### Task 4: Tablet account

- [ ] **Step 1 (owner):** Create a local Home Assistant user `tablet`: not an administrator, "local access only" on, random password kept in the password manager.
- [ ] **Step 2 (owner):** Sign the tablet out and in as `tablet` via the username and password form.
- [ ] **Step 3 (owner):** Restart the tablet. Expected: the kiosk dashboard loads with no prompt. Fix any missing view before Task 5.

### Task 5: Close the other routes (`home-assistant-config`)

**Files:**
- Modify: `configuration.yaml` (`homeassistant.auth_providers`, `auth_oidc.features`)

- [ ] **Step 1:** Remove the `trusted_networks` provider, keeping `- type: homeassistant`. Set `automatic_user_linking: false`; keep `require_existing_user: true`.
- [ ] **Step 2:** Open the PR, wait for CI and the owner's merge.
- [ ] **Step 3 (owner):** Signed in as the owner account, set every other person's password to a long random value that is not stored. Leave the owner and `tablet` accounts. Do not turn off "Allow person to login": it deletes the user.
- [ ] **Step 4 (owner):** For each user, review Profile → Security → refresh tokens and remove sessions they don't recognise. Keep long-lived access tokens.
- [ ] **Step 5 (owner):** A private window on the home network asks for a login. A Pocket ID user still signs in. EMHASS and other token-based callers show no 401s.
- [ ] **Step 6: Outage test (live, ask first)**

Run: `flux suspend helmrelease -n security pocket-id && kubectl -n security scale deploy/pocket-id --replicas=0`, then restart Home Assistant.
Expected: the owner account signs in at `/?skip_oidc_redirect=true`; the tablet still works.
Restore: `kubectl -n security scale deploy/pocket-id --replicas=1 && flux resume helmrelease -n security pocket-id`, and confirm the pod is Ready.

**Rollback for Task 3 or 5:** revert the merged PR in `home-assistant-config`; the merge restarts Home Assistant with the previous logins.
