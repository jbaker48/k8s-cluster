# Home Assistant sign-in with Pocket ID

Home Assistant uses the `hass-oidc-auth` integration (installed through HACS), configured in `jbaker48/home-assistant-config`. Design: `docs/superpowers/specs/2026-12-26-home-assistant-sso-design.md`.

## Add a person

New Home Assistant users are not created automatically.

1. Create the person in Pocket ID, in group `admins` or `users`.
2. In `configuration.yaml`, set `require_existing_user: false` and merge.
3. Have them sign in once. Their Home Assistant user is created with the role from their group.
4. Set `require_existing_user: true` again.

## Phone apps

The app shows a 6-digit code. Open `https://hass.<domain>/auth/oidc/device` in a browser, enter the code, sign in with Pocket ID and confirm.

## Pocket ID is down

Open `https://hass.<domain>/?skip_oidc_redirect=true` and sign in with the owner account's password.

## Integration missing

`custom_components` is not in Git. After a volume restore, check the integration is present and reinstall it through HACS if not. Password sign-in works without it.

## Upgrade

Upgrade the integration in HACS, and update the version and checksum in `home-assistant-config`'s `validate-config.yml` to match.

## Walltab

The walltab has its own login. Leave its account, password and sessions alone.
