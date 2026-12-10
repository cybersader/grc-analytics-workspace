---
title: Optional Keycloak and directory add-on
description: Stock-image Keycloak and OpenLDAP evaluation override, plus Active Directory, Entra ID and Okta integration guidance.
tags:
  - identity
  - setup
---

# Optional Keycloak + directory example

**A lab-tested identity pattern, not a turnkey SSO deployment.** This public adaptation passed a fresh-clone run wired from these docs (roles, outsider rejection, demotion, Windmill sign-in). It adds stock Keycloak and a disposable OpenLDAP fixture without changing `../compose.yaml`, app authentication, app data or host ports. See the [identity guide and offboarding checklist](/docs/identity.md) for measured results and limits.

## Included and deliberately absent

- `compose.identity.yaml`: isolated identity network and named volumes, resource bounds, pinned stock images. No custom image or script.
- `realm.json`: read-only LDAP federation, active-account filter, flat group claim and confidential hub/Windmill clients. Keycloak resolves environment placeholders natively. Password grants are disabled.
- `directory-membership.ldif`: configures the pinned fixture's existing `memberOf` overlay before the seed loads, so the native LDAP login filter can enforce group eligibility.
- `directory.ldif`: four fictional accounts and four flat groups under `example.test`. **No user passwords are seeded**, so accounts cannot password-authenticate until an administrator assigns passwords.

No gateway, certificates, app provisioning, host-specific network configuration or lifecycle automation is bundled. The base quickstart does not enable this add-on. Starting these services alone does **not** change who can access the existing apps.

## Use your enterprise directory

