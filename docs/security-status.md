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

**Use only synthetic data on a trusted local machine.** This is a learning blueprint, not a hardened shared service. Runtime acceptance on a clean host is pending.

## Configured safeguards

- Published ports bind to loopback. PostgreSQL and the raw notebook hub are not directly published.
- Database credentials are generated locally. Metabase uses a restricted reporting login; notebook writes have a separate schema and role.
- Static Compose services have CPU, memory and process limits plus `no-new-privileges`. Capability exceptions are limited to image startup needs.
- Notebook kernels use an internal network. Apply the supplied capability-drop configuration to the dedicated engine before launch. PostgreSQL access rules restrict the kernel subnet to the reporting database and analyst roles.
- Only marimohub receives the dedicated engine socket. No general-purpose system engine socket or host project directory is mounted into kernels.
- The notebook entry proxy authenticates requests and replaces forwarded identity headers. The default is one local administrator, not a complete identity solution.
- The optional quickstart rotates Windmill's published default password before reporting success. Plain Compose requires immediate manual password rotation. Windmill jobs remain trusted administrator-authored code; job sandboxing is disabled.
- **Recommended default: SeaweedFS + DuckLake.** The lake index has its own PostgreSQL database and login; Parquet objects use a bucket-scoped S3 access key. The worker alone joins SeaweedFS's internal network, and the object store has no published ports. Lake credentials are not injected into notebooks.
- The worker has internet egress for package and DuckDB extension downloads; they happen on the first run and are then reused from the worker cache volume (lab-tested), so egress can be tightened after first use. The optional lake example is code you own, accepts trusted executable SQL and is not installed or scheduled automatically. Its internal S3 connection is HTTP, not TLS; it is not a remote-storage recipe.

These settings require live inspection on the adopting machine. In particular, a rootless container is not a security boundary equivalent to a separate machine.

## Not established

- **Dynamic notebook process cap and privilege protection:** Verify process limits and privilege protections on actual running kernels; engine API creation can replace configured defaults. A configured hub `pids_limit` does not limit its child kernels. Verify each kernel's cgroup process maximum and `NoNewPrivs` status; do not treat the engine defaults as proof.
- **Notebook separation:** editors execute arbitrary code and can read credentials injected into their kernels. The internal network is not evidence of kernel-to-kernel isolation. Shared sandbox tables are not private per-user storage.
- **Complete sign-in and revocation:** choose a suitable sign-in/identity provider, named accounts and role model. Test logout, access removal, existing sessions, WebSockets and force-stopping sessions. Suspension alone may not terminate running computation.
- **Remote edge protection:** before any remote access, put an appropriate HTTPS reverse proxy or web firewall and sign-in layer in front. Validate uploads, long queries, notebook connections and reconnects through it. Never publish the engine socket. HTTP Basic authentication must not be carried over an unencrypted remote link.
- **Lake acceptance:** verify authenticated S3 read/write/delete, anonymous access denial, notebook-to-object-store denial, restricted lake-index access, worker extension downloads, repeated snapshots and reporting refreshes. The filer health endpoint is not proof of working S3 or DuckLake. SeaweedFS mini mode is not highly available. Alternatives (MinIO or any S3 service, plain PostgreSQL history, n8n or Dagster) require separate acceptance.
- **Restore and upgrades:** back up the PostgreSQL lake index and SeaweedFS object volume consistently, plus reporting, notebook projects and encryption keys. Test a restore onto a blank machine. Lake and reporting commits are separate; test failed publication and retry. Review pinned image updates, runtime extension supply chains and image licenses before use.
- **Operational limits:** establish quotas, trusted job authors, audit retention and an incident-response process appropriate to the adopting environment. This starter implements no assurance program.

## Image and patch acceptance

The [enterprise operations guide](/docs/operations.md) records the 2026-12-09 image scan, SBOM/signature evidence and backup/upgrade/rollback procedure. Current runtime images have fixable critical/high package findings; immutable pins are not a clean security baseline. OpenLDAP findings concern only the disposable test fixture, not an enterprise directory. No automatic updating, signature enforcement or read-only-root guarantee is configured. Apply the adopting organization's registry, vulnerability, signing and exception policies before use.

## Acceptance evidence an adopter should collect

Record the runtime version, synthetic fixture revision, commands, expected result and observed result. Check unauthorized requests, restricted database writes, actual kernel CPU/memory/process settings, privilege flags, network reachability, session termination and restart persistence. Test backup restoration separately. Do not include credentials, private endpoints or real records in public reports.
