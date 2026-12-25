# SSO with Pocket ID: design

Date: 2026-12-25. Status: awaiting approval.

## Intent

Sign in to apps with one passkey instead of per-app master passwords, and avoid adding secrets where possible. Include the Synology NAS.

## Goals

- One identity provider, Pocket ID, holding users and groups.
- Single sign-on for Grafana, the DSM web login and Prowlarr (the pilot for apps without OIDC).
- A login path that still works when the cluster or Pocket ID is down.

## Non-goals

- LDAP or any other directory service. DSM accounts stay local.
- SSO for SMB file shares, Plex, Home Assistant or MQTT.
- Exposing Pocket ID or any app to the internet.
- Changing how machine secrets work (Doppler and External Secrets). Removing the Postgres superuser password from app secrets is separate work.
- Rolling out to the other apps. That follows once the pilot works.

## Anti-goals

- Being locked out of the NAS or Grafana because the cluster is down. Backups depend on the NAS.
- Breaking app-to-app API calls.

## Approaches

| Approach | Trade-off |
|---|---|
| **Pocket ID and local DSM accounts (chosen)** | Each person is created twice. Nothing extra to run. |
| Pocket ID synced from Synology LDAP Server | One place to add people, but another service, and user management depends on the NAS. |
| Kanidm, lldap with Authelia, or Authentik | Provide LDAP, which is not needed, at the cost of more to run. |

## Design

### Pocket ID

- New `security` namespace, app at `kubernetes/apps/security/pocket-id/`, using app-template.
- One replica, `Recreate`, image pinned by digest, health check `/healthz`, port 1411.
- `https://id.${SECRET_DOMAIN}` on `envoy-internal` only.
- SQLite on a `miroir-replicated` PVC with the VolSync template. This avoids another database password.
- `APP_URL` set to the address above, `TRUST_PROXY` limited to the pod network.
- `ENCRYPTION_KEY` in Doppler, synced by an ExternalSecret. Keep it: the backup is unreadable without it.
- Groups: `admins` and `users`. Each person registers two passkeys where possible.

### Grafana

- Generic OAuth against Pocket ID, with `admins` mapped to Grafana Admin and everyone else to Viewer.
- Client ID and secret in Doppler.
- Local admin stays. Anonymous Viewer access is enabled today and stays as it is.

### DSM

Manual steps, recorded in `docs/runbooks/`:

- Create a Pocket ID client with the DSM HTTPS address as callback.
- Enable the OIDC SSO client in DSM, account type local.
- Create local accounts whose names match the Pocket ID usernames.
- Keep a local administrator that signs in with a password.

### Prowlarr

- An Envoy Gateway `SecurityPolicy` with OIDC on the Prowlarr HTTPRoute, client limited to `admins`.
- Client secret in Doppler, synced into `media` under the key `client-secret`.
- Turn off Prowlarr's own login once the gateway login works. Its API key stays.
- In-cluster callers use the Service directly and bypass the gateway, so they are unaffected. It also means any pod can reach the UI without a login.

## Prerequisites to check first

- DSM has an HTTPS hostname with a certificate browsers trust.
- The NAS, Envoy and Grafana can each resolve and reach `id.${SECRET_DOMAIN}`. This is the most likely thing to need extra work.

## Order

Each step is its own PR or manual step and is checked before the next.

1. Pocket ID, first admin user, confirmed VolSync snapshot.
2. Grafana.
3. DSM.
4. Prowlarr.

## Done when

- A passkey signs in to Grafana, DSM and Prowlarr.
- A user outside `admins` is refused by Prowlarr.
- With Pocket ID scaled to zero, the local admins for Grafana and DSM still work.
- Sonarr and Radarr still sync with Prowlarr.

## Left to the builder

Resource requests, probe timings, VolSync schedule and size, and exact Grafana role expression. If an outside client needs the Prowlarr API through the gateway, exempt that path from OIDC.

## Considered for later

[pocket-id-operator](https://github.com/aclerici38/pocket-id-operator) declares clients in Git and writes their secrets to Kubernetes, so none are copied into Doppler by hand. It is left out of the first round (three clients, one third-party controller fewer). Revisit before rolling out to more apps.