The OpenLDAP container is a **disposable test fixture, not a production component**; its scan findings do not apply to an enterprise deployment using its own directory. Point Metabase OSS at **Active Directory over LDAPS** (SSL, normally port 636, trusted CA and least-privilege bind); use Keycloak LDAP federation to AD for the OIDC apps. For **Entra ID or Okta**, use Keycloak identity brokering or direct app OIDC where that app/edition supports it, not a blanket OIDC claim for Metabase OSS. See [Keycloak administration](https://www.keycloak.org/docs/latest/server_admin/index.html).

Illustrative Metabase AD user filter (replace the admission-group DN): `(&(objectCategory=person)(objectClass=user)(sAMAccountName={login})(!(userAccountControl:1.2.840.113556.1.4.803:=2))(memberOf:1.2.840.113556.1.4.1941:=CN=grc-analytics-access,OU=Groups,DC=example,DC=test))`. Ordinary `(memberOf=...)` checks direct membership; [Microsoft's matching-rule-in-chain](https://learn.microsoft.com/en-us/windows/win32/adsi/search-filter-syntax) follows nested memberships. [Metabase substitutes `{login}`](https://github.com/metabase/metabase/blob/v0.65.8.1/docs/people-and-groups/ldap.md). This only gates login: configure and test group-to-role mapping separately. **Not lab-tested against real AD, Entra ID or Okta.**

## Prepare a disposable evaluation

Use the existing dedicated rootless engine and base environment described in [setup](/stack/README.md). Add these values to your ignored `stack/.env` (mode 0600), without sharing the file:

| Variable | Value you supply |
|---|---|
| `IDENTITY_ADMIN_PASSWORD` | Unique Keycloak bootstrap password |
| `IDENTITY_LDAP_PASSWORD` | Unique directory administrator password |
| `IDENTITY_LDAP_CONFIG_PASSWORD` | Separate directory configuration password |
| `IDENTITY_HUB_SECRET` | Unique confidential hub client secret |
| `IDENTITY_WINDMILL_SECRET` | Separate confidential Windmill client secret |
| `IDENTITY_URL` | Your HTTPS identity origin, no trailing slash |
| `IDENTITY_HUB_URL` | Your HTTPS notebook origin, no trailing slash |
| `IDENTITY_WINDMILL_URL` | Your HTTPS Windmill origin, no trailing slash |

The three origins are adopter choices, not provided endpoints. Make mounted `directory-membership.ldif`, `directory.ldif` and `realm.json` readable by the containers. Parse the merge without printing resolved secrets or starting services, from the repository root:

```sh
docker compose --env-file stack/.env -f stack/compose.yaml -f stack/identity/compose.identity.yaml config --quiet
```

After configuring your ingress, use the same arguments with `up -d directory keycloak` instead of `config --quiet`. No setup helper is required. Use the directory image's interactive `ldappasswd` utility (`-W -S`) through Compose `exec directory` to assign each synthetic user an independent password; bind as `cn=admin,dc=example,dc=test` and select the user's DN from the seed. Do not place passwords on a command line or in tracked LDIF.

Bootstrap LDIF and realm import apply only to empty stores; import skips an existing realm. Editing files or environment variables does not migrate persisted accounts, rotate existing credentials or change an already imported client secret. Use supported administration tools. Back up anything needed; do not remove volumes as an upgrade procedure.

## Wire the apps explicitly

1. **Ingress:** connect only your trusted reverse proxy to the identity network and route the chosen HTTPS identity origin to Keycloak's HTTP listener. Ensure browsers and apps can resolve/reach the same issuer, `${IDENTITY_URL}/realms/analytics`, with valid TLS. Overwrite forwarded headers; never allow untrusted direct backend access. The identity network is internal; an upstream IdP broker needs separately reviewed outbound connectivity.
2. **Metabase:** connect it to the identity network in your own override. Set `MB_LDAP_ENABLED=true`, host `directory`, security `none` for this isolated fixture only, bind DN `cn=admin,dc=example,dc=test`, private bind password, user base `ou=people,dc=example,dc=test`, group base `ou=groups,dc=example,dc=test`, and group sync enabled. User filter: `(&(objectClass=inetOrgPerson)(employeeType=active)(|(uid={login})(mail={login}))(|(memberOf=cn=grc-analytics-viewer,ou=groups,dc=example,dc=test)(memberOf=cn=grc-analytics-editor,ou=groups,dc=example,dc=test)(memberOf=cn=grc-analytics-admin,ou=groups,dc=example,dc=test)))`. The `directory-membership.ldif` bootstrap aligns the stock directory's existing `memberOf` overlay with the seed's `groupOfNames`/`member` schema. The user filter enforces group eligibility at login; the mappings separately grant app permissions. Verify equivalent membership semantics in your own directory. In the admin UI, map the three analytics group DNs to app groups and set their collection/database permissions; minimize All Users access. Metabase retains its own login.
3. **marimohub:** use native `oidc`, client `hub`, the matching secret and callback `${IDENTITY_HUB_URL}/api/auth/callback`. Set group claim `/groups`; allowed groups are the three analytics groups, super-admin group `grc-analytics-admin`, default viewer/editor groups their matching names, membership prefix `grc-`. Clear any unintended static super-admin list. Trust directory email only if its administration is trusted. Replacing the default Caddy/proxy-header path requires your own ingress configuration, not just the auth-backend variable. On a running stack, stop and remove the old `signin` container before recreating the hub, because it shares the hub's network namespace; keep all volumes.
4. **Windmill:** configure its supported Keycloak provider with client `windmill`, the matching secret and callback `${IDENTITY_WINDMILL_URL}/user/login_callback/keycloak`. Assign workspace roles manually; the author group is not a CE role mapper. See [upstream OAuth setup](https://www.windmill.dev/docs/misc/setup_oauth/). The tested shape, as `oauth.json` mounted read-only at `/usr/src/app/oauth.json` in the Windmill server (keep the real file private, mode 0600 to you, readable by the container):

   ```json
   {"keycloak": {"id": "windmill", "secret": "<client secret>", "org": "https://<identity origin>/realms/analytics", "pkce": true,
     "allowed_domains": ["example.test"],
     "login_config": {"auth_url": "https://<identity origin>/realms/analytics/protocol/openid-connect/auth",
       "token_url": "https://<identity origin>/realms/analytics/protocol/openid-connect/token",
       "userinfo_url": "https://<identity origin>/realms/analytics/protocol/openid-connect/userinfo",
       "scopes": ["openid", "email", "profile"]}}}
   ```
5. **Optional admission gate:** Keycloak is not a forward-auth endpoint. For a group-restricted gate in front of Metabase/Windmill, configure a stock gateway such as oauth2-proxy separately. Protect APIs as well as pages, prevent direct backend bypass and retain native app login. The guide's gateway timings do not describe this add-on alone.

Test an allowed user, an outsider, group removal, upstream disable, every old app cookie/PAT, individual grants, running kernels/jobs and open WebSockets. Repeat the [offboarding checklist](/docs/identity.md#offboarding-checklist) and confirm the same issuer/callback behavior through your real ingress before sharing access.

## Limits and ownership

OpenLDAP 1.5.0 is an old disposable fixture image, **not a production directory recommendation**. Plain LDAP and an administrator bind are acceptable only inside this synthetic example; replace them with TLS and least-privilege binds for adoption. Keycloak `start-dev` with H2 is not production. Use its supported production mode/database, secure proxy configuration and backups.

This ships no new maintenance script, custom image, SCIM connector or schedule. You own the app mappings, secret rotation, proxy/TLS configuration, image updates and acceptance tests. Existing kernel PID/no-new-privileges gates still apply. To stop only this add-on, use the same Compose arguments with `stop keycloak directory`; do not use merged `down` unless you intend to stop the base stack too.
