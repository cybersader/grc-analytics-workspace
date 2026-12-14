---
title: Optional identity and offboarding
description: Flat group governance, synthetic lifecycle observations and a manual offboarding checklist.
aliases:
  - identity
tags:
  - identity
  - security
---

# Optional identity and offboarding

**Directory groups govern sign-in and some roles, not the whole free stack.** Point OIDC apps directly at your enterprise identity provider (or broker through Keycloak when unifying directory federation or flattening claims) while Metabase OSS queries LDAP directly, and keep local grants and active workloads in scope for access reviews and offboarding.

## Free-edition pattern

| Application | Sign-in and role pattern | What stays local (must reconcile manually) |
|---|---|---|
| Metabase OSS | Direct LDAP/LDAPS; maps directory group DNs to app groups on login (not continuously). | `All Users` defaults, unmapped groups, collection/DB permissions, local admins. |
| marimohub | Native OIDC (direct to an enterprise OIDC IdP or via Keycloak); maps allowed groups (including GUID group IDs) on login. Removes the need for the base stack's `signin` Caddy container. | Individual project grants/ownership and PATs (`proxy-header` mode has no group sync). |
| Windmill CE | Built-in OIDC login (direct or via Keycloak); **workspace roles assigned manually**. | Workspace roles/groups, admins, tokens, and jobs (CE lacks IdP group sync; 10-user SSO limit). |

Use flat groups (`grc-analytics-viewer`, `grc-analytics-editor`, `grc-analytics-admin`, `grc-windmill-author`). `grc-windmill-author` only records intended Windmill access for IGA governance; it grants nothing automatically in CE. No SCIM connector is included.

## Use your enterprise directory and identity provider

