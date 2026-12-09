---
title: Security status and adoption checklist
description: Configured safeguards and acceptance evidence required before shared or sensitive use.
draft: true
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

These settings require live inspection on the adopting machine. In particular, a rootless container is not a security boundary equivalent to a separate machine.

## Not established

- **Dynamic notebook process cap and privilege protection:** Verify process limits and privilege protections on actual running kernels; engine API creation can replace configured defaults. A configured hub `pids_limit` does not limit its child kernels. Verify each kernel's cgroup process maximum and `NoNewPrivs` status; do not treat the engine defaults as proof.
- **Notebook separation:** editors execute arbitrary code and can read credentials injected into their kernels. The internal network is not evidence of kernel-to-kernel isolation. Shared sandbox tables are not private per-user storage.
- **Complete sign-in and revocation:** choose a suitable sign-in/identity provider, named accounts and role model. Test logout, access removal, existing sessions, WebSockets and force-stopping sessions. Suspension alone may not terminate running computation.
- **Remote edge protection:** before any remote access, put an appropriate HTTPS reverse proxy or web firewall and sign-in layer in front. Validate uploads, long queries, notebook connections and reconnects through it. Never publish the engine socket. HTTP Basic authentication must not be carried over an unencrypted remote link.
- **Restore and upgrades:** back up PostgreSQL, notebook projects and encryption keys separately. Test a restore onto a blank machine. Review pinned image updates and image licenses before use.
- **Operational limits:** establish quotas, trusted job authors, audit retention and an incident-response process appropriate to the adopting environment. This starter implements no assurance program.

## Acceptance evidence an adopter should collect

Record the runtime version, synthetic fixture revision, commands, expected result and observed result. Check unauthorized requests, restricted database writes, actual kernel CPU/memory/process settings, privilege flags, network reachability, session termination and restart persistence. Test backup restoration separately. Do not include credentials, private endpoints or real records in public reports.
