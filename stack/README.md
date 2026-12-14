---
title: Setup and operations
description: Declarative Compose stack (7 base containers), runtime choices across Docker, Podman and Kubernetes, persistence and production gates.
tags:
  - setup
  - operations
---

# Setup and operations

Single-Compose blueprint declared in **[stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml)** running **7 always-on base containers** (`postgres`, `metabase`, `marimohub`, `signin` Caddy proxy, `seaweedfs`, `windmill-server`, and `windmill-worker`) plus **1 ephemeral `marimo-sandbox` container per active notebook session**. There is **no custom application code**: all images are stock OCI vendor images pinned by digest, and the 4-line [hub.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/hub.Dockerfile) simply follows `marimohub`'s upstream single-host recipe (copying the official `docker` CLI binary into stock `marimohub:0.7.3` plus a 1-line WebSocket `Origin` workaround for `0.7.3`). Windmill starts empty — see [the optional DuckLake example job](examples/windmill/README.md).

For enterprise VM rollout (cloud-init bootstrap, `./scripts/doctor` preflight, systemd reboot recovery, internal HTTPS ingress override, and WAF/IT intake sheets), see [Enterprise IT and InfoSec handoff](/docs/it-handoff.md).

## Container runtime choices (Docker, Podman, or Kubernetes)

You do **not** have to adopt Podman across your organization to run this architecture:

