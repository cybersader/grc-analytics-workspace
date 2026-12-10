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

**Directory groups can govern sign-in and some roles, not the whole free stack.** Use flat directory groups → Keycloak → native OIDC apps, with Metabase OSS reading LDAP directly. Keep local grants and live workloads in the access review. This is a generic synthetic example, not a description of an organization's deployment.

## Free-edition pattern

| Application | Sign-in and role pattern | What remains local |
|---|---|---|
| Metabase OSS | LDAP login; map directory group DNs to app groups. Membership refreshes at LDAP login, not continuously. | All Users permissions, unmapped memberships, collection/database permissions and local administrators. A gateway does not create a Metabase session. |
| marimohub | Native OIDC from Keycloak; allow and map the relevant groups. Groups are captured in the browser credential. | Individual project grants, ownership and personal access tokens (PATs). Proxy-header mode does not provide OIDC group mapping. |
| Windmill CE | Built-in Keycloak sign-in; assign workspace roles manually. | Workspace roles/groups, administrator grants, tokens and jobs. CE does not synchronize IdP groups; the tested edition limits SSO to 10 users. |

Use `grc-analytics-viewer`, `grc-analytics-editor`, `grc-analytics-admin` and `grc-windmill-author` as flat application groups. A group name conveys no permission until an app mapping/policy enforces it. The author group records intended Windmill access; it does not automatically grant a CE role.

**IGA:** an identity-governance system can approve, expire and certify these upstream memberships. Windmill's manual roles and direct hub grants escape group-only governance. Reconcile effective app permissions with the directory, including local administrators and non-human accounts. No SCIM connector is included.

**Your IdP:** Keycloak can broker Entra ID or Okta. Okta has no internal nested groups; AD imports can flatten nested membership. Prefer narrowly scoped, flat app groups and test missing/over-limit claims. Authelia is an alternative LDAP-backed gate/OIDC provider, but cannot broker an upstream OIDC provider such as Okta. These alternatives are not configured here.

## Use your enterprise directory

