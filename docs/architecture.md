---
title: Architecture
description: Containers, access choices, data paths and optional integrations for the workspace.
tags:
  - architecture
  - overview
---

# Architecture

The workspace separates **data preparation** from **analysis**: Windmill jobs publish validated reporting tables into PostgreSQL (`reporting.casebook`), and Metabase and marimohub notebooks query those tables instead of holding administrative credentials to source systems. See [deployment targets and VM sizing](deployment-targets.md) for host and hypervisor guidance.

## System diagram

Open the [full-screen expanded diagram](https://cybersader.github.io/grc-analytics-workspace/architecture.html) in its own tab, or inspect it inline below (switches automatically between light and dark themes).

<div class="kb-diagram-light">

![GRC Analytics Workspace detailed architecture diagram (light)](assets/architecture-full-light.svg)

</div>
<div class="kb-diagram-dark">

![GRC Analytics Workspace detailed architecture diagram (dark)](assets/architecture-full-dark.svg)

</div>

<details>
<summary>Simplified overview diagram</summary>

<div class="kb-diagram-light">

![GRC Analytics Workspace overview diagram (light)](assets/workspace-architecture-light.svg)

</div>
<div class="kb-diagram-dark">

![GRC Analytics Workspace overview diagram (dark)](assets/workspace-architecture-dark.svg)

</div>

</details>

## Sample data flow

1. `fixtures/synthetic/seed.sql` deterministically generates fictional vendor, access-review, and policy-attestation records.
2. `scripts/publish_demo.py` evaluates that fixture in memory with DuckDB 1.4.4 and runs one PostgreSQL transaction when `casebook.publish_status` is absent.
3. PostgreSQL keeps `reporting.casebook` (owned by `casebook_publisher`, read-only to `casebook_reader`) separate from `reporting.analyst_sandbox` (`analyst_sandbox_writer`).
4. Metabase reads via `casebook_reader` with seven starter questions and one dashboard.
5. marimohub runs Python kernels on an internal network; the example notebook reads reporting tables via an explicit encrypted `GRC_REPORTING_PG` integration and ConnectorX.

Running `publish_demo.py` manually replaces its managed reporting tables in one transaction; never point it at real data.

## Applications, storage, and access

- **Recommended lake default:** **SeaweedFS + DuckLake** — DuckLake runs as a DuckDB extension inside the Windmill worker, storing its catalog in PostgreSQL (`lake_index`, owned by `lake_writer`) and Parquet objects in SeaweedFS over S3. Only the Windmill worker joins SeaweedFS's internal network; SeaweedFS has no published host port.
- **Database isolation:** PostgreSQL separates databases for `lake_index`, `reporting`, Metabase state, and Windmill state.
- **Notebooks and sign-in:** marimohub stores projects in a persistent volume and fronts requests with a Caddy basic-auth proxy that strips and replaces forwarded identity headers. The hub mounts the dedicated rootless Podman socket to spawn dynamic kernels (the only custom piece is a small `hub.Dockerfile` adding the Docker CLI and preserving the WebSocket `Origin` header for `marimohub 0.7.3`; notebook and worker images stay stock).
- **Access & identity:** Published ports bind to loopback by default; remote deployments need an HTTPS reverse proxy or VPN/tailnet (with WebSockets preserved and backend bypasses blocked). The [optional identity guide](/docs/identity.md) and [Keycloak + directory add-on](/stack/identity/README.md) cover LDAP for Metabase OSS, native OIDC for marimohub, and manual role assignment in Windmill CE.

## Optional lake job and alternatives

Windmill starts empty. The [optional DuckLake example job](/stack/examples/windmill/README.md) is adopter-owned example code that loads the public fixture into DuckLake, reads committed Parquet on a fresh connection, and refreshes `reporting.casebook` in one PostgreSQL transaction. Because lake ingestion and reporting publication are separate commits, a failed publish can leave an unpublished lake snapshot until retried. Stock workers require outbound HTTPS on first run to download Python packages and DuckDB extensions (cached afterward in `worker-cache`).

Diagram alternative chips (**MinIO/S3**, **plain PostgreSQL tables**, **n8n/Dagster**, **Entra ID/Okta/Authelia**) are unconfigured options for adopters, not bundled integrations. Authelia cannot broker an upstream OIDC provider.

## Sandbox launcher choices and open gates

Pinned marimohub v0.7.3 supports `podman`, `docker`, and `kubernetes` backends ([upstream compute docs](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/compute.md)):

- **Rootless Podman (default):** complete local path via the dedicated rootless socket.
- **Rootless Docker (lab-tested, notebooks blocked):** core services and DuckLake passed, but Docker does not publish container ports on `internal: true` networks while the pinned hub requires a published port ([Docker lab notes](/stack/README.md#docker-instead-of-podman)). Do not drop network isolation as a workaround.
- **Kubernetes:** supported upstream for larger teams running pods instead of a local engine socket.

**Open production gate:** Compose resource and privilege limits do not apply automatically to hub-spawned dynamic kernels. Verify enforced per-kernel `pids_limit`, `NoNewPrivs`, kernel-to-kernel isolation, identity revocation, and clean-VM restore before sensitive use; see [security status](/docs/security-status.md).

<details>
<summary>Diagram sources and regeneration</summary>

- Full diagram HTML source: `docs/architecture.html` (published standalone at `/architecture.html`).
- Simplified overview HTML source: [workspace-architecture.html](https://github.com/cybersader/grc-analytics-workspace/blob/main/docs/assets/workspace-architecture.html).
- Export light/dark SVGs with `python3 -I docs/assets/export_svg.py` and regenerate the [architecture graph JSON](architecture/architecture.json) with `python3 -I docs/build_architecture.py` after editing `docs/architecture.html`.
- GitHub Pages builds this knowledge base via Cyberbaser (`publish.yml`, `.cyberbaser/site.yml`, pinned Quartz v4.5.2) and copies `docs/architecture.html` to `/architecture.html` without starting runtime services.

</details>