- **Docker shops:** All 7 base services are standard OCI images in Compose. Our turnkey `./scripts/quickstart --demo` defaults to rootless Podman only because of one narrow upstream quirk (`marimohub 0.7.3` needs a published kernel port on a no-egress `internal: true` bridge network — see [Docker instead of Podman](#docker-instead-of-podman)). On Docker, drop the two Podman `pasta:` lines and restrict kernel egress with host firewall rules instead of `internal: true`, or omit `marimohub`/`signin` if you only need Metabase + DuckLake + Windmill.
- **Kubernetes shops:** `marimohub` includes a native Kubernetes compute backend that launches kernel pods directly without Podman or a local container socket (see [deployment targets](/docs/deployment-targets.md)).
- **Turnkey single-VM starter (rootless Podman 5.8+):** Provides out-of-the-box `internal: true` kernel network isolation with `./scripts/quickstart --demo` and `stack/compose.yaml`.

## Starter prerequisites (turnkey Podman path)

- Native Linux, rootless **Podman 5.8+**, delegated cgroup v2, `pasta`, Compose v2 (`docker compose` or compatible `podman compose`), Python 3, `uv`, and `flock`.
- A **dedicated OS account and rootless Podman API socket** with `stack/containers.conf` applied before startup to drop default container capabilities (never supply a shared or system engine socket).
- Export `STACK_ENGINE_SOCKET` (and `DOCKER_HOST="unix://$STACK_ENGINE_SOCKET"` for Docker Compose, or `CONTAINER_HOST` for Podman CLI). Keep loopback ports `28080`, `28082`, and `28084` free.

### Provision the dedicated engine

Run once as an administrator:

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

Keep Podman's default storage path under `~/.local/share/containers/storage`: custom `--root`/`--runroot` stalls Podman health timers, and `./scripts/quickstart` rejects non-default stores. Allow ~4 vCPU, 16 GiB RAM, and 40 GiB disk. Note: `linger` + `podman.socket` does not auto-restart Compose containers on reboot; see [enterprise operations](/docs/operations.md).

### Docker instead of Podman

**Rootless Docker 29.7.2 booted all seven services and passed 48 data/sign-in checks, but notebooks failed (503):** Docker does not publish ports for `internal: true` bridge networks, while pinned `marimohub` requires a published kernel port ([Moby #53256](https://github.com/moby/moby/discussions/53256), [hub compute](https://github.com/marimo-team/marimohub/blob/v0.7.3/packages/compute-container/src/index.ts)). Never remove `internal: true` or mount a shared/rootful Docker socket. `./scripts/quickstart` stays Podman-only.

<details>
<summary>Docker setup and hardening details</summary>

For Docker-only environments (e.g., Debian 13 or Ubuntu 26.04 where distro Podman lags 5.8), use a dedicated rootless user via `dockerd-rootless-setuptool.sh install` and `~/.config/docker/daemon.json` with systemd cgroup v2 delegation (`DOCKER_BUILDKIT=0` / Podman `pasta:` Compose overrides do not apply; the lab used Docker's experimental `pasta`/implicit driver). Docker supports daemon-wide `"no-new-privileges": true`, **not** default per-container capability drops or `default-pids-limit` (`default-ulimits.nproc` limits per Linux user, not per container). A short-lived test kernel inherited `NoNewPrivs: 1` but retained Docker's default capability bounding set (`00000000a80425fb`) and `pids.max=38077`.

</details>

## Starting the stack

- **Clean start (no sample data):** Plain Compose (`docker compose --env-file stack/.env -f stack/compose.yaml up -d --build`, details below) starts all 7 base containers **completely empty** with no synthetic rows and Metabase's sample DB disabled.
- **Optional evaluation demo (`--demo`):** After provisioning the starter engine and exporting `STACK_ENGINE_SOCKET`, run `./scripts/quickstart --demo` if you want synthetic GRC records and a pre-seeded Metabase dashboard for testing:

```sh
./scripts/quickstart --demo
```

Quickstart generates `stack/.env` (`0600`), loads synthetic GRC records once via `casebook_publisher`, seeds Metabase's starter dashboard, and rotates Windmill's initial password (re-running is idempotent; use `COMPOSE_CLIENT=podman` if using `podman compose`). On first-run failure, it logs to `.local-stack/failed-start.log` and preserves data for inspection.

Use `DEMO_ADMIN_PASSWORD` from `stack/.env`:

| Application | Local URL | Initial login |
|---|---|---|
| Metabase | http://127.0.0.1:28080 | `operator@example.test` |
| marimohub (Caddy proxy) | http://127.0.0.1:28082 | `operator` |
| Windmill | http://127.0.0.1:28084 | `admin@windmill.dev` |

Stop active notebook sessions in marimohub before stopping services (dynamic kernels are outside Compose):

```sh
docker compose --env-file stack/.env -f stack/compose.yaml down
```

Named volumes and `stack/.env` persist across `down`/`up`. Do not delete volumes to rotate credentials.

### If the first start fails

PostgreSQL runs `init.sql` only against an empty data volume; partial first-start failures skip initialization on restart. Check `.local-stack/failed-start.log`, fix the cause, and either wipe disposable demo volumes (`docker compose --env-file stack/.env -f stack/compose.yaml down --volumes`) and rerun quickstart, or restore/apply missing `init.sql` statements manually when keeping real data.

<details>
<summary>Plain Compose with manual app setup (without quickstart)</summary>

1. Copy `stack/.env.example` to `stack/.env` (`0600`) and populate unique secrets (URL-safe DB passwords, hub session secret, 32-byte base64 hub KEK, 64-hex Metabase encryption key, and `caddy hash-password` bcrypt hash in single quotes). Ensure `chmod 0644 stack/init.sql stack/pg_hba.conf stack/Caddyfile stack/seaweedfs-s3.json`.
2. Export `DOCKER_BUILDKIT=0` and `COMPOSE_BAKE=false` for Podman's build endpoint, then run `docker compose --env-file stack/.env -f stack/compose.yaml up -d --build`.
3. **Metabase:** complete setup UI connecting to PostgreSQL host `postgres`, database `reporting`, user `casebook_reader`, schemas `casebook` and `analyst_sandbox`.
4. **marimohub:** sign in via `HUB_ADMIN_USER`, add named `Caddyfile` hashes before sharing, and configure encrypted DB integrations with restricted credentials (never admin logins).
5. **Windmill:** log in as `admin@windmill.dev` / `changeme` and rotate the password immediately. Do not allow untrusted job authors (no job sandboxing).

</details>

## Identity and patching

- **Optional identity:** see the [identity & offboarding guide](/docs/identity.md) and the [Keycloak + directory add-on](identity/README.md).
- **Upgrades, scans, and restore:** see [enterprise operations](/docs/operations.md) for the controlled upgrade workflow, tested PostgreSQL 17 restore procedure, and Trivy/Cosign evidence.

## Data, roles, and persistence

`init.sql` separates databases for Metabase, Windmill, `lake_index` (`lake_writer`), and `reporting` (`casebook` owned by `casebook_publisher`, `analyst_sandbox` owned by `analyst_sandbox_writer`, read-only `casebook_reader`). SeaweedFS uses an internal `lake` network joined only by the Windmill worker (`seaweedfs-s3.json` restricts keys to the `lake` bucket); notebook kernels cannot reach SeaweedFS or `lake_index`, and read `reporting` via ConnectorX as in the [vendor-match notebook](/examples/vendor-match/README.md).

<details>
<summary>DuckLake internals and upgrading an existing deployment</summary>

- **Recommended default vs alternatives:** SeaweedFS Mini + DuckLake (PostgreSQL index + Parquet over internal HTTP S3) is demonstrated in [the Windmill lake example](examples/windmill/README.md); MinIO/S3, plain PostgreSQL history, or n8n/Dagster are untested adopter choices. SeaweedFS Mini is single-node only.
- **Adding lake credentials to an existing deployment:** Do not delete volumes; add unique `LAKE_PASSWORD`, `S3_ACCESS_KEY`, and `S3_SECRET_KEY` to `stack/.env` and have a DBA create `lake_writer` and `lake_index` matching `init.sql`.
- **Backups:** Back up PostgreSQL dumps/roles, SeaweedFS object/filer state, hub projects, and `.env`/keys consistently; changing `.env` alone does not rotate existing DB/app passwords.

</details>

## Open production gates

- **Dynamic kernel limits:** Compose `pids_limit` and `no-new-privileges` do not automatically restrict hub-launched notebook containers; inspect real running kernels before production use.
- **Notebook separation & socket risk:** `marimohub` receives the dedicated engine socket and `proxy-header` mode assumes trusted authors. Kernels on `grc-stack-kernels` can reach one another and read injected credentials.
- **Additional acceptance work:** remote HTTPS/WAF ingress, enterprise IdP wiring, clean-VM reboot recovery, and coordinated full-stack disaster restore remain adopter gates. See [security status](/docs/security-status.md), [NOTICE](/NOTICE), and run `./scripts/quickstart --check` for dependency-free static checks.
