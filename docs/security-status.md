---
title: Security status and adoption checklist
description: 60-second trust boundary, Compose vs. Kubernetes safeguards and open gates, and workspace secret map before shared or sensitive use.
aliases:
  - security-status
tags:
  - security
  - checklist
---

# Security status and adoption checklist

**Reference deployment blueprint.** Plain Compose and `k8s/` start empty for real GRC data. Before granting access to others, know **who can run code** and **which access tier** applies.

## The real trust boundary (60-second summary)

1. **Notebook editors (`marimohub`)** run arbitrary Python with `analyst_sandbox_writer` / `casebook_reader` database access (no access to SeaweedFS, Windmill, or app databases). On Compose, kernels can reach peer kernels; on Kubernetes, `kernels-default-deny` blocks peer-kernel traffic when your CNI enforces `NetworkPolicy`.
2. **Windmill authors** control the entire data plane on **both** Compose and Kubernetes: job sandboxing (`nsjail`) is disabled, and the worker holds the `windmill` DB login, S3 keys (`lake` bucket), `lake_writer`/`casebook_publisher` secrets, and outbound egress. Keep Windmill authoring strictly administrator-only.
3. **Host socket boundary:** On single-VM Compose, compromising `marimohub` compromises the dedicated rootless engine socket on that VM. **Kubernetes removes the engine socket completely** (native kernel Pods in `grc-kernels`).
4. **Access contract (same on both paths):** Never expose PostgreSQL (`5432`) or SeaweedFS (`8333`). Use **operator-only** access for private evaluation (`127.0.0.1` or `kubectl port-forward`), **HTTPS + individual named identities** before sharing internally with a team, and **corporate edge SSO + MFA + WAF** for any external access.

## Trust zones and open gates (Compose vs. Kubernetes)

| Zone / control | Single-VM Compose (`stack/`) | Kubernetes (`k8s/`) |
|---|---|---|
| **External edge** | Loopback-only (`127.0.0.1`) by default; optional [compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) requires explicit `INGRESS_BIND_IP` and TLS certs. | Workloads deploy **without** Ingress first; claim Metabase & Windmill over `port-forward`, then apply [ingress-traefik.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/ingress-traefik.yaml) (or NGINX/Gateway API). |
| **Web apps & sign-in** | `marimohub` binds loopback behind Caddy `signin` (1 operator login until named users or OIDC); Metabase public sharing & embedding off. | Same loopback + Caddy starter behind `Service/marimohub`, with atomic [OIDC cutover steps](/k8s/README.md#switching-marimohub-to-corporate-oidc); `automountServiceAccountToken: false` everywhere except `marimohub` projected token. |
| **PostgreSQL & SeaweedFS** | Separate DBs/roles (`init.sql`), `pg_hba.conf` blocks off-container `postgres` superuser logins and restricts kernel subnet to `reporting`; SeaweedFS on internal `lake` network only. | Restricted PSS (`runAsNonRoot`, `drop: [ALL]`), `pg_hba.conf` blocks off-pod `postgres` superuser logins, `NetworkPolicy` limits Postgres ingress to Metabase/Windmill/`grc-kernels` and SeaweedFS (`8333` only) strictly to `windmill-worker`. |
| **Notebook kernels** | Ephemeral containers on `internal: true` bridge (`stack/containers.conf` sets `pids_limit = 256` and drops caps). **Open:** verify live kernel `pids.max` and `NoNewPrivs` on your host; peer kernels can reach each other. | Ephemeral Pods in `grc-kernels` (Restricted PSS, `allowPrivilegeEscalation: false`, `grc-kernels-quota`, zero SA token, `NetworkPolicy` egress limited to cluster DNS + `postgres:5432`). **Open:** verify CNI policy enforcement on your real cluster. |
| **Target-env gates before production** | Verify live kernel cgroups/caps, clean-VM reboot recovery, coordinated restore on a blank VM, HTTPS/WAF edge, and corporate IdP offboarding. | Verify real CSI `Filesystem` + `fsGroup` + SELinux cross-node reattach, CRI-O policies, corporate CA/proxy cold-cache jobs, and corporate IdP offboarding (active WebSockets survive suspension — see [identity](/docs/identity.md)). |

Rootless containers and Pod Security Standards reduce blast radius, but neither is equivalent to separate VMs. Current pinned upstream images still carry package findings and only SeaweedFS is Cosign-verified ([enterprise operations](/docs/operations.md)); apply your organization's registry scanning, vulnerability-exception, and audit policies.

## The 13 workspace secrets in 3 buckets

| Bucket | Keys (`stack/.env` or `grc-secrets`) | Handling rule |
|---|---|---|
| **Auto-wired app plumbing** | `POSTGRES_PASSWORD`, `MB_DB_PASSWORD`, `WINDMILL_PASSWORD` *(DB password only, not the Windmill UI login)*, `MARIMOHUB_AUTH_SESSION_SECRET`, `HUB_ADMIN_HASH` | Consumed automatically by manifests. Rotate DB passwords via `ALTER ROLE` before restarting pods (`init.sql` runs only on an empty disk). |
| **Data-plane roles pasted into UIs** | `READER_PASSWORD` (`casebook_reader`), `SANDBOX_PASSWORD` (`analyst_sandbox_writer`), `PUBLISHER_PASSWORD` (`casebook_publisher`), `LAKE_PASSWORD` (`lake_writer`), `S3_ACCESS_KEY`, `S3_SECRET_KEY` | Use hex values so URIs stay URL-safe. Give Metabase only `casebook_reader`, notebooks only `casebook_reader` or `analyst_sandbox_writer`, and Windmill only `lake_writer`/`casebook_publisher`/S3. |
| **Never-rotate-casually encryption keys** | `MB_ENCRYPTION_SECRET_KEY` (64-hex), `MARIMOHUB_SECRETS_KEK` (32-byte base64) | Back up in your enterprise vault before first use. Losing or casually rotating either key makes stored Metabase or `marimohub` connections unrecoverable. |

## Minimum acceptance evidence to collect

Record runtime/image versions, exact commands, and observed results for: operator-only first-run lock-down before Ingress publication, anonymous/forged-header denial checks, restricted DB write checks, kernel network reachability, logout/offboarding cutoff (including active WebSockets and PATs), reboot/pod-reschedule recovery, and isolated backup restoration (never commit secrets or real data to Git or issues).
