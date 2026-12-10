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

**This blueprint can fit an enterprise change process, but its current images are not an approved security baseline.** Keep the existing host-management and registry tools; no new management service is required. The scan below found fixable critical/high package findings. OpenLDAP is only a disposable test fixture, not a production component; its findings do not describe an enterprise deployment that uses its own directory/IdP. A synthetic existing-data upgrade and isolated PostgreSQL restore have passed; full-application rollback, blank-host recovery and reboot drills remain adoption gates.

## One controlled update path

- **Prepare:** assign an operator, maintenance window, supported-version policy and emergency security-patch SLA. Review upstream release notes and image licenses. Inventory Compose, the identity override, both hub build stages, the dynamic notebook image and job/extension dependencies. An OS patch does not patch an existing container image.
- **Back up:** drain Windmill jobs and stop notebook sessions/writers. Take a consistent backup of all PostgreSQL databases and roles, SeaweedFS objects, hub projects, identity state, configuration and encryption keys. Keep a pre-upgrade image/configuration revision. Restore the backup into an isolated test deployment before changing production. Never use `down --volumes` as an upgrade step.
- **Propose:** update the human-readable tag and immutable digest together, including shared notebook/Windmill aliases and hub build-stage pins. Rebuild and scan the final hub, not only its bases. Export an SBOM; apply the adopter's vulnerability, license and signature policies. A package's reported fixed version is not proof that a patched upstream image exists. Prefer an upstream fixed image over installing packages inside running containers; exceptions need an owner and expiry.
- **Test, approve, promote:** upgrade the restored copy; check migrations, sign-in/revocation, reports, notebook creation and actual kernel limits, scheduled jobs, S3/lake reads and writes, and persistence. Use an approved change to recreate affected services with the reviewed digests. Health checks alone are insufficient. This single-host recipe has a maintenance outage, not a zero-downtime upgrade guarantee.
- **Rollback:** stop upgraded writers and restore the old images/configuration **and the matching pre-upgrade data/keys** when migrations changed state. An image downgrade alone is not a database rollback. Account for writes since the backup and coordinate lake objects/catalog restoration. Recheck service and security acceptance before reopening access.

## Tested synthetic upgrade, 2026-12-09

**The update kept existing data: 61 checks passed, zero failed, one unchanged notebook-kernel production gate.** This was an upgrade of populated volumes, not a fresh install. First-boot account/setup checks do not apply, so its count differs from fresh-install acceptance. Caddy moved **2.10.2 → 2.11.9**, Docker CLI **28.5.2 → 29.10.1**, and Windmill server/worker **1.896.0 → 1.905.0**. PostgreSQL stayed on the latest major-17 patch, **17.12**, with a refreshed Alpine-image digest. The [patch evidence](evidence/image-update-2026-12-09.json) records exact index/platform digests, scan/SBOM hashes and limitations; the earlier scan below remains a historical baseline.

**Rescan of the updated artifacts**

Trivy **0.77.0**, Linux amd64, using the **same vulnerability DB timestamp as the baseline: 2026-12-09 19:19 UTC**. Counts are package/vulnerability occurrences, not unique CVEs. The final hub is the actual image used in acceptance, not merely a scan of its bases.

| Updated artifact | Before critical / high | After critical / high | After fixable critical / high |
|---|---|---|---|
| Caddy 2.11.9 | 6 / 106 | 0 / 9 | 0 / 8 |
| PostgreSQL 17.12-alpine, refreshed digest | 1 / 39 | 1 / 25 | 1 / 25 |
| Docker CLI 29.10.1, build stage only | 10 / 204 | 0 / 4 | 0 / 2 |
| Windmill 1.905.0, server and worker | 5 / 348 | 5 / 341 | 2 / 192 |
| Built hub 0.7.3 + CLI 29.10.1 | 1 / 100 | 0 / 75 | 0 / 29 |

