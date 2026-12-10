---
title: Optional Keycloak and directory add-on
description: Stock-image Keycloak and OpenLDAP evaluation override, plus Active Directory, Entra ID and Okta integration guidance.
tags:
  - identity
  - setup
---

# Optional Keycloak + directory example

A lab-tested Compose override (`compose.identity.yaml`) adding stock Keycloak and a disposable OpenLDAP fixture with no added host ports. A fresh-clone run wired from these docs passed viewer/editor/admin role logins, outsider rejection, editor→viewer demotion, and Windmill OIDC + manual roles. Default base logins remain unchanged until you wire ingress and apps. See the [identity and offboarding guide](/docs/identity.md) for measured leaver cutoffs and caveats.

**Evaluation only:** OpenLDAP `1.5.0` and Keycloak `start-dev` (H2) are disposable test fixtures, not production components; their vulnerability scan findings do not apply when wired to an enterprise directory.

## Use your enterprise directory and identity provider

Point Metabase OSS at your **enterprise directory over LDAPS** (for example, Active Directory on port 636 with a trusted corporate CA and least-privilege read-only bind account). For OIDC apps (`marimohub` and `Windmill CE`), either connect **directly to your enterprise OIDC identity provider** (such as Microsoft Entra ID or Okta) or broker through Keycloak with **`syncMode: FORCE`** on both the upstream provider and group mappers (Keycloak's default `IMPORT` mode leaves stale group memberships after upstream removal). See [identity and offboarding](/docs/identity.md) for verified LDAPS, custom-CA, OIDC claim-quirk, and `marimohub 0.7.3` WebSocket origin (`MARIMOHUB_COMPUTE_DOCKER_HOST=127.0.0.1`) details. [Metabase LDAP docs](https://github.com/metabase/metabase/blob/v0.65.8.1/docs/people-and-groups/ldap.md), [Keycloak docs](https://www.keycloak.org/docs/latest/server_admin/index.html).

Illustrative AD Metabase user filter (uses [Microsoft matching-rule-in-chain](https://learn.microsoft.com/en-us/windows/win32/adsi/search-filter-syntax) for nested groups; **not lab-tested against real AD, Entra ID, or Okta**):

```text
(&(objectCategory=person)(objectClass=user)(sAMAccountName={login})(!(userAccountControl:1.2.840.113556.1.4.803:=2))(memberOf:1.2.840.113556.1.4.1941:=CN=grc-analytics-access,OU=Groups,DC=example,DC=test))
```

## Wire the apps explicitly

1. **Ingress:** Connect only your trusted HTTPS reverse proxy to the identity network and route `${IDENTITY_URL}/realms/analytics` with valid TLS; strip/overwrite forwarded headers and block direct backend access.
2. **Metabase:** Join the identity network in your override; configure LDAP (`MB_LDAP_ENABLED=true`, host `directory`, `cn=admin,dc=example,dc=test` bind in this fixture, bases `ou=people,dc=example,dc=test` and `ou=groups,dc=example,dc=test`, group sync on). Use a group-gated filter (`directory-membership.ldif` aligns the stock `memberOf` overlay with `groupOfNames`/`member`):

   ```text
   (&(objectClass=inetOrgPerson)(employeeType=active)(|(uid={login})(mail={login}))(|(memberOf=cn=grc-analytics-viewer,ou=groups,dc=example,dc=test)(memberOf=cn=grc-analytics-editor,ou=groups,dc=example,dc=test)(memberOf=cn=grc-analytics-admin,ou=groups,dc=example,dc=test)))
   ```

   Map the three analytics group DNs to Metabase groups in the Admin UI and minimize `All Users` permissions.
3. **marimohub:** Switch to native `oidc` (`hub` client, `${IDENTITY_HUB_URL}/api/auth/callback`, group claim `/groups`, super-admin `grc-analytics-admin`, prefix `grc-`, clear static super-admins). **On a running stack, stop and remove the old `signin` container before recreating `marimohub`** because it shares the hub's network namespace; keep all volumes.
4. **Windmill:** Mount a private (`0600`, container-readable) `oauth.json` at `/usr/src/app/oauth.json` in `windmill-server` ([Windmill OAuth docs](https://www.windmill.dev/docs/misc/setup_oauth/)); assign workspace roles manually (`grc-windmill-author` is not auto-mapped in CE):

   ```json
   {"keycloak": {"id": "windmill", "secret": "<client secret>", "org": "https://<identity origin>/realms/analytics", "pkce": true,
     "allowed_domains": ["example.test"],
     "login_config": {"auth_url": "https://<identity origin>/realms/analytics/protocol/openid-connect/auth",
       "token_url": "https://<identity origin>/realms/analytics/protocol/openid-connect/token",
       "userinfo_url": "https://<identity origin>/realms/analytics/protocol/openid-connect/userinfo",
       "scopes": ["openid", "email", "profile"]}}}
   ```
5. **Optional admission gate:** Keycloak is not a forward-auth proxy; add a separate gate (such as `oauth2-proxy`) if you want a group-gated edge in front of Metabase/Windmill APIs and pages.

After wiring, run the [offboarding checklist](/docs/identity.md#offboarding-checklist) and test outsider denial, demotion, revocation, running kernels/jobs, and WebSockets through your real ingress.

<details>
<summary>Disposable test fixture setup (Keycloak + OpenLDAP variables and commands)</summary>

Using the dedicated rootless engine from [setup](/stack/README.md), add these to your `0600` `stack/.env`:

| Variable | Value you supply |
|---|---|
| `IDENTITY_ADMIN_PASSWORD` | Unique Keycloak bootstrap password |
| `IDENTITY_LDAP_PASSWORD` | Unique directory administrator password |
| `IDENTITY_LDAP_CONFIG_PASSWORD` | Separate directory configuration password |
| `IDENTITY_HUB_SECRET` | Unique confidential `hub` client secret |
| `IDENTITY_WINDMILL_SECRET` | Separate confidential `windmill` client secret |
| `IDENTITY_URL` | Your HTTPS identity origin (no trailing slash) |
| `IDENTITY_HUB_URL` | Your HTTPS notebook origin (no trailing slash) |
| `IDENTITY_WINDMILL_URL` | Your HTTPS Windmill origin (no trailing slash) |

Make `directory-membership.ldif`, `directory.ldif`, and `realm.json` container-readable, validate config merging with `docker compose --env-file stack/.env -f stack/compose.yaml -f stack/identity/compose.identity.yaml config --quiet`, and start with `up -d directory keycloak`. Because `directory.ldif` seeds no user passwords, set test passwords interactively via `exec directory ldappasswd -W -S` binding as `cn=admin,dc=example,dc=test`. Bootstrap LDIF and `realm.json` import run only on empty volumes. To stop only the identity containers later, run `stop keycloak directory` (not merged `down`, which stops the base stack).

</details>
