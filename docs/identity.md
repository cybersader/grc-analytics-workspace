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

**Directory groups govern sign-in and some roles, not the whole free stack.** Wire flat groups through Keycloak to OIDC apps while Metabase OSS queries LDAP directly, and keep local grants and active workloads in scope for access reviews and offboarding.

## Free-edition pattern

| Application | Sign-in and role pattern | What stays local (must reconcile manually) |
|---|---|---|
| Metabase OSS | Direct LDAP; maps directory group DNs to app groups on login (not continuously). | `All Users` defaults, unmapped groups, collection/DB permissions, local admins. |
| marimohub | Native OIDC via Keycloak; maps allowed groups on login. | Individual project grants/ownership and PATs (`proxy-header` mode has no group sync). |
| Windmill CE | Built-in Keycloak OIDC login; **workspace roles assigned manually**. | Workspace roles/groups, admins, tokens, and jobs (CE lacks IdP group sync; 10-user SSO limit). |

Use flat groups (`grc-analytics-viewer`, `grc-analytics-editor`, `grc-analytics-admin`, `grc-windmill-author`). `grc-windmill-author` only records intended Windmill access for IGA governance; it grants nothing automatically in CE. No SCIM connector is included.

## Use your enterprise directory

Point Metabase OSS at **Active Directory over LDAPS** (port 636, trusted CA, least-privilege bind) and use Keycloak LDAP federation to AD for OIDC apps. Alternatively, broker **Entra ID or Okta** through Keycloak (flattening nested groups into narrowly scoped app groups; Authelia is an LDAP-backed alternative but cannot broker upstream OIDC). The bundled OpenLDAP container is only a disposable test fixture ([Metabase LDAP](https://github.com/metabase/metabase/blob/v0.65.8.1/docs/people-and-groups/ldap.md), [Keycloak administration](https://www.keycloak.org/docs/latest/server_admin/index.html)).

Illustrative Active Directory Metabase user filter (nested-group eligible via [Microsoft matching-rule-in-chain](https://learn.microsoft.com/en-us/windows/win32/adsi/search-filter-syntax); **not lab-tested against real AD, Entra ID, or Okta**):

```text
(&(objectCategory=person)(objectClass=user)(sAMAccountName={login})(!(userAccountControl:1.2.840.113556.1.4.803:=2))(memberOf:1.2.840.113556.1.4.1941:=CN=grc-analytics-access,OU=Groups,DC=example,DC=test))
```

## Key synthetic lifecycle takeaways

Tested across Metabase OSS `0.65.8.1`, marimohub `0.7.3`, Windmill CE `1.896.0`, Keycloak `26.8.2`, and `oauth2-proxy 7.13.0` (short 60-300s test lifetimes; **open-WebSocket cutoff and browser UI remain unverified**):

- **Joiners & movers sync on fresh login** in Metabase and marimohub; Windmill roles and direct marimohub project grants never follow directory group removals automatically.
- **Disabling a directory account does not stop existing app credentials:** even after an external gateway denies traffic (~1 minute), existing app sessions and hub/Windmill PATs continue working until explicitly revoked or expired.
- **Deactivating/suspending users locally cuts REST access quickly, but running work survives:** active notebook kernels, Windmill jobs, and established `casebook_reader` database connections keep running until stopped, canceled, or terminated separately.
- **Do not unsuspend a departed hub account:** in the lab test, unsuspending a `marimohub` user revived their unexpired old session cookie and PAT even while directory login remained denied.

<details>
<summary>Measured lab cutoff timings (synthetic test)</summary>

One-instance lab measurements with short test timeouts (hub credential/group lifetime 300s, gateway expiry 300s / refresh 60s, Keycloak access token 60s, Metabase session 5m, Windmill session 300s) — **not guarantees or production SLAs**:

| Change | Observed cutoff or result |
|---|---|
| Joiner added to viewer group | Fresh hub and Metabase logins admitted within a 0.664s three-app sequence; Windmill still required manual workspace role assignment. |
| Editor/admin groups removed | Fresh logins demoted within 0.295s; old hub admin cookie survived until 296.197s and failed at 301.215s (5s polling). Windmill admin and direct hub manager grants survived. |
| Directory account disabled | External `oauth2-proxy` gate last succeeded at 52.735s, denied at 63.133s; app sessions and PATs still worked at 94.076s. |
| Explicit local deactivation / suspension | Metabase deactivation + hub suspension denied at 0.416s; Windmill instance disable denied session at 5.954s and PAT at 16.885s (sampled cache remainders). |
| Work already running | Notebook kernel, Windmill job, and open DB connection survived account changes until terminated separately. |
| Account reactivation | Hub unsuspension revived its unexpired cookie and PAT despite directory ineligibility; old Metabase/Windmill credentials stayed denied. |

</details>

## Offboarding checklist

- [ ] Remove directory eligibility/groups and revoke IdP/gateway sessions; confirm new sign-in fails.
- [ ] Deactivate the local Metabase account; verify old sessions fail and audit local groups/API keys.
- [ ] Suspend the marimohub account, remove direct project grants, revoke PATs, and **keep suspension enabled** (unsuspension can revive old credentials).
- [ ] Explicitly stop any running notebook kernels belonging to the user.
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