**Latest upstream does not mean fully patched.** PostgreSQL's remaining critical is CVE-2025-68121 in the Go standard library embedded in `gosu`, not the PostgreSQL server itself. Windmill still reports five critical package findings in libxml2, linux-libc-dev and openssh-client, two with package fixes reported. Caddy, the CLI build stage and the final hub lost their critical findings, but retain highs. These are not exploitability conclusions; an adopter still needs triage, upstream fixed images or time-bounded exceptions. No packages were patched inside running containers, and no new custom image recipe was added.

**Upgrade and recovery evidence**

Writers were stopped with an empty Windmill queue and no active notebooks. All PostgreSQL databases and roles, stopped persistent volumes, configuration and encryption keys were backed up. The SQL dump was restored into an isolated disposable PostgreSQL volume **before** upgrading the existing deployment. For PostgreSQL 17, restoring as the original bootstrap superuser and omitting only that role's expected `CREATE ROLE` collision preserved `GRANTED BY` role authority; a different restore superuser failed this check. This is an operator-reviewed restore detail, not permission to ignore SQL errors.

Before acceptance wrote any new data, comparisons confirmed all reporting table counts, the reporting connection, a dashboard canary created before backup, the existing Windmill workspace/script/encrypted variables, the lake snapshot and notebook projects. Both example-job executions, S3 reads/writes, reporting through Metabase and a real notebook kernel then passed. This does not cover every public starter dashboard, scheduled jobs or a renewed enterprise identity lifecycle test.