Point Metabase OSS at your **enterprise directory over LDAPS** (for example, Active Directory on port 636 with a trusted corporate CA and least-privilege read-only bind account). For OIDC apps (`marimohub` and `Windmill CE`), either connect **directly to your enterprise OIDC identity provider** (such as Microsoft Entra ID or Okta) or broker through Keycloak when unifying LDAP federation and group flattening (an LDAP-backed provider such as Authelia cannot broker upstream OIDC). The bundled OpenLDAP container is only a disposable test fixture ([Metabase LDAP](https://github.com/metabase/metabase/blob/v0.65.8.1/docs/people-and-groups/ldap.md), [Keycloak administration](https://www.keycloak.org/docs/latest/server_admin/index.html)).

Lab-verified enterprise protocol nuances (tested over real LDAPS 636, custom corporate CA, and dual-realm OIDC; **not tested against live AD, Entra ID, or Okta tenants**):

- **LDAPS and least-privilege bind:** Metabase OSS (via a custom JVM truststore) and Keycloak (`KC_TRUSTSTORE_PATHS`) both authenticate cleanly over LDAPS 636 with cleartext port 389 disabled and a read-only bind account that cannot read passwords or modify directory entries.
- **Nested groups:** Flat `memberOf=...` filters reject nested-group users (`401` in lab testing). Use flat analytics groups or, against real Active Directory, Microsoft's [matching-rule-in-chain](https://learn.microsoft.com/en-us/windows/win32/adsi/search-filter-syntax) filter (illustrative, untested against live AD):

```text
(&(objectCategory=person)(objectClass=user)(sAMAccountName={login})(!(userAccountControl:1.2.840.113556.1.4.803:=2))(memberOf:1.2.840.113556.1.4.1941:=CN=grc-analytics-access,OU=Groups,DC=example,DC=test))
```

- **Keycloak OIDC brokering requires `syncMode: FORCE`:** On both the identity provider and its group mappers, Keycloak's default `IMPORT` sync mode retained stale editor privileges after upstream group removal; switching to `FORCE` demoted the user on next login.
- **Enterprise OIDC claim quirks on `marimohub`:** GUID-formatted group IDs map cleanly to project roles, `MARIMOHUB_AUTH_OIDC_MEMBERSHIP_GROUP_PREFIXES` filters noisy 45-group tokens down to analytics groups, and group-overage tokens omitting the `groups` array (emitting `_claim_names.groups`) fail closed (`401`).
- **Notebook WebSocket origin fix (`marimohub 0.7.3` + `marimo 0.26.1`):** Upstream `marimohub 0.7.3` rewrites proxied WebSocket `Origin` headers to `http://<MARIMOHUB_COMPUTE_DOCKER_HOST>:<port>`, causing `marimo 0.26.1` to reject non-loopback host aliases like `169.254.1.3` with `403 Forbidden` even when notebook HTML loads `200 OK`. [stack/hub.Dockerfile](/stack/hub.Dockerfile) includes a fail-fast one-line patch removing that `Origin` overwrite so `marimo` validates the client's real `Origin` against `--allow-origins` (`MARIMOHUB_APP_BASE_URL`): verified `101 Switching Protocols` + `pong` on the allowed origin and `403 Forbidden` on a cross-site origin while keeping the private `pasta` namespace intact.

## Key synthetic lifecycle takeaways

Tested across Metabase OSS `0.65.8.1`, marimohub `0.7.3`, Windmill CE `1.896.0`/`1.905.0`, Keycloak `26.8.2`, and `oauth2-proxy 7.13.0` (short 60-300s test lifetimes; **open-WebSocket cutoff is now lab-verified; interactive browser UI remains unverified**):

- **Joiners & movers sync on fresh login** in Metabase and marimohub; Windmill roles and direct marimohub project grants never follow directory group removals automatically.
- **Disabling a directory account does not stop existing app credentials:** even after an external gateway denies traffic (~1 minute), existing app sessions, open notebook WebSockets, and hub/Windmill PATs continue working until explicitly revoked or expired.
- **Deactivating/suspending users locally cuts REST access quickly, but open WebSockets and running work survive:** suspending a `marimohub` user cut REST (`/api/v1/me`) to `403` immediately while an already-open kernel WebSocket kept answering `ping`/`pong` past 40s (beyond the 30s suspension cache) until the kernel session was explicitly force-stopped. Active Windmill jobs and established `casebook_reader` database connections likewise keep running until stopped, canceled, or terminated separately.
- **Do not unsuspend a departed hub account:** in the lab test, unsuspending a `marimohub` user revived their unexpired old session cookie and PAT even while directory login remained denied.

<details>
<summary>Measured lab cutoff timings (synthetic test)</summary>

One-instance lab measurements with short test timeouts (hub credential/group lifetime 300s, gateway expiry 300s / refresh 60s, Keycloak access token 60s, Metabase session 5m, Windmill session 300s) — **not guarantees or production SLAs**:

| Change | Observed cutoff or result |
|---|---|
| Joiner added to viewer group | Fresh hub and Metabase logins admitted within a 0.664s three-app sequence; Windmill still required manual workspace role assignment. |
| Editor/admin groups removed | Fresh logins demoted within 0.295s (and on next login when Keycloak brokering uses `syncMode: FORCE`; `IMPORT` left stale editor access). Old hub admin cookie survived until 296.197s and failed at 301.215s (5s polling). Windmill admin and direct hub manager grants survived. |
| Directory account disabled | External `oauth2-proxy` gate last succeeded at 52.735s, denied at 63.133s; app sessions, open notebook WebSocket (`pong` through 20s), and PATs still worked until local action or expiry. |
| Explicit local deactivation / suspension | Metabase deactivation + hub suspension denied REST at 0.416s; Windmill instance disable denied session at 5.954s and PAT at 16.885s (sampled cache remainders). **Already-open notebook WebSocket stayed connected (`pong` past 40s) until explicit kernel force-stop (`disconnected` immediately).** |
| Work already running | Notebook kernel, Windmill job, and open DB connection survived account changes until terminated separately. |
| Account reactivation | Hub unsuspension revived its unexpired cookie and PAT despite directory ineligibility; old Metabase/Windmill credentials stayed denied. |

</details>

## Offboarding checklist

- [ ] Remove directory eligibility/groups and revoke IdP/gateway sessions; confirm new sign-in fails.
- [ ] Deactivate the local Metabase account; verify old sessions fail and audit local groups/API keys.
- [ ] Suspend the marimohub account, remove direct project grants, revoke PATs, and **keep suspension enabled** (unsuspension can revive old credentials).
- [ ] Explicitly force-stop any running notebook kernels belonging to the user (local suspension cuts REST immediately but leaves already-open WebSockets connected until stopped or expired).
- [ ] Disable the Windmill account, remove manual workspace/admin grants, revoke tokens, cancel/reassign jobs, and review schedules.
- [ ] Terminate attributable personal DB sessions and rotate exposed personal/scoped secrets (do not delete shared pipeline/S3 identities when one analyst leaves).
- [ ] Reconcile directory groups against app users, project ACLs, Windmill roles, and active credentials before closing offboarding.

## Optional add-on and acceptance

The [Keycloak + directory add-on](/stack/identity/README.md) provides a separate Compose override (`compose.identity.yaml`, passwordless synthetic LDIF, realm import) with no added host ports. A fresh-clone run wired from those docs passed viewer/editor/admin logins, outsider rejection, editor→viewer demotion, and Windmill OIDC + manual roles. Keycloak dev H2 mode and OpenLDAP `1.5.0` are for evaluation only.

<details>
<summary>Upstream references</summary>

- [Metabase pinned LDAP setup](https://github.com/metabase/metabase/blob/v0.65.8.1/docs/people-and-groups/ldap.md)
- [marimohub pinned OIDC setup](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/setup/auth/oidc.md)
- [Windmill instance settings and edition limits](https://www.windmill.dev/docs/advanced/instance_settings)
- [Keycloak administration](https://www.keycloak.org/docs/latest/server_admin/index.html)
- [Authelia OIDC provider and relying-party limitation](https://www.authelia.com/configuration/identity-providers/openid-connect/provider/)
- [Okta group claims](https://developer.okta.com/docs/guides/customize-tokens-groups-claim/)

</details>
