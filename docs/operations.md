---
title: Enterprise patching and container security
description: Reviewed image updates, host maintenance and measured supply-chain limits.
aliases:
  - operations
tags:
  - operations
  - security
  - patching
---

# Enterprise patching and container security

**This blueprint fits standard enterprise patching and registry workflows, though its current upstream images are not a clean vulnerability baseline.** Keep existing VM/host management and registry tools; no extra updater or security daemon is required. OpenLDAP is only a disposable test fixture, so its findings do not apply to deployments wired to an enterprise directory/IdP.

## Controlled update path

1. **Prepare:** Assign an operator, maintenance window, and emergency patch SLA. Inventory Compose, the identity override, both hub build stages, the dynamic notebook image, and job/extension dependencies. Host OS patching does not update packages inside pinned images.
2. **Back up:** Drain Windmill jobs and stop notebook sessions. Back up all PostgreSQL databases and roles, SeaweedFS object/filer state, hub project storage, configuration, and encryption keys; test restoring into an isolated copy before touching production. Never run `down --volumes` during an upgrade.
3. **Propose & scan:** Bump tags and immutable digests together (including build-stage pins and notebook/Windmill aliases). Rebuild and scan the final hub image, generate SBOMs, and apply organizational vulnerability, signature, and license exceptions rather than patching inside running containers.
4. **Test, promote:** Upgrade the restored copy, verify migrations, sign-in/revocation, reports, real notebook kernel limits, jobs, S3/DuckLake reads/writes, and persistence, then recreate services on production (maintenance outage required).
5. **Rollback:** Stop writers and restore **both** old image digests/config and the pre-upgrade data/keys whenever migrations altered state; downgrading images alone does not undo database migrations.

## Tested synthetic upgrade (2026-12-09)

**Existing-data upgrade passed 61 checks with zero failures (kernel PID/no-new-privileges production gate still open).** Caddy moved `2.10.2 → 2.11.9`, Docker CLI `28.5.2 → 29.10.1`, Windmill `1.896.0 → 1.905.0`, and PostgreSQL `17.12-alpine` refreshed its Alpine digest. Rescanned with Trivy `0.77.0` (`linux/amd64`, DB `2026-12-09 19:19 UTC`, package finding counts rather than unique CVEs; exact digests and hashes in [image-update-2026-12-09.json](evidence/image-update-2026-12-09.json)):

| Updated artifact | Before crit / high | After crit / high | After fixable crit / high |
|---|---|---|---|
| Caddy 2.11.9 | 6 / 106 | 0 / 9 | 0 / 8 |
| PostgreSQL 17.12-alpine (refreshed digest) | 1 / 39 | 1 / 25 | 1 / 25 |
| Docker CLI 29.10.1 (build stage) | 10 / 204 | 0 / 4 | 0 / 2 |
| Windmill 1.905.0 (server + worker) | 5 / 348 | 5 / 341 | 2 / 192 |
| Built hub 0.7.3 + CLI 29.10.1 | 1 / 100 | 0 / 75 | 0 / 29 |