**Windmill applied five forward migrations successfully:** app icons, job-token tracking, MCP OAuth admin flags, workspace post-fork scripts and instance-group precedence. The last changes authorization semantics: an instance group supersedes same-name workspace-group memberships, except `all`. Review group naming and OAuth rights before enterprise promotion. No extra configuration was needed for this synthetic workspace. [Intervening changes](https://github.com/windmill-labs/windmill/compare/v1.896.0...v1.905.0).

Caddy's intervening releases introduce a 16 KiB default header limit, idle read/write timeouts and stricter malformed-request/configuration rejection. The basic sign-in and authenticated notebook proxy passed, but large enterprise identity tokens and live WebSocket behavior still need their own validation. [Release notes](https://github.com/caddyserver/caddy/releases/tag/v2.11.9). The new Docker client launched a real notebook through the engine API; this does not update the host daemon. [Docker 29 notes](https://docs.docker.com/engine/release-notes/29/).

**Rollback result:** not needed, so a full application rollback was **not exercised**. The isolated pre-upgrade PostgreSQL restore passed; coordinated object/project/identity restoration and restarting the complete old application stack remain unproven. Backups and old digests were retained. Dynamic kernels still lack an enforced PID cap and no-new-privileges; these remain production blockers.

## Application-specific cautions

| Component | Upgrade and rollback boundary |
|---|---|
| Metabase | Startup migrates its application DB. Upgrade one instance, not mixed versions. Restore the pre-upgrade app DB for safest rollback; upstream also documents `migrate down` with the newer binary. Follow its version-jump rules. [Guide](https://www.metabase.com/docs/latest/installation-and-operation/upgrading-metabase). |
| marimohub and notebook | Pin compatible hub/runtime versions. Stop old writers for protocol/storage changes; back up filesystem state and KEK together. Live kernel files and unsaved browser edits are not a hub backup. No downgrade guarantee established. [Pinned operations guide](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/operations.md). |
| Windmill | Startup applies DB migrations. Drain jobs before recreating server/workers at the same version; job stop timeouts can interrupt work. Use DB restore for a conservative rollback; no general reverse-migration guarantee established. [Self-host guide](https://www.windmill.dev/docs/advanced/self_host). |
| PostgreSQL | Minor updates normally reuse the data directory after restart. A major upgrade requires tested `pg_upgrade` or dump/restore, including roles and every application database; do not merely bump the image over the old volume. Major releases are annual, minor releases at least quarterly, majors supported five years. [Policy](https://www.postgresql.org/support/versioning/). |
| SeaweedFS | Mini mode is one process: stop writers, preserve the entire object/filer state with the lake catalog, test S3 and existing objects after upgrade. Do not infer rolling-upgrade or downgrade safety from general backward compatibility. [Maintainer guidance](https://github.com/seaweedfs/seaweedfs/discussions/5573). |
| Keycloak | Production DB migrations cannot be rolled back; restore DB and old installation together. **The optional add-on uses development H2, whose migration is unsupported:** recreate synthetic state or design a separate supported production-DB migration. Even the pinned 26.8.2 has a specific no-rolling-upgrade exception. [Upgrade guide](https://www.keycloak.org/docs/latest/upgrading/index.html). |

For applications other than PostgreSQL, the reviewed guidance does not establish a fixed release/support cadence. Monitor their release/security feeds rather than assuming monthly or long-term support. Review updates on a regular organizational schedule and expedite security releases; do not automatically deploy every release.

## Automation and registries

**Prefer Renovate update PRs, with automerge off.** Its [Compose manager](https://docs.renovatebot.com/modules/manager/docker-compose/) finds the base and identity filenames, and its [Docker support](https://docs.renovatebot.com/docker/) handles tag-plus-digest updates; include its Dockerfile manager for the hub. Confirm the first PR discovers aliases and all pins. [Dependabot also supports `docker-compose`](https://docs.github.com/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories) for version updates, not vulnerability-triggered security updates in that ecosystem. No update bot, scheduled CI scan or new runtime service is installed here; those would be additional maintained configurations.

Do not bolt on [Podman auto-update](https://docs.podman.io/en/latest/markdown/podman-auto-update.1.html) or [Watchtower](https://containrrr.dev/watchtower/) as a substitute. A fixed digest names immutable content, so pulling it again is not an update to a newer digest. Following mutable tags instead bypasses the review/migration sequence; restarting an old container does not undo database changes. Podman's auto-update also expects systemd-managed containers, not merely this Compose file.

For Podman, prefer an administrator-owned [registry prefix/location mapping](https://github.com/containers/image/blob/main/docs/containers-registries.conf.5.md) in the dedicated engine user's `~/.config/containers/registries.conf`: map Docker Hub, GHCR and Quay namespaces to the organization's approved registry, preserving digests. This keeps Compose and notebook image references unchanged. A mirror can fall back to upstream: restrict egress or use a mandatory location rewrite when policy prohibits bypass. Install the registry CA and read-only pull credentials for the actual engine account. Docker's standard [Hub pull-through mirror](https://docs.docker.com/docker-hub/image-library/mirror/) does not transparently cover GHCR or Quay; a Docker adaptation needs explicit approved-registry image references for those.

For disconnected use, pre-stage every platform-specific image needed, both build bases and the built hub, retain old digests, and copy signatures/referrer artifacts as well as image manifests/layers. An image copy alone may omit attestations. Verify digests and trust policy after copying. Also pre-stage Python/job packages, DuckDB extensions, scanner databases and any optional quickstart dependencies. Test a cold start and job/notebook run with egress denied; a registry cache alone is not an air-gap test.

## Vulnerability management agents

Keep **Tenable Nessus Agent or Rapid7 Insight Agent on the VM** for supported host OS/software vulnerability assessment. [Tenable's package-inventory assessment](https://docs.tenable.com/vulnerability-management/Content/Settings/Sensors/ContinuousAssessmentScanning.htm) and [Rapid7's agent assessment](https://docs.rapid7.com/insightvm/using-the-insight-agent-with-insightvm/) do not establish coverage of every container filesystem.

**Rootless Podman visibility is unverified, not documented here as unsupported.** Rapid7 documents [agent-discovered accessible images and registry assessment](https://docs.rapid7.com/insightvm/objective-5-assess-your-containers/); Tenable's separate [Cloud Exposure image scanner](https://docs.tenable.com/cloud-exposure/Content/core-concepts/vulnerability-management/container-image-scanning.htm) lists Podman, and its [Container Security CLI](https://docs.tenable.com/enclave-security/container-security/Content/cicd-scan.htm) documents `--containers-storage`. None of these reviewed pages confirms the ordinary host agent discovers this dedicated user's `~/.local/share/containers/storage` and user socket. Confirm the exact licensed product/version with the vendor, then test image and dynamic-kernel visibility under that account; do not assume a system-engine inventory includes it.

Prefer an approved **Harbor/Artifactory/Nexus registry workflow**, using a supported Tenable/Rapid7 registry integration or Trivy against the retained image digests. Match the running platform digest to the scanned artifact, including the built hub and dynamically launched notebooks. Digest pins tie image bytes to the scan, **not mutable volumes, installed job packages or runtime changes**. The Trivy/SBOM inventory below is a dated baseline, not continuous enterprise-agent coverage.

## Historical image baseline, before this update

Scan date **2026-12-09**, Linux amd64, Trivy **0.77.0**, vulnerability DB updated **2026-12-09 19:19 UTC**. Every image pinned at baseline and the locally built four-line hub were scanned; CycloneDX SBOMs were generated for all eleven. The tested update above supersedes five artifacts; unchanged images retain these dated findings. Signature results below describe the old digests only; signatures were not reverified for the new pins. Counts are package/vulnerability occurrences across detected OS and application dependencies, not unique CVEs or proof of exploitability. Medium/low/unknown counts, exact digests, scan/SBOM hashes and method are in the [evidence summary](evidence/container-scan-2026-12-09.json). A clean count is not a safety certification; rescan before adoption.

| Image | Critical / high | Fixable critical / high | Cosign | Default user |
|---|---|---|---|---|
| Notebook 0.26.1 / Python 3.13 | 0 / 86 | 0 / 19 | Not found | appuser |
| PostgreSQL 17.12-alpine | 1 / 39 | 1 / 39 | Not found | root |
| Metabase 0.65.8.1 | 0 / 0 | 0 / 0 | Not found | root (Compose: 2000) |
| Caddy 2.10.2 | 6 / 106 | 6 / 105 | Not found | root |
| SeaweedFS 4.56 | 0 / 7 | 0 / 7 | Verified | root |
| Windmill 1.896.0 (server + worker) | 5 / 348 | 2 / 199 | Not found | root |
| OpenLDAP 1.5.0 (**disposable fixture only**) | 68 / 505 | 66 / 449 | Not found | root |
| Keycloak 26.8.2 (optional) | 0 / 2 | 0 / 1 | Not found | 1000 |
| Docker CLI 28.5.2 (build stage only) | 10 / 204 | 10 / 200 | Not found | root |
| marimohub 0.7.3 (upstream base) | 0 / 75 | 0 / 29 | Not found | root |
| Built hub 0.7.3 + CLI 28.5.2 | 1 / 100 | 1 / 54 | Local unsigned | root |

**Signing:** only SeaweedFS's pinned digest passed Cosign verification against its exact upstream release-workflow identity, GitHub OIDC issuer and transparency-log bundle. Other pins returned “no signatures found” under Cosign; this is not proof that no signature exists anywhere. OCI referrers and index-embedded attestations were also inspected: provenance metadata was found for eight upstream images, Keycloak exposed a Docker-attestation referrer not further verified, and OpenLDAP exposed neither. Presence is not an authenticated build claim. No Notation signature was discovered in the queried referrers; GHCR returned 404 for that API. The locally built hub has no upstream signature covering its final bytes. Organizations requiring every artifact to be signed must approve/verify upstream trust and sign promoted builds in their own pipeline, or choose other images. Digest pinning proves identity of bytes, not publisher trust.

## Root filesystem and hardening limits

The image user above comes from inspected image configuration, not a process trace. Empty user means container UID 0 by default; PostgreSQL/OpenLDAP entrypoints can subsequently drop privileges. Metabase is explicitly overridden to `2000:2000` in Compose. Container UID 0 under a rootless engine is not host root, but still fails a strict non-root-image requirement.

**No service currently sets `read_only: true`; read-only-root compatibility is not runtime-tested.** The following are inferred write requirements to investigate, not ready-to-apply hardening overrides:

| Image/service | Writable paths or blocker to validate |
|---|---|
| PostgreSQL | Data volume plus runtime socket directory and temporary files; test initialization as well as restarts. |
| Metabase | Writable `/plugins` for extracted drivers and Java temporary files, despite external app DB. [Upstream Docker guide](https://www.metabase.com/docs/latest/installation-and-operation/running-metabase-on-docker). |
| marimohub, including built hub | Project storage at `/var/lib/marimohub` plus temporary/runtime files; engine socket access remains powerful. |
| marimo-sandbox | User workspace, notebook/runtime temporary files and any package installs need explicitly writable storage; dynamic kernels are not configured by the Compose service defaults. |
| Caddy | `/data` and `/config` are already tmpfs here; test any additional temporary writes and startup behavior. |
| SeaweedFS | `/data` persists object/filer state; validate mini-mode logs and temporary writes separately. |
| Windmill | Worker cache under `/tmp/windmill/cache` is not all job scratch space; dependency installs and jobs write elsewhere. Validate server and worker separately. |
| Keycloak | `/opt/keycloak/data` plus dev-mode/build/temp writes; production configuration requires separate acceptance. |
| OpenLDAP | Initialization changes configuration and service files outside its data volumes. Not a drop-in read-only-root image. |
| Docker CLI build stage | Not a running service; only its CLI binary is copied into the hub. The final hub must be assessed separately. |

Use the [CIS Docker Benchmark](https://www.cisecurity.org/benchmark/docker) for a Docker adaptation and applicable host controls; document rootless/Podman applicability rather than claiming certification. [Podman Security Bench](https://github.com/containers/podman-security-bench) is an assessment aid, not evidence that this recipe passes a CIS-published Podman benchmark. Check socket access, non-root users, capabilities, seccomp, mounts, logging, resource limits and image provenance against actual containers.

Keep SELinux enforcing on a suitable host and preserve volume labels. The hub explicitly uses `label=disable` for engine-socket access: record that exception rather than claiming full SELinux confinement. Do not disable SELinux globally to clear denials. Rootless execution, no-new-privileges and capability drops are complementary controls; the [dynamic-kernel production gates](/docs/security-status.md) remain open. [Falco](https://falco.org/docs/setup/container/) or an enterprise runtime sensor is optional host-managed tooling, with its own kernel/privilege requirements, not another application Compose service.

## Host patching and recovery

Use the organization's existing Satellite/Landscape-style management, supported distribution repositories or [dnf-automatic](https://dnf.readthedocs.io/en/latest/automatic.html) on appropriate DNF hosts. These manage OS/kernel/engine updates, not the packages inside pinned images. Coordinate reboot policy and maintenance windows; a security-only OS timer is not a complete application patch program. Check the recipe's Podman version and cgroup/pasta requirements against the supported OS before adoption.

**Linger plus `podman.socket` starts an API, not proof that the stack recovers after reboot.** Configure and test the dedicated user's boot-restart path, service dependencies, volume mounts and real notebook recovery after an unattended reboot. [Podman's restart documentation](https://docs.podman.io/en/v5.8.0/markdown/podman-run.1.html#restart-policy) describes `podman-restart.service`; do not assume Compose restart policies alone complete the deployment. Hypervisor HA only restarts the VM. The blank-host restore and reboot drill is still pending. See [deployment targets and VM sizing](deployment-targets.md) for hypervisor, guest OS and VM-level reboot guidance.
