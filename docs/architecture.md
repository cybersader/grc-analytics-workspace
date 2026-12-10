---
title: Architecture
description: Containers, access choices, data paths and optional integrations for the workspace.
tags:
  - architecture
  - overview
---

# Architecture

The workspace separates **data preparation** from **analysis**. A team adopting this pattern should publish validated, stable reporting tables, then let analysis tools read those tables instead of handing every notebook administrative access to source systems. See [deployment targets and VM sizing](deployment-targets.md) for host and hypervisor guidance.

## Architecture diagrams

Open the [full-screen expanded diagram](https://cybersader.github.io/grc-analytics-workspace/architecture.html) in its own view, or inspect the overview and detailed diagrams inline below (light and dark variants switch with the site theme).

### Overview

<div class="kb-diagram-light">

![GRC Analytics Workspace overview diagram (light)](assets/workspace-architecture-light.svg)

</div>
<div class="kb-diagram-dark">

![GRC Analytics Workspace overview diagram (dark)](assets/workspace-architecture-dark.svg)

</div>

### Full system and credential paths

<div class="kb-diagram-light">

![GRC Analytics Workspace detailed architecture diagram (light)](assets/architecture-full-light.svg)

</div>
<div class="kb-diagram-dark">

![GRC Analytics Workspace detailed architecture diagram (dark)](assets/architecture-full-dark.svg)

</div>

## Sample data (included)

1. `fixtures/synthetic/seed.sql` deterministically invents source records and derived findings.
2. `scripts/publish_demo.py` runs that fixture in memory using DuckDB 1.4.4. It generates a PostgreSQL transaction with row-count checks, keys, relations and a publication manifest. Quickstart executes it only when `casebook.publish_status` is absent.
3. PostgreSQL stores reports in `reporting.casebook`. `casebook_reader` can read but not change them. `analyst_sandbox_writer` can read reports and create derived tables in `reporting.analyst_sandbox`.
4. Metabase connects with `casebook_reader`. The setup script creates seven saved questions and a dashboard. Use the visual builder for custom pivots.
5. marimohub starts Python kernels on an internal network. The example notebook uses an explicitly configured restricted database integration and reads through stock ConnectorX. The sandbox schema allows derived tables, but writing requires an adopter-supplied client.

The publisher labels its source with a fixed fixture revision and cutoff. It does not claim a live source snapshot or current source freshness. Demo publication replaces its managed tables within a single transaction if invoked manually; never run it against real reporting data.

## Applications and storage

- **SeaweedFS + DuckLake is the recommended default for lake history.** DuckLake is a DuckDB extension: its index is in PostgreSQL and its Parquet files are on SeaweedFS over S3. It is not a separate server.
- PostgreSQL has separate databases for the lake index, reports, Metabase state and Windmill state.
- SeaweedFS uses a persistent object volume and an internal network joined only by the worker. It has no published host port.
- marimohub stores projects in a persistent volume. The bundled Caddy gate authenticates notebook requests and replaces forwarded identity headers.
- The dedicated rootless Podman engine manages this stack and its dynamic kernels only. Only the hub receives the engine socket; it remains a powerful credential. Rootless Docker passed service/data checks but still has a notebook-networking blocker; a shared or rootful Docker socket is not an alternative.
- Windmill provides an empty job scheduler and worker: add your own jobs. No source connections or recurring jobs are bundled.
- The only custom image piece is a four-line recipe adding the Docker CLI to the hub; the notebook and worker images stay stock.

## Access choices

Analysts' browsers can be on the deployment host or on other devices. The starter binds published ports to that host's loopback only. An adopter can instead configure and validate access through a LAN, Tailscale or another VPN, or a reverse proxy. Home-lab examples include Nginx Proxy Manager and Caddy; team examples include Traefik or an existing web firewall. These options are not exclusive categories, and a reverse proxy alone is not a web application firewall.

The password gate is the default sign-in method; the starter provisions one operator, not a complete multi-person account lifecycle. The [optional identity guide](/docs/identity.md) describes the lab-tested Keycloak + directory pattern: native OIDC for marimohub, LDAP for Metabase, manual Windmill roles. The public [services-only add-on](/stack/identity/README.md) leaves ingress and app mappings to the adopter. Entra ID, Okta and Authelia appear as alternative option chips; they are not configured integrations. Authelia cannot broker upstream OIDC. Default logins remain unchanged.

## Recommended lake path and optional job

Windmill is the default scheduler. The [optional example job](/stack/examples/windmill/README.md) is **code you own**, not a maintained ingestion framework. It loads the public synthetic fixture into DuckLake, reads committed Parquet on a fresh connection, then publishes the managed reporting tables in one PostgreSQL transaction. Runtime acceptance on a clean host is pending. The **load-once setup path remains**: it publishes directly without using the lake.

The worker uses **S3 API, access key** to reach SeaweedFS, **PostgreSQL, lake index login** to reach `lake_index`, and **PostgreSQL COPY/INSERT, publisher login** to publish reporting. Notebook and Metabase credentials do not receive the lake credentials. Stock workers download Python packages and DuckDB extensions over HTTPS at runtime; egress is required. Lake and reporting commits are separate, so a failed publication can leave an unpublished lake snapshot.

Your own jobs could pull real sources and validate records, but no jobs, schedules or source credentials are installed. Generic API-token, webhook and optional write-back journeys remain examples only.

Alternative chips show **MinIO or any S3 service** instead of SeaweedFS, **plain PostgreSQL tables instead of a lake**, **n8n or Dagster** instead of Windmill, and extra notebook or BI tools. These are **options, not included or tested**; setup, licensing and acceptance belong to the adopter.

## Sandbox launcher choices

The upstream [compute reference for the pinned marimohub v0.7.3 release](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/compute.md) lists Docker, Podman and Kubernetes backends, selected as `docker`, `podman` and `kubernetes`. The [project README](https://github.com/marimo-team/marimohub) also lists these providers; checked 2026-12-08.

- **Rootless Podman (default):** what this repository configures, using the Docker-compatible API through its dedicated engine. Configuration is not a claim of verified kernel isolation.
- **Rootless Docker (lab-tested, notebook blocked):** [Docker results](/stack/README.md#docker-instead-of-podman) cover healthy services and successful data publication, but internal-only kernel networks do not provide the published ports required by the pinned hub. Do not drop network isolation as a workaround. RootlessKit networking is not Podman's per-container pasta mode.
- **Kubernetes (option, for larger teams):** supported upstream for kernel pods in an operator-managed cluster; not configured or tested here.

`scripts/quickstart` remains Podman-only and refuses `STACK_ENGINE=docker` before startup. A full Docker notebook path requires upstream direct-container routing or separately reviewed network enforcement; Kubernetes remains adoption work. The **kernel-hardening TO DO applies to every choice**: inspect each actual kernel's capabilities, process cap and no-new-privileges. Docker has a daemon no-new-privileges default but no equivalent default PID cap or capability-drop setting; its per-user `nproc` limit is not a substitute. An upstream backend listing does not establish isolation.

## Test status and boundaries

Runtime acceptance on a clean host is pending. Diagram `to-do` states refer to adoption acceptance.

Compose limits apply to declared containers, not automatically to dynamic notebook kernels. Verify effective kernel process caps and `no-new-privileges` before production use. Kernel-to-kernel separation, directory sign-in, remote ingress and backup recovery also require independent testing. See [security status](/docs/security-status.md).

## Architecture diagrams and knowledge base

The [full-screen expanded diagram](https://cybersader.github.io/grc-analytics-workspace/architecture.html) shows containers, credential journeys, protocols and the recommended SeaweedFS + DuckLake default, Windmill scheduler, optional example job and alternatives.

The reusable [architecture graph](architecture/architecture.json) is generated from the detailed SVG in `docs/architecture.html` by `python3 -I docs/build_architecture.py`. Every semantic box and connection has a stable `id` and `data-node` or `data-edge`; option chips are nodes, while decorative type/status badges and legend samples are notation. The JSON preserves labels, groups, type tags, details, acceptance status, bounds, parent boxes, endpoints, protocols and key notes. `to-do` includes configured but runtime-unverified components; none is marked `tested` merely because a diagram check passed. Edit the annotated SVG, not the generated JSON. Static checks enforce matching IDs in both directions and exact regenerated metadata.

The [README overview source](https://github.com/cybersader/grc-analytics-workspace/blob/main/docs/assets/workspace-architecture.html) is deliberately simplified. Regenerate both overview and full light/dark SVG exports with `python3 -I docs/assets/export_svg.py`. Both scripts use only Python's standard library, and CI checks the committed outputs.

GitHub Pages publishes this documentation as a Cyberbaser knowledge base (`publish.yml` and `.cyberbaser/site.yml`), projecting allowed Markdown and reachable assets into the pinned Quartz v4.5.2 renderer and publishing `docs/architecture.html` alongside it at `/architecture.html`. No workspace or runtime services are started during documentation builds.

The current quickstart executes publication locally: `scripts/publish_demo.py` emits transaction SQL from in-memory fixtures, and `scripts/quickstart` supplies it to `psql -U casebook_publisher -d reporting` via `compose exec -T postgres`. This non-superuser publisher owns the reporting schema. The bootstrap runs only when the publication manifest is absent; it is not a recurring job.