Use existing **Active Directory over LDAPS** for Metabase OSS (SSL, normally port 636, trusted CA, least-privilege bind), and Keycloak LDAP federation to AD for the OIDC apps. Alternatively, Keycloak can broker **Entra ID or Okta**, or an app can connect directly when its edition supports that provider; this does not add generic OIDC to Metabase OSS. The included OpenLDAP is a disposable test fixture, not an enterprise directory recommendation. [Metabase LDAP](https://github.com/metabase/metabase/blob/v0.65.8.1/docs/people-and-groups/ldap.md) and [Keycloak federation/brokering](https://www.keycloak.org/docs/latest/server_admin/index.html).

Illustrative AD Metabase user filter, replacing the group DN with your app-admission group: `(&(objectCategory=person)(objectClass=user)(sAMAccountName={login})(!(userAccountControl:1.2.840.113556.1.4.803:=2))(memberOf:1.2.840.113556.1.4.1941:=CN=grc-analytics-access,OU=Groups,DC=example,DC=test))`. Use `(memberOf=...)` for direct membership only; Microsoft's [matching-rule-in-chain](https://learn.microsoft.com/en-us/windows/win32/adsi/search-filter-syntax) follows nested DN memberships. This is a login eligibility filter, not automatic nested-group role mapping: configure/test app group grants separately. **Not lab-tested against real AD, Entra ID or Okta.**

## Measured synthetic observations

One-instance lab observations, **not guarantees, default settings or production SLAs**. Tested: Metabase OSS 0.65.8.1, marimohub 0.7.3, Windmill CE 1.896.0, Keycloak 26.8.2 and oauth2-proxy 7.13.0. Deliberately short test settings: hub credential/group lifetime 300 seconds, gateway expiry 300 seconds and refresh 60 seconds, Keycloak access token 60 seconds, Metabase session age 5 minutes, Windmill session age 300 seconds.

| Change | Observed cutoff or result |
|---|---|
| Joiner added to viewer group | Fresh hub and Metabase logins admitted within a combined three-app sign-in sequence of 0.664 seconds. Windmill still required manual workspace membership. |
| Editor/admin groups removed | Fresh hub/Metabase logins demoted within a combined 0.295-second sequence. An old hub admin cookie still worked at 296.197 seconds; first denial at 301.215 seconds (5-second sampling). Windmill admin and an individual hub manager grant survived. |
| Directory account disabled | Gateway last success at 52.735 seconds, first denial at 63.133 seconds. App sessions and hub/Windmill PATs still worked at 94.076 seconds. Gateway denial did not revoke app tokens. |
| Explicit local account actions | Metabase deactivation and hub suspension: first denial at 0.416 seconds after the action sequence began. Windmill instance disable: session first denied at 5.954 seconds, PAT at 16.885 seconds. These are sampled cache remainders, not maximum revocation times. |
| Work already running | Kernel, Windmill job and established shared-reader database connection survived account changes. Separate stop, cancel and targeted connection termination were required. |
| Account reactivation | Hub unsuspension revived its unexpired old cookie and PAT despite directory ineligibility. Metabase/Windmill old credentials remained denied in this test. |

The gateway measurement used a separately configured oauth2-proxy gate. The public add-on below does not install that gate. A successful administrative Keycloak logout was not established for the filtered-out imported subject. **Open-WebSocket cutoff and browser UI operation remain unverified**: the notebook upgrade attempt was rejected before an open socket existed. Kernel survival was measured separately. No raw logs, credentials or identifying infrastructure details are published.

## Offboarding checklist

- [ ] Remove directory eligibility and allowed groups; invalidate IdP and gateway sessions using supported controls. Verify new sign-in fails; do not assume all old app credentials stopped.
- [ ] Deactivate the local Metabase account after removing LDAP eligibility; test the old session. Review local/unmapped groups and API credentials.
- [ ] Suspend the hub account, remove individual grants as appropriate, and address PATs and browser credential lifetimes. Keep suspension in place: unsuspension can revive old credentials.
- [ ] Stop the person's notebook kernels separately. Confirm termination rather than relying on an account status or REST denial.
- [ ] Disable the Windmill instance account, remove manual workspace/admin grants and revoke personal credentials. Cancel or transfer running jobs and review schedules separately; schedule cutoff was not tested.
- [ ] Terminate attributable personal database sessions where required and rotate exposed credentials according to scope. Do not delete a shared database/S3 workload identity just because one person leaves.
- [ ] Reconcile directory membership, app users/groups, hub project ACLs, Windmill roles and workload-credential owners. Preserve needed work and evidence. Retest cookies, PATs, active workloads and open connections across every replica before declaring cutoff.

## Optional add-on and acceptance

[Keycloak + directory add-on](/stack/identity/README.md): stock pinned images, a realm import and passwordless synthetic directory seed. It adds no host ports and changes no default app authentication. You supply ingress, app mappings and credentials. A fresh-clone run of this public add-on, wired by following these docs, passed on new volumes: viewer/editor/admin roles in Metabase and notebooks, outsider rejected in both, editor→viewer demotion, and Windmill sign-in with manual roles. Leaver timings come from the earlier lab run.

Keycloak development mode/H2 and the old OpenLDAP fixture image are for disposable synthetic evaluation only. Production requires a supported directory, TLS, a production Keycloak database, backup/restore and independent lifecycle tests. Identity work does not resolve the existing notebook isolation gates or provide complete per-person audit.

## Upstream references

- [Metabase pinned LDAP setup](https://github.com/metabase/metabase/blob/v0.65.8.1/docs/people-and-groups/ldap.md)
- [marimohub pinned OIDC setup](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/setup/auth/oidc.md)
- [Windmill instance settings and edition limits](https://www.windmill.dev/docs/advanced/instance_settings)
- [Keycloak administration](https://www.keycloak.org/docs/latest/server_admin/index.html)
- [Authelia OIDC provider and relying-party limitation](https://www.authelia.com/configuration/identity-providers/openid-connect/provider/)
- [Okta group claims](https://developer.okta.com/docs/guides/customize-tokens-groups-claim/)
