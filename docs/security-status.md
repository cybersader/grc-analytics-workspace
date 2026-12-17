---
title: Security status and adoption checklist
description: Configured safeguards and acceptance evidence required before shared or sensitive use.
aliases:
  - security-status
tags:
  - security
  - checklist
---

# Security status and adoption checklist

**Reference deployment blueprint.** Plain Compose and `k8s/` start empty for real GRC data; before loading sensitive production data or opening shared access, configure your organization's HTTPS/WAF ingress, SSO, backup/restore verification, and the open hardening checks below.

> [!NOTE]
> **Kubernetes path ([k8s/README.md](/k8s/README.md#local-lab-scope-not-a-target-cluster-guarantee)):** No container-engine socket is mounted (kernels run as native Pods in `grc-kernels` with a `ResourceQuota`). Both namespaces enforce Kubernetes Restricted Pod Security Standards (`runAsNonRoot: true`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault`), `NetworkPolicy` restricts kernel egress to cluster DNS + `postgres:5432` and SeaweedFS ingress strictly to `windmill-worker` on S3 port `8333`, and `pg_hba.conf` rejects off-pod `postgres` superuser logins. Note that the Compose-specific `pg_hba.conf` per-network rules and `pids_limit` notes below apply to single-VM Compose; on Kubernetes, claim first-run admin logins over `kubectl port-forward` before opening Ingress, and validate CSI cross-node PVC reattach, CRI-O/SELinux behavior, corporate CA trust, and peer-kernel credential boundaries on your target cluster.

## Configured safeguards (single-VM Compose baseline)

- **Loopback & DB isolation:** Published ports bind to `127.0.0.1`; PostgreSQL and raw `marimohub` are unexposed. Metabase uses read-only `casebook_reader`, and notebooks use `analyst_sandbox_writer` in a separate schema.
- **Static container limits:** Declared Compose services apply CPU, memory, `pids_limit`, and `no-new-privileges` (capability exceptions are limited to startup needs).
- **Kernel boundary & engine socket:** Dynamic notebook kernels attach to an internal network whose PostgreSQL `pg_hba.conf` rules restrict them to `reporting`. Apply `stack/containers.conf` before launching the dedicated rootless Podman socket. Only `marimohub` mounts that socket (never mount a host/system engine socket or host project directory into kernels).
- **Entry proxies & Windmill:** Bundled Caddy authenticates notebook requests and replaces forwarded identity headers. Quickstart rotates Windmill's default password (`changeme`); Windmill jobs run without job sandboxing and must stay administrator-authored.
- **Lake isolation:** SeaweedFS + DuckLake uses its own `lake_index` PostgreSQL login and bucket-scoped S3 key on an internal `lake` network joined only by the Windmill worker (internal HTTP S3, not for remote storage). Worker egress is needed on first run for Python packages and DuckDB extensions, then cached on `worker-cache`.

Rootless containers reduce host blast radius but are **not** a security boundary equivalent to separate VMs.

## Open adoption gates

- **Dynamic kernel `pids_limit` and `NoNewPrivs`:** Static Compose limits on `marimohub` do **not** apply to dynamically spawned notebook containers. Inspect live running kernels' cgroups and `NoNewPrivs` status rather than trusting engine defaults.
- **Kernel-to-kernel & credential scope:** Notebook editors run arbitrary code, can read credentials injected into their own kernel, share `analyst_sandbox`, and can reach peer kernels on the internal network.
- **Identity revocation & remote edge:** Configure named accounts/IdP, put an HTTPS reverse proxy/WAF in front before remote access (never expose HTTP Basic auth or the engine socket), and test session termination, PATs, active kernels, and open WebSockets.
- **Lake & backup drills:** Verify anonymous S3 denial, kernel-to-SeaweedFS denial, separate lake/reporting commit failure recovery, and a full coordinated restore onto a blank VM.
- **Image baseline & operational controls:** [Enterprise operations](/docs/operations.md) documents the 2026-12-09 Trivy scan, SBOMs, Cosign verification, and upgrade drill. Current pinned upstream images still carry critical/high package findings and only SeaweedFS is Cosign-verified; apply your organization's registry, vulnerability-exception, quota, and audit policies.

## Minimum acceptance evidence to collect

Record the runtime/image versions, exact commands, and observed results for: unauthorized/anonymous denial checks, restricted DB write checks, live kernel `pids.max` and `NoNewPrivs` inspection, network reachability from inside a kernel, logout/offboarding cutoff, reboot recovery, and isolated backup restoration (keeping secrets and real data out of public issues).
