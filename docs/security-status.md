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

> Reference deployment blueprint: plain Compose and `k8s/` start empty for real GRC data. Review who can run code and complete the target-environment gates before sharing access.

## The real trust boundary (60-second summary)

- **Notebook editors (`marimohub`):** Run arbitrary Python with `analyst_sandbox_writer` / `casebook_reader` database access only (no SeaweedFS, Windmill, or app DB access). Compose allows peer-kernel reachability; Kubernetes `kernels-default-deny` blocks it when your CNI enforces `NetworkPolicy`.
- **Host socket boundary:** On single-VM Compose, compromising `marimohub` compromises the dedicated rootless engine socket on that VM. Kubernetes removes the engine socket completely (native kernel Pods in `grc-kernels`).
- **Access contract (both paths):** Never expose PostgreSQL (`5432`) or SeaweedFS (`8333`). Use operator-only access for private evaluation (`127.0.0.1` or `port-forward`), HTTPS + individual named identities for internal team sharing, and corporate edge SSO + MFA + WAF for any external access.

> [!CAUTION]
> **Keep Windmill authoring strictly administrator-only (Compose and Kubernetes).** Job sandboxing (`nsjail`) is disabled on both paths, and `windmill-worker` holds the `windmill` DB login, SeaweedFS S3 keys (`lake` bucket), `lake_writer`/`casebook_publisher` secrets, and outbound egress.

## Before production, verify

- **Single-VM Compose (`stack/`):**
  - Inspect live spawned notebook kernels' `pids.max` and `NoNewPrivs` (static Compose limits do not automatically govern dynamic containers; `stack/containers.conf` sets `pids_limit = 256` on Podman).
  - Test clean-VM reboot recovery, coordinated restore onto a blank VM, HTTPS/WAF edge, and corporate IdP offboarding.
- **Kubernetes (`k8s/`):**
  - Verify your CNI enforces `NetworkPolicy` (kernels reach only DNS + `postgres:5432`; peer kernels blocked).
  - Verify real CSI `Filesystem` + `fsGroup` + SELinux cross-node PVC reattach, CRI-O runtime policies, cold-cache corporate CA/proxy package pulls, and corporate IdP offboarding (active WebSockets survive suspension — see [identity](/docs/identity.md)).

## Built-in safeguards (Compose vs. Kubernetes)

| Zone | Single-VM Compose (`stack/`) | Kubernetes (`k8s/`) |
|---|---|---|
| **External edge** | Loopback-only (`127.0.0.1`) by default; optional [compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) requires explicit `INGRESS_BIND_IP` and TLS certs. | Workloads deploy without Ingress first; claim Metabase and Windmill over `port-forward`, then publish [ingress-traefik.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/ingress-traefik.yaml) (or NGINX/Gateway API). |
| **Web apps and sign-in** | `marimohub` binds loopback behind Caddy `signin` (1 operator login until named users or OIDC); Metabase public sharing and embedding off. | Same loopback + Caddy starter behind `Service/marimohub`, with atomic [OIDC cutover steps](/k8s/README.md#switching-marimohub-to-corporate-oidc); `automountServiceAccountToken: false` everywhere except `marimohub` projected token. |
| **PostgreSQL and SeaweedFS** | Separate DBs/roles (`init.sql`), `pg_hba.conf` blocks off-container `postgres` superuser logins and restricts kernel subnet to `reporting`; SeaweedFS on internal `lake` network only. | Restricted PSS (`runAsNonRoot`, `drop: [ALL]`), `pg_hba.conf` blocks off-pod `postgres` superuser logins, `NetworkPolicy` restricts Postgres to Metabase/Windmill/`grc-kernels` and SeaweedFS (`8333` only) strictly to `windmill-worker`. |
| **Notebook kernels** | Ephemeral containers on `internal: true` bridge (`stack/containers.conf` drops default caps); peer kernels share the bridge. | Ephemeral Pods in `grc-kernels` (Restricted PSS, `allowPrivilegeEscalation: false`, `grc-kernels-quota`, zero SA token, default-deny `NetworkPolicy`). |

> Rootless containers and Pod Security Standards reduce blast radius, but neither equals separate VMs. Current pinned upstream images still carry package findings and only SeaweedFS is Cosign-verified ([enterprise operations](/docs/operations.md)); apply your organization's registry scanning, vulnerability-exception, and audit policies.

## The 13 workspace secrets in 3 buckets

| Bucket | Keys (`stack/.env` or `grc-secrets`) | Handling rule |
|---|---|---|
| **Auto-wired app plumbing** | `POSTGRES_PASSWORD`, `MB_DB_PASSWORD`, `WINDMILL_PASSWORD` *(DB password only, not the Windmill UI login)*, `MARIMOHUB_AUTH_SESSION_SECRET`, `HUB_ADMIN_HASH` | Consumed automatically by manifests. Rotate DB passwords via `ALTER ROLE` before restarting pods (`init.sql` runs only on an empty disk). |
| **Data-plane roles pasted into UIs** | `READER_PASSWORD` (`casebook_reader`), `SANDBOX_PASSWORD` (`analyst_sandbox_writer`), `PUBLISHER_PASSWORD` (`casebook_publisher`), `LAKE_PASSWORD` (`lake_writer`), `S3_ACCESS_KEY`, `S3_SECRET_KEY` | Use hex values so URIs stay URL-safe. Give Metabase only `casebook_reader`, notebooks only `casebook_reader` or `analyst_sandbox_writer`, and Windmill only `lake_writer`/`casebook_publisher`/S3. |
| **Encryption keys** | `MB_ENCRYPTION_SECRET_KEY` (64-hex), `MARIMOHUB_SECRETS_KEK` (32-byte base64) | **Back up in your vault before first use.** Losing or casually rotating either key makes stored Metabase or `marimohub` integrations unrecoverable. |

## Minimum acceptance evidence to collect

> Record runtime/image versions, exact commands, and observed results before production sign-off. Never commit secrets or real data to Git or issues.

- [ ] **First-run lock-down:** Operator-only admin claim completed before Ingress publication
- [ ] **Auth denial:** Anonymous and forged-header (`X-Forwarded-Email`) requests rejected
- [ ] **DB least privilege:** Restricted write checks confirm `casebook_reader` cannot modify `reporting.casebook`
- [ ] **Kernel isolation:** Reachability check from a live kernel confirms DNS + `postgres:5432` only (no SeaweedFS, no internet)
- [ ] **Offboarding cutoff:** Logout/suspension behavior verified including active WebSockets and PATs
- [ ] **Recovery:** Clean VM reboot or pod-reschedule recovery without data loss
- [ ] **Restore drill:** Isolated backup restoration verified onto a blank VM or namespace
