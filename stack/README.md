# Setup and operations

This is a native-Linux, single-machine synthetic starter. It uses a **dedicated rootless Podman engine** so the notebook hub never receives a general-purpose engine socket. The `docker compose` command is only the client of that private engine. Docker Engine, Docker Desktop, macOS and WSL are not supported by this launcher and have not been tested.

## Prerequisites

- Native Linux, a non-root user, delegated cgroup v2, Podman 5.8 or newer and pasta networking.
- Docker CLI with Compose v2 or newer. A Docker daemon is not required.
- Bash, Python 3, uv, `flock`, `ss`, `sha256sum` and standard core utilities.
- A private user `XDG_RUNTIME_DIR`, normally provided by the login session.
- Network access for package, image and extension downloads on cold start.
- Free local ports 18277, 18280, 18282 and 18283. The initial recipe intentionally uses fixed ports; changing one requires updating app URLs, the proxy and setup script together.

A planning allowance is 4 cores, 16 GiB RAM and 40 GiB free disk. This is not a measured minimum. No CPU-architecture support matrix has been established. Rootless storage/network configuration and resource delegation vary between Linux installations; a passing static check is not a compatibility certification.

## Start and stop

From the project directory, run `./scripts/quickstart --demo` and keep that terminal open. Ctrl-C stops this stack and its dynamic kernels, but retains volumes and credentials. Rerun the same command to resume. Never stop the engine by deleting its socket or storage directory while it is running.

The launcher:

1. Checks runtime prerequisites, exclusive launcher lock and port collisions.
2. Creates `stack/.env` with mode 0600 and unique random credentials. Existing credentials are preserved; placeholders and broad file permissions are rejected.
3. Starts a separate Podman API service with storage beneath `.local-stack/store` and a runtime socket derived from the current checkout location. It does not switch the system's container context.
4. Builds the hub and kernel images with bounded CPU/memory, then starts the Compose services and waits for health.
5. Loads the synthetic dataset only if the publication manifest does not exist. Existing demo reports and notebook work are not silently replaced on restart.
6. Initializes Metabase, reuses named demo content and rotates Windmill's public bootstrap password. If setup fails, startup fails and services are stopped; persistent data remains for diagnosis and retry.

Inspect `stack/.env` locally for `DEMO_ADMIN_PASSWORD`. Initial logins are `operator@example.test` for Metabase, `operator` for notebook sign-in, and Windmill's documented bootstrap identity `admin@windmill.dev`. The last address identifies upstream software, not a person. All three use the generated demo password initially; use distinct accounts and credentials when adapting the blueprint.

Do not run bare `docker compose up`: without the dedicated engine, prepared credentials and built images it is not equivalent to this launcher. Never point `STACK_ENGINE_SOCKET` at a system-wide engine socket. The socket conveys control over this dedicated engine and is a significant trust boundary.

## What persists

The dedicated engine's named volumes hold PostgreSQL databases, notebook projects, object storage and worker cache. `stack/.env` contains database passwords and encryption keys. `.local-stack` and `.env` are ignored by Git; neither belongs in an issue attachment or source archive.

Back up the database, notebook storage, object store and encryption keys consistently. File-copying live database storage is not a backup procedure. Restore to an empty machine and verify queries and notebooks before relying on backups. A tested backup/restore utility is not included.

Deleting `.env` does not reset an existing database. Changing a password in `.env` alone does not change its stored application or database counterpart. There is deliberately no automatic destructive reset command.

## Data and application setup

`publish_demo.py` compiles the synthetic fixture into transactional PostgreSQL SQL with primary keys, foreign keys, count checks and restricted grants. Its publication metadata describes a fixture revision, not a live source lake snapshot. The quickstart does not republish after first initialization. Manual invocation replaces all its managed `casebook` tables; do not aim it at real data.

Metabase receives a SELECT-only connection, three table questions and a dashboard. Create visual-builder questions from the tables for interactive pivots. Notebook source is supplied in `examples/vendor-match`; its restricted integration and import are manual. No recurring extraction/ingestion job is installed in Windmill. The stack's lake database and object store are building blocks, not a populated lake pipeline.

## Verification and limits

`./scripts/quickstart --check` uses the non-secret `.env.example` for Compose parsing and checks source syntax, fixture shape, SVGs and links. CI also checks deterministic source counts and publisher keys using DuckDB. Neither starts the stack.

The public launcher, first-login setup, kernel routing, restart persistence and complete clean-host behavior still require runtime acceptance. Dynamic notebook PID limits and `no-new-privileges` remain gaps; do not infer them from the hub's Compose limits. See [security status](../docs/security-status.md). Review [third-party terms](../NOTICE), especially the published Windmill image, before commercial or hosted use.
