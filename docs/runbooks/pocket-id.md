# Runbook: Pocket ID

Pocket ID is the single sign-on provider. It runs in the `security` namespace at
`https://id.<domain>`, on the internal gateway only. Users, groups and passkeys live in SQLite
files on the `pocket-id` PVC, which VolSync backs up every hour.

## First-time setup

1. Open `https://id.<domain>/signup/setup`. The page works only until the first account exists.
   (`/setup` is a different address and only takes you to the login page.)
2. Enter a username, email address and name, then sign up.
3. Choose **Add Passkey**. Then add a second passkey under **My Account**. An administrator has
   10 minutes after signing up to add a passkey without confirming an existing one. If that passes
   before the first passkey is added, use the recovery command below.
4. In the admin pages, create the user groups `admins` and `users`, and add your account to
   `admins`.

The `admins` group is what apps check. It does not make someone a Pocket ID administrator;
that is a separate setting on the user. The account created at `/signup/setup` is already an administrator.

## Create a user

Each person needs a username, an email address, a group and two passkeys. Where an app keeps
its own local accounts (DSM), use the same username there.

1. In **Administration → Users**, add the user with a username and email address.
2. Add the user to `admins` or `users`.
3. Open the user's **⋯** menu, choose **Login Code**, pick a short lifetime and send the code
   or link to that person only. Anyone who has it can sign in as them.
4. They sign in with it, choose **Add Passkey**, then add a second passkey under
   **My Account** (another device, password manager or hardware key).

## Recovery: no working passkey

An administrator who can still sign in can issue a **Login Code** as above. If nobody can, run:

```bash
kubectl -n security exec deploy/pocket-id -- /app/pocket-id one-time-access-token <username>
```

The command prints a link that signs that user in once within one hour. It accepts a username
or an email address. Open the link, then add a new passkey and remove the lost one.

After a sign-in with a login code (from this command or from another administrator), an
administrator has 10 minutes to add a passkey without confirming an existing one. If the time
runs out, run the command again and use the new link.

The image has no shell, so run the binary directly as above.

## Immich login

1. In Pocket ID, add an OIDC client with client ID `immich`, restricted to the
   `users` group, with these callback URLs:
   - `https://immich.<domain>/auth/login`
   - `https://immich.<domain>/user-settings`
   - `app.immich:///oauth-callback`
2. Put its client secret in Doppler as `OIDC_IMMICH_CLIENT_SECRET`.
3. Give your Immich account the same email address as your Pocket ID user.

Auto register is off. Before another person can sign in, create their Immich
account with their Pocket ID email. Password login stays enabled as a fallback.

## Grafana login

1. In Pocket ID, add an OIDC client with client ID `grafana`, callback URL
   `https://grafana.<domain>/login/generic_oauth` and PKCE on.
2. Put its client secret in Doppler as `OIDC_GRAFANA_CLIENT_SECRET`.

Every user needs an email address. Members of `admins` become Grafana server admins,
everyone else is a Viewer. The local admin password login stays enabled; if its email
matches a Pocket ID user and SSO fails with "user already exists", change the local
admin's email in Grafana.

## Frigate login

Frigate has no SSO of its own, so Envoy signs users in before passing them to it.

1. In Pocket ID, add an OIDC client with client ID `frigate`, callback URL
   `https://frigate.<domain>/oauth2/callback`, restricted to the `admins` group.
2. Put its client secret in Doppler as `OIDC_FRIGATE_CLIENT_SECRET`.

Everyone who gets through is a Frigate admin. Home Assistant and Gatus connect
inside the cluster and do not sign in. Until the secret exists, the web address
returns an error instead of opening.

## In-cluster DNS

Nodes use public DNS, so pods cannot resolve internal hostnames. CoreDNS rewrites
`id.<domain>` to the `envoy-internal` Service so apps can reach Pocket ID
(`kubernetes/apps/kube-system/coredns/app/helm-values.yaml`).

If `pocket-id` moves to `envoy-external`, remove the rewrite in the same PR. Left in
place, pods keep calling a gateway that no longer serves the hostname.

## Backup and restore

The backup is only usable together with `POCKET_ID_ENCRYPTION_KEY` (Doppler project
`k3s-cluster`, config `prd`). Pocket ID encrypts its token signing keys with it. Keep a copy
of the key outside the cluster, and do not change it in Doppler: a changed key stops
Pocket ID from reading the existing database.

- Snapshot now: `task volsync:snapshot NS=security APP=pocket-id`
- Restore, which overwrites the current data:
  `task volsync:restore NS=security APP=pocket-id PREVIOUS=<n>`
