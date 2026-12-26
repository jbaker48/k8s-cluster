# Home Assistant sign-in with Pocket ID: design

Date: 2026-12-26. Status: approved.

Extends `2026-12-25-sso-pocket-id-design.md` and replaces its non-goal for Home Assistant.

## Intent

Centralise logins: Pocket ID is how people sign in. Home Assistant is next.

## Goals

- People sign in to Home Assistant with their Pocket ID passkey.
- Existing users keep their dashboards, settings and rights.
- The passwordless `trusted_networks` login is removed.

## Non-goals

- Other apps. They follow separately.
- A login gate at the gateway in front of Home Assistant.
- Changing long-lived access tokens used by other software.

## Anti-goals

- Locking everyone out when Pocket ID or the integration is broken.
- Creating duplicate users for people who already exist.

## Exceptions to central login

- One local Home Assistant owner account with a password, for emergencies.
- One local, non-admin account for the wall tablet, signed in once and left signed in.

## Approaches

| Approach | Trade-off |
|---|---|
| **`hass-oidc-auth` plus one emergency password account (chosen)** | One password to keep. |
| Pocket ID only | A broken Pocket ID or integration blocks sign-in until the config is changed and HA restarted. |
| Pocket ID added alongside current logins | Does not centralise: the passwordless login stays. |

## Design

- Install `hass-oidc-auth` 1.4.0 through HACS (manual step).
- Pocket ID client `home-assistant`: public client with PKCE, so no new secret. Callback `https://hass.<domain>/auth/oidc/callback`.
- Configure `auth_oidc` in YAML in `home-assistant-config` (branch `ha-v2-config`). The discovery URL comes from an environment variable set in this repo's HelmRelease.
- Roles: `admins` are administrators, `users` are users. Anyone in neither group is refused. Roles apply only when a user is first created.
- Turn on `automatic_user_linking` and `require_existing_user` so each Pocket ID user attaches to the Home Assistant user with the same username. Turn linking off once everyone has signed in; it ignores Home Assistant multi-factor checks. A new person is added by turning `require_existing_user` off.
- After linking, set everyone's local password, except the two exception accounts, to a long random value. This keeps the user and closes the password route.
- Phone apps sign in with a 6-digit code approved in a browser.

## Order

1. Check the prerequisites.
2. Create the client, install the integration, add the config with the current logins still in place.
3. Each person signs in through Pocket ID. Confirm they land on their existing user.
4. Create the tablet account and sign the tablet in.
5. Remove `trusted_networks`, turn linking off, randomise the other passwords.
6. Review each user's active sessions and sign out stale ones.

## Prerequisites to check

- The emergency owner account exists and its password works.
- Each person's Home Assistant username matches their Pocket ID username.
- Home Assistant can reach Pocket ID.
- Everyone reaches Home Assistant at `https://hass.<domain>`, including from phone apps.
- Whether anything besides people relies on `trusted_networks`.

## Done when

- Each person signs in with a passkey on a browser and a phone and sees their own dashboards.
- Opening Home Assistant from the local network in a private window asks for a login.
- With Pocket ID scaled to zero, the emergency account signs in.
- The tablet still shows its dashboard after a restart.
- EMHASS and other token-based callers still work.
