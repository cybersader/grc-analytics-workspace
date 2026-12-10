---
title: Setup and operations
description: Provisioning a dedicated rootless Podman engine, starting the Compose stack, managing persistence and checking production gates.
tags:
  - setup
  - operations
---

# Setup and operations

A **Compose example, not a maintained data platform**: PostgreSQL, SeaweedFS, Metabase OSS, marimohub with Caddy sign-in, and Windmill server/worker. **SeaweedFS + DuckLake is the recommended default**: DuckLake keeps its index in PostgreSQL and its Parquet files on SeaweedFS over S3. Windmill is the default scheduler and starts empty. The [optional example job](examples/windmill/README.md) is code you own, not a bundled ingestion service. There is no custom notebook or worker image.

**One custom piece:** the four-line [hub.Dockerfile](hub.Dockerfile) copies the stock Docker CLI into the official marimohub image. The pinned hub needs it to launch sessions through the engine API. Both the [v0.7.3 guide](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/deploying/single-instance.md#add-the-docker-cli-to-the-image) and [v0.7.4 guide](https://github.com/marimo-team/marimohub/blob/v0.7.4/docs/deploying/single-instance.md#add-the-docker-cli-to-the-image) require this add-on. The tested version remains 0.7.3. All other application images are stock, pinned by digest.

## Prerequisites

Podman is the current complete recipe, not a requirement for every analytics platform. See [Docker instead of Podman](#docker-instead-of-podman) for the tested alternative and its notebook blocker.

- Native Linux, a non-root user, delegated cgroup v2, Podman 5.8+ and pasta networking for the default path.
- A **dedicated rootless Podman API service**, used only for this example and its notebooks. Never supply a shared or system engine socket. Use a dedicated operating-system account if using Podman's normal user service.
- Apply `containers.conf` to that engine before starting it, for example by setting `CONTAINERS_CONF` to this file's absolute path in the service environment. It drops default capabilities. Restarting an unrelated engine to change its settings is not part of this quickstart.
- Export `STACK_ENGINE_SOCKET` with the absolute path of that engine's Unix socket, then `DOCKER_HOST="unix://$STACK_ENGINE_SOCKET"` for a Docker Compose client. Podman's remote client also uses `CONTAINER_HOST` with that URL.
- Docker CLI with Compose v2, or `podman compose` with a Compose-v2-compatible provider. Docker is a client here, not the daemon. The Podman wrapper needs the same remote socket and provider; it is not a separate backend.
- Bash, Python 3, uv, `flock` and standard core utilities. Image/package downloads require network access on first start.
- Free loopback ports 28080, 28082 and 28084. These fixed ports also appear in app URLs and setup scripts; change them together.

### Provision the dedicated engine

The simplest setup is a dedicated operating-system account running Podman's normal user service with Podman's default storage location. Lingering starts the engine socket at boot, but **bringing the stack's containers back after a reboot is not yet tested**; check it before relying on unattended restarts. Hypervisor HA (vSphere, Proxmox, Nutanix) only restarts the VM. One-time, with an administrator:

```sh
sudo useradd --create-home grcstack
sudo loginctl enable-linger grcstack
sudo machinectl shell grcstack@
```

Then, as `grcstack`:

```sh
git clone https://github.com/cybersader/grc-analytics-workspace && cd grc-analytics-workspace
install -D -m 0644 stack/containers.conf ~/.config/containers/containers.conf
systemctl --user enable --now podman.socket
export STACK_ENGINE_SOCKET="$XDG_RUNTIME_DIR/podman/podman.sock"
```

Keep Podman's default storage location. An engine started with a custom `--root` or `--runroot` stalls startup, because Podman's automatic health checks only look in the default store; the quickstart refuses such an engine.

Allow roughly 4 cores, 16 GiB RAM and 40 GiB free disk. These are planning estimates, not measured minimums. Docker Desktop, macOS, WSL and other processor architectures are not validated targets for this recipe.

### Docker instead of Podman

Docker may already be an operating standard, integrate with tools such as Portainer, or underlie a platform such as TrueNAS Apps. Distribution Podman packages can also lag this recipe's 5.8 minimum, including Debian 13 and Ubuntu 26.04. There is no need to replace an existing Docker platform just for this example, but **never mount its shared/rootful engine socket into the notebook hub**: that grants host-root control. Use a dedicated Linux account or VM with its own rootless daemon.

**Lab-tested, not a complete drop-in:** Docker 29.7.2 rootless, Compose 5.5.0 and RootlessKit 3.0.2 booted all seven services and passed 48 checks, including lake publication, reporting, cached extensions and sign-in. Notebook creation failed: Docker does not publish ports for internal-only bridge containers, while the pinned marimohub requires a published kernel port. See [the matching Moby report](https://github.com/moby/moby/discussions/53256) and [the pinned launcher implementation](https://github.com/marimo-team/marimohub/blob/v0.7.3/packages/compute-container/src/index.ts). **Do not remove `internal: true` to make it launch.** A complete Docker notebook path needs upstream direct-container networking or separately reviewed network enforcement; neither is included here. `scripts/quickstart` remains Podman-only and explicitly refuses `STACK_ENGINE=docker` before starting services.

For a Docker adaptation, follow [Docker's rootless setup](https://docs.docker.com/engine/security/rootless/): a dedicated non-root account, subordinate IDs, rootless extras and `dockerd-rootless-setuptool.sh install`. Use delegated cgroup v2 with systemd and verify effective CPU, memory and PID support. Configuration lives in that account's `~/.config/docker/daemon.json`, not the system daemon's file. Docker handles health checks itself and uses BuildKit; Podman's custom-store health timer and legacy-builder workarounds do not apply. The Compose `pasta:` mode is Podman-specific, even when Docker's RootlessKit uses pasta internally. The lab used Docker's experimental pasta/implicit driver; slirp4netns/builtin was unavailable on that host and is not runtime-verified here. See [rootless networking differences](https://docs.docker.com/engine/security/rootless/troubleshoot/).

**Hardening is not equivalent:** Docker offers `"no-new-privileges": true` as a daemon default, but Docker 29.7.2 has no default PID-limit or capability-drop setting. `default-ulimits.nproc` counts processes per Linux user, not per container; seccomp filters syscalls, not process counts. Neither replaces a kernel PID cap. The observed short-lived kernel inherited `NoNewPrivs: 1`, but retained Docker's capability bounding set and had `pids.max=38077` with no requested PID limit. This finite runtime ceiling is not a deliberately configured low per-kernel policy. The no-new-privileges part is verified; keep the PID-policy gate open. Sources: [daemon options](https://docs.docker.com/reference/cli/dockerd/), [rootless resource limits](https://docs.docker.com/engine/security/rootless/tips/), [default seccomp policy](https://docs.docker.com/engine/security/seccomp/).

## Two ways to start

### Plain Compose, manual application setup

Copy `.env.example` to `.env`, restrict it to mode 0600, and replace all placeholders. Use URL-safe random database passwords, an independent hub session secret, a 32-byte base64 hub encryption key, a 64-character hex Metabase encryption key, and the operator's bcrypt hash from `caddy hash-password`. Preserve the hash's single quotes. Mounted configuration files must be readable by containers: `chmod 0644 stack/init.sql stack/pg_hba.conf stack/Caddyfile stack/seaweedfs-s3.json` (the quickstart does this).

With the engine socket environment already set, export `DOCKER_BUILDKIT=0` and `COMPOSE_BAKE=false` so Compose uses Podman's compatible build endpoint rather than expecting a Docker BuildKit daemon. From the repository root:

```sh
docker compose --env-file stack/.env -f stack/compose.yaml up -d --build
```

The same Compose file can be passed to `podman compose` using a compatible provider against that rootless engine. Compose pulls the stock sandbox image and builds only the hub add-on. It does not load sample data, configure application accounts, or rotate Windmill's default password.

1. **Metabase:** complete its setup UI. Add PostgreSQL host `postgres`, database `reporting`, user `casebook_reader`, password `READER_PASSWORD`. Include schemas `casebook` and `analyst_sandbox`.
2. **marimohub:** sign in using `HUB_ADMIN_USER` and the password matching `HUB_ADMIN_HASH`. Add named accounts with their own hashes in `Caddyfile` before sharing. New users default to viewer; administrators create projects and grant editor access. Configure encrypted project integrations with restricted database credentials, never an administrator login.
3. **Windmill:** log in as upstream's `admin@windmill.dev` with `changeme` and **immediately change that password**. Add your own trusted jobs. No jobs or schedules are installed. The worker has no engine socket and runs without privileged job isolation; do not accept untrusted job authors.

### Optional synthetic quickstart

After [provisioning the dedicated engine](#provision-the-dedicated-engine) and exporting `STACK_ENGINE_SOCKET`:

```sh
./scripts/quickstart --demo
```

This convenience script generates private credentials once, invokes ordinary Compose, loads the fictional dataset once using `casebook_publisher`, creates seven Metabase questions and a dashboard, and rotates Windmill's public initial password. It exits with services running. Repeating it reuses the data and named content. Choose the Podman wrapper with `COMPOSE_CLIENT=podman` if its compatible provider is installed. A fresh-clone run on an empty engine (no cached images) passed after the permission and engine-setup fixes: services, sign-in, sample dashboard and restart persistence. A run on a brand-new VM is still pending.

Inspect the generated `stack/.env` locally for `DEMO_ADMIN_PASSWORD`. Initial logins are `operator@example.test` for Metabase, `operator` for notebook sign-in, and `admin@windmill.dev` for Windmill. All three initially use the generated demo password; use distinct accounts and credentials for an adapted deployment. On setup failure, the script saves service logs to `.local-stack/failed-start.log`, stops the Compose services and retains data for diagnosis. It does not manage the engine service.

| Application | Local URL |
|---|---|
| Metabase | http://127.0.0.1:28080 |
| marimohub through Caddy | http://127.0.0.1:28082 |
| Windmill | http://127.0.0.1:28084 |

Stop notebook sessions through the hub before stopping services, because dynamic kernels are not Compose services. Then run:

```sh
docker compose --env-file stack/.env -f stack/compose.yaml down
```

Named volumes and credentials remain. Restart with the same start command. Do not remove volumes to rotate credentials.

### If the first start fails

PostgreSQL initializes only on an empty volume. If the very first start fails partway, the next start skips initialization and the databases are incomplete. Read `.local-stack/failed-start.log` and fix the cause, then:

- **Demo with nothing to keep:** `docker compose --env-file stack/.env -f stack/compose.yaml down --volumes`, then rerun the quickstart.
- **Anything with real data:** never use `--volumes`. Restore from backup, or have a database administrator apply the missing parts of `init.sql`.

## Optional identity

The [identity guide](/docs/identity.md) covers flat groups, measured synthetic joiner/mover/leaver behavior and the offboarding checklist. The [Keycloak + directory add-on](identity/README.md) is a separate, stock-image Compose override with no new host ports. It does not change this stack's default logins: ingress, app mappings and lifecycle controls are adopter work. A fresh-clone run of the public add-on passed sign-in, role, outsider and demotion checks.

## Enterprise patching

Follow the [enterprise operations guide](/docs/operations.md) for backup → reviewed tag/digest update → isolated upgrade test → promotion or coordinated restore. It includes measured image findings, SBOM/signature limits, enterprise registry and host-patching integration. The 2026-12-09 synthetic existing-data update to Caddy 2.11.9, Docker CLI 29.10.1, Windmill 1.905.0 and a refreshed PostgreSQL 17.12 image passed 61 checks, zero failures and one unchanged kernel production gate. A PostgreSQL dump restore passed before the upgrade; full application rollback was not needed or exercised. No automatic updater or new security service is bundled.

## Data, roles and persistence

`init.sql` runs only on an empty PostgreSQL volume. It creates separate application databases, `reporting.casebook` owned by `casebook_publisher`, and `reporting.analyst_sandbox` owned by `analyst_sandbox_writer`. The reader gets SELECT on new tables. The publisher is not a cluster superuser. The optional sample loader uses that publisher role over the PostgreSQL container's local socket; no database port is published.

The sample generator uses in-memory DuckDB and emits one transaction with COPY rows, keys, count checks and a fixture manifest. It requires no database extension or custom image. Quickstart loads it only if the manifest is absent. Manually running its SQL replaces its managed reporting tables: never target real records.

Named volumes hold PostgreSQL, SeaweedFS objects, notebook projects and replaceable worker cache. Back up the lake index and its object files consistently, plus reporting, projects and encryption keys. An isolated PostgreSQL dump restore has passed with synthetic data; complete coordinated object/project/identity restoration and blank-host recovery remain untested. Changing `.env` alone does not change passwords stored in an existing database or application.

### Recommended lake path and alternatives

Compose creates the `lake` bucket through stock SeaweedFS mini mode and a separate `lake_index` database owned by `lake_writer`. The S3 credential file grants access only to that bucket. SeaweedFS is on an internal lake network, with no host-published ports; only the Windmill worker joins it. The worker also joins the default network for runtime package and HTTPS extension downloads. Notebook kernels do not join either network and their PostgreSQL rules exclude the lake index.

The optional [Windmill lake example](examples/windmill/README.md) loads only the public vendor assurance, access review and policy attestation fixture, then publishes with `casebook_publisher`. **The load-once quickstart is retained** and bypasses the lake. No job or schedule is automatically installed. DuckLake runs as a DuckDB extension in the worker, not a separate service.

Storage alternatives are **MinIO or any S3 service**; history can use **plain PostgreSQL tables instead of a lake**; scheduler alternatives are **n8n or Dagster**, with Windmill the default. Alternatives require separate setup and acceptance. SeaweedFS mini mode is a single-node example, not high availability.

For an existing deployment, do not delete volumes: add new unique `LAKE_PASSWORD`, `S3_ACCESS_KEY` and `S3_SECRET_KEY` values to the private environment and have the database administrator create `lake_writer` and `lake_index` with the restrictions in `init.sql`. Initialization SQL runs only on an empty volume; there is no automatic migration.

The stock notebook image includes ConnectorX for reads from PostgreSQL without downloads. The [vendor-match notebook](/examples/vendor-match/README.md) uses that path. Database-writing libraries are an adopter choice, not baked into a custom image here. The sandbox writer role permits derived tables, but a ready-made offline write workflow is not included.

## Verification and production gates

**Runtime acceptance on a clean host is pending.** Validate service health, database permissions, sign-in, notebook networking, sample loading and initial password rotation before relying on this example.

- Kernels join an internal network whose only infrastructure member is PostgreSQL. `pg_hba.conf` admits that subnet only to the reporting database as reader or sandbox writer. Change the subnet in both it and Compose together. Kernels can still reach one another.
- **Production remains blocked on dynamic kernel PID caps and no-new-privileges.** Service limits do not constrain child kernels. Verify each running kernel's process maximum and privilege protections; engine defaults are not proof.
- The hub's engine socket is powerful. The upstream proxy mode assumes trusted authors, not hostile-code isolation. Offboarding requires session termination as well as account suspension.
- Remote HTTPS, web firewall, directory sign-in, real sources, future upgrades and complete restore require separate validation; the bounded synthetic patch drill is not blanket compatibility evidence.

Run `./scripts/quickstart --check` for parsing, graph/export consistency, source syntax and links without starting containers. CI also checks synthetic fixture relationships. See [security status](/docs/security-status.md) and [third-party terms](/NOTICE).