- **Remaining upstream findings:** PostgreSQL's remaining critical is CVE-2025-68121 in the Go stdlib inside `gosu` (not PostgreSQL itself); Windmill retains five critical package findings (`libxml2`, `linux-libc-dev`, `openssh-client`). Adopters need triage or time-bounded exceptions until upstream images update.
- **PostgreSQL 17 restore trap:** Pre-upgrade SQL dump restore passed only when restored as the **original bootstrap superuser** (omitting only that role's expected `CREATE ROLE` collision); a different superuser failed `GRANTED BY` role authority checks.
- **Migration & proxy notes:** Windmill ran five forward migrations cleanly, including **instance-group precedence** (instance groups now supersede same-name workspace-group memberships except `all`; audit group names and OAuth rights before promoting). Caddy 2.11.9's **16 KiB default header limit** was lab-verified (`200 OK` at 15.5 KB `Cookie:`, `431 Request Header Fields Too Large` at 17 KB); filter noisy enterprise group claims or raise `max_header_bytes` if corporate headers exceed 16 KiB.
- **Rollback status:** Not exercised in this run because the upgrade succeeded; coordinated full-stack rollback (DB + SeaweedFS + projects + identity) remains an adoption gate.

<details>
<summary>Historical pre-update scan baseline and signing details (2026-12-09)</summary>

Baseline Trivy `0.77.0` (`linux/amd64`, DB `2026-12-09 19:19 UTC`) across all 11 baseline/built artifacts; CycloneDX SBOMs generated for all 11 ([container-scan-2026-12-09.json](evidence/container-scan-2026-12-09.json)). Signatures were not reverified on the updated digests above.

| Image | Critical / high | Fixable critical / high | Cosign | Default user |
|---|---|---|---|---|
| Notebook 0.26.1 / Python 3.13 | 0 / 86 | 0 / 19 | Not found | `appuser` |
| PostgreSQL 17.12-alpine | 1 / 39 | 1 / 39 | Not found | `root` |
| Metabase 0.65.8.1 | 0 / 0 | 0 / 0 | Not found | `root` (Compose: `2000`) |
| Caddy 2.10.2 | 6 / 106 | 6 / 105 | Not found | `root` |
| SeaweedFS 4.56 | 0 / 7 | 0 / 7 | Verified | `root` |
| Windmill 1.896.0 (server + worker) | 5 / 348 | 2 / 199 | Not found | `root` |
| OpenLDAP 1.5.0 (**disposable fixture only**) | 68 / 505 | 66 / 449 | Not found | `root` |
| Keycloak 26.8.2 (optional) | 0 / 2 | 0 / 1 | Not found | `1000` |
| Docker CLI 28.5.2 (build stage) | 10 / 204 | 10 / 200 | Not found | `root` |
| marimohub 0.7.3 (upstream base) | 0 / 75 | 0 / 29 | Not found | `root` |
| Built hub 0.7.3 + CLI 28.5.2 | 1 / 100 | 1 / 54 | Local unsigned | `root` |

Only **SeaweedFS** passed Cosign verification against its exact GitHub release workflow, OIDC issuer, and Rekor transparency bundle. Eight upstream images exposed unverified OCI/attestation provenance metadata; `marimohub` + locally built final hub bytes are unsigned. Organizations enforcing signature verification must verify upstream trust and sign promoted builds internally.

</details>

<details>
<summary>Per-component upgrade and rollback cautions</summary>

| Component | Upgrade and rollback boundary |
|---|---|
| Metabase | Startup migrates its app DB; upgrade one instance at a time. Restore pre-upgrade DB for safest rollback (`migrate down` exists upstream with newer binary). [Upgrade guide](https://www.metabase.com/docs/latest/installation-and-operation/upgrading-metabase). |
| marimohub & notebooks | Pin compatible hub/runtime versions; stop writers for storage/protocol changes and back up projects + KEK together. Unsaved browser edits and live kernel state are not backed up; no downgrade guarantee. [Operations guide](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/operations.md). |
| Windmill | Startup runs DB migrations; drain jobs before recreating server/worker at the same version. Roll back by restoring the DB. [Self-host guide](https://www.windmill.dev/docs/advanced/self_host). |
| PostgreSQL | Minor updates reuse the data volume; major versions require `pg_upgrade` or full dump/restore including roles. Annual majors, 5-year support. [Versioning policy](https://www.postgresql.org/support/versioning/). |
| SeaweedFS | Mini mode runs as one process: stop writers and back up metadata/object state together with the DuckLake catalog; no rolling upgrade or downgrade guarantee. [Maintainer discussion](https://github.com/seaweedfs/seaweedfs/discussions/5573). |
| Keycloak | Production DB migrations do not roll back; restore DB and old version together (`26.8.2` also notes no rolling upgrades). **The optional add-on uses dev H2**, which has no supported upgrade migration. [Upgrade guide](https://www.keycloak.org/docs/latest/upgrading/index.html). |

</details>

## Automation, registries, and air-gap staging

- **Update PRs:** Prefer **Renovate** (`automerge: false`) with its Compose and Dockerfile managers covering digests, build stages, and pinned aliases; [Dependabot's `docker-compose`](https://docs.github.com/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories) handles version updates without vulnerability-triggered security alerts. Avoid [Podman auto-update](https://docs.podman.io/en/latest/markdown/podman-auto-update.1.html) or Watchtower: immutable digests don't change on re-pull, and mutable tags bypass DB migration/backup gates.
- **Internal registries:** On Podman, configure [prefix/location rewrites](https://github.com/containers/image/blob/main/docs/containers-registries.conf.5.md) in the dedicated user's `~/.config/containers/registries.conf` to mirror Docker Hub, GHCR, and Quay through Harbor/Artifactory/Nexus while keeping Compose digests intact (set mandatory rewrites or block egress if mirror bypass is prohibited). Docker's [Hub pull-through mirror](https://docs.docker.com/docker-hub/image-library/mirror/) does not cover GHCR or Quay, so Docker adaptations need explicit registry paths.
- **Air-gapped environments:** Pre-stage all platform digests (including both hub build bases, final hub, and dynamic notebook image), attestations/signatures, Python/job dependencies, DuckDB extensions, and Trivy DBs, then test a cold start and job/notebook run with egress blocked.

## Enterprise CA trust and corporate egress proxies

Lab-verified on pinned images against an internal corporate root CA and an `internal: true` proxy-only `windmill-worker` behind a forward HTTP/CONNECT proxy:

- **Worker egress proxy isolation works:** Attaching `windmill-worker` strictly to `internal: true` networks blocked direct internet egress while routing external calls through `HTTP_PROXY`/`HTTPS_PROXY` and keeping `postgres`, `seaweedfs`, and `windmill-server` direct via `NO_PROXY` (avoid bare `localhost` in `NO_PROXY` if testing `*.localhost` targets, as Python `urllib` treats it as a suffix match).
- **DuckDB ignores proxy environment variables:** `INSTALL httpfs` failed under `HTTP_PROXY`/`HTTPS_PROXY` alone and succeeded only after explicit `SET http_proxy='http://<proxy>:<port>'` (fetching `extensions.duckdb.org` over HTTP port 80 unless pre-staged offline).
- **Windmill strips `SSL_CERT_FILE` in Python jobs:** `windmill-server` and the worker container shell verified custom-CA HTTPS via `SSL_CERT_FILE`, but Windmill Python job subprocesses received `HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY` without `SSL_CERT_FILE` — and `uv`-managed standalone Python did not read `/etc/ssl/certs/ca-certificates.crt` automatically. Jobs calling internal corporate-CA endpoints need an explicit CA file passed into the job environment or TLS client context.
- **TLS-intercepting proxies remain untested:** Validate corporate MITM HTTPS inspection on PyPI, DuckDB extensions, and container registries in your own environment.

<details>
<summary>Lab-verified custom CA trust configuration by runtime</summary>

| Service / runtime | Custom CA trust setting verified | Scope / caveat |
|---|---|---|
| Metabase OSS (JVM) | `JAVA_TOOL_OPTIONS` with `-Djavax.net.ssl.trustStore=/path/truststore.jks` (system `cacerts` + corporate root CA) | Verified for LDAPS 636 against corporate CA. |
| Keycloak (JVM) | `KC_TRUSTSTORE_PATHS=/path/ca.crt` with `useTruststoreSpi=always` | Verified for LDAPS 636 federation and HTTPS OIDC brokering. |
| marimohub (Node.js) | `NODE_EXTRA_CA_CERTS=/path/ca.crt` | Verified for direct HTTPS OIDC discovery and token exchange. |
| Windmill server (Rust) | `SSL_CERT_FILE=/path/ca-bundle.crt` (system roots + corporate CA) | Verified for direct HTTPS OIDC callback. |
| Windmill worker Python jobs | Explicit CA path inside job (`SSL_CERT_FILE` allowlisted or `cafile=`) | Worker strips `SSL_CERT_FILE` from Python job subprocesses; mounting `/etc/ssl/certs/ca-certificates.crt` alone did not cover `uv` Python jobs. |

</details>

## Vulnerability management agents (e.g., Tenable, Rapid7)

Keep your standard **host vulnerability management agent** (such as Tenable Nessus Agent or Rapid7 Insight Agent) on the VM for host OS and runtime package inventory.

- **Rootless container visibility caveat:** Host agents typically inspect system Docker or root Podman sockets; whether an ordinary VM agent discovers the dedicated `grcstack` user's `~/.local/share/containers/storage` and user socket is **unverified** by reviewed vendor docs (even though some vendor container CLIs/scanners document Podman/storage support separately). Confirm exact licensed support with your vendor and test against the `grcstack` account.
- **Recommended enterprise pattern:** Pull pinned digests through an **internal artifact or container registry mirror** (such as Harbor, Artifactory, or Nexus) and run your registry scanner (or Trivy) there. Because images are pinned by digest, what passed registry scanning matches the running container bytes (though not mutable volumes or runtime-installed job packages).

## Hardening and host recovery

- **Users & SELinux:** Most upstream images default to UID `0` (Compose overrides Metabase to `2000:2000`; `notebook` uses `appuser`, Keycloak `1000`). Keep SELinux enforcing and preserve volume labels; `marimohub` explicitly sets `label=disable` to reach the engine socket (record as an accepted exception). Use the [CIS Docker Benchmark](https://www.cisecurity.org/benchmark/docker) / [Podman Security Bench](https://github.com/containers/podman-security-bench) to validate host controls; dynamic kernel `pids_limit` and `NoNewPrivs` remain [open gates](/docs/security-status.md).
- **Host patching & reboot recovery:** Patch the host OS via Satellite, Landscape, or `dnf-automatic` on normal maintenance windows. **`loginctl enable-linger` + `podman.socket` only starts the API socket — it does not restart Compose containers after reboot.** Configure and test `podman-restart.service` or a user systemd unit, then run an unattended reboot test; see [deployment targets and VM sizing](deployment-targets.md).

<details>
<summary>Untested read-only-root writable paths to validate</summary>

`read_only: true` is not configured or runtime-tested on any service. Validate these write paths (tmpfs or volumes) before applying read-only root filesystems:

| Image / service | Writable paths or blocker to validate |
|---|---|
| PostgreSQL | Data volume, runtime socket dir, and temp files across init and restarts. |
| Metabase | Writable `/plugins` for extracted drivers and Java temp files ([Docker guide](https://www.metabase.com/docs/latest/installation-and-operation/running-metabase-on-docker)). |
| marimohub (built hub) | `/var/lib/marimohub` project volume plus runtime/temp files; engine socket remains privileged. |
| marimo-sandbox | User workspace, runtime temp files, and package installs (not governed by Compose service flags). |
| Caddy | `/data` and `/config` already use `tmpfs`; validate startup/runtime temp paths. |
| SeaweedFS | `/data` volume; check mini-mode logs and temp writes. |
| Windmill | Cache under `/tmp/windmill/cache` plus job scratch and dependency install paths (server and worker separately). |
| Keycloak | `/opt/keycloak/data` plus build/temp writes in production mode. |
| OpenLDAP | Mutates config/service files outside data volumes at init (test fixture only). |
| Docker CLI build stage | Copy-only build stage; assess the final hub image instead. |

</details>
