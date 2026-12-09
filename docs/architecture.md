---
title: Architecture
description: Containers, access choices, data paths and optional integrations for the workspace.
draft: true
---

# Architecture

The workspace separates **data preparation** from **analysis**. A team adopting this pattern should publish validated, stable reporting tables, then let analysis tools read those tables instead of handing every notebook administrative access to source systems.

## Sample data (included)

1. `fixtures/synthetic/seed.sql` deterministically invents source records and derived findings.
2. `scripts/publish_demo.py` runs that fixture in memory using DuckDB 1.4.4. It generates a PostgreSQL transaction with row-count checks, keys, relations and a publication manifest. Quickstart executes it only when `casebook.publish_status` is absent.
3. PostgreSQL stores reports in `reporting.casebook`. `casebook_reader` can read but not change them. `analyst_sandbox_writer` can read reports and create derived tables in `reporting.analyst_sandbox`.
4. Metabase connects with `casebook_reader`. The setup script creates seven saved questions and a dashboard. Use the visual builder for custom pivots.
5. marimohub starts Python kernels on an internal network. The example notebook uses an explicitly configured restricted database integration and reads through stock ConnectorX. The sandbox schema allows derived tables, but writing requires an adopter-supplied client.

The publisher labels its source with a fixed fixture revision and cutoff. It does not claim a live source snapshot or current source freshness. Demo publication replaces its managed tables within a single transaction if invoked manually; never run it against real reporting data.

## Applications and storage

- PostgreSQL has separate databases for reports, Metabase state and Windmill state.
- marimohub stores projects in a persistent volume. The bundled Caddy gate authenticates notebook requests and replaces forwarded identity headers.
- The dedicated rootless Podman engine manages this stack and its dynamic kernels only. Only the hub receives the engine socket; it remains a powerful credential.
- Windmill provides an empty job scheduler and worker: add your own jobs. No source connections or recurring jobs are bundled.
- The only custom image piece is a four-line recipe adding the Docker CLI to the hub; the notebook and worker images stay stock.

## Access choices

Analysts' browsers can be on the deployment host or on other devices. The starter binds published ports to that host's loopback only. An adopter can instead configure and validate access through a LAN, Tailscale or another VPN, or a reverse proxy. Home-lab examples include Nginx Proxy Manager and Caddy; team examples include Traefik or an existing web firewall. These options are not exclusive categories, and a reverse proxy alone is not a web application firewall.

The password gate is the default sign-in method; the starter provisions one operator, not a complete multi-person account lifecycle. Add named accounts before shared use. OIDC through Authentik, Keycloak or an existing identity provider is an untested option. Metabase has its own application login. Alternative network, ingress and directory integrations are not configured or tested by this starter.

## Your jobs and optional add-ons

Your own jobs could pull records, validate them, and publish stable reporting tables with a restricted publisher role. The diagram keeps generic API-token, webhook and optional write-back journeys as examples only. No jobs, schedules or source credentials are installed.

Optional chips preserve alternatives without implying deployment: object storage (SeaweedFS or MinIO), load history (DuckLake), job schedulers (n8n or Dagster), and extra notebook or BI tools. These are **options, not included or tested**; setup, licensing and acceptance belong to the adopter.

## Sandbox launcher choices

The upstream [compute reference for the pinned marimohub v0.7.3 release](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/compute.md) lists Docker, Podman and Kubernetes backends, selected as `docker`, `podman` and `kubernetes`. The [project README](https://github.com/marimo-team/marimohub) also lists these providers; checked 2026-12-08.

- **Rootless Podman (default):** what this repository configures, using the Docker-compatible API through its dedicated engine. Configuration is not a claim of verified kernel isolation.
- **Docker Engine (option):** supported upstream, but not configured or tested by this starter launcher.
- **Kubernetes (option, for larger teams):** supported upstream for kernel pods in an operator-managed cluster; not configured or tested here.

These are architecture choices, not extra modes of `scripts/quickstart`. Alternative provider credentials, networking and deployment configuration remain adoption work. The **process-cap and no-new-privileges TO DO applies to every choice**: configure the provider's equivalent controls and inspect each actual running kernel. An upstream compute-backend listing does not establish process limits, privilege protection or isolation.

## Test status and boundaries

Runtime acceptance on a clean host is pending. Diagram `to-do` states refer to adoption acceptance.

Compose limits apply to declared containers, not automatically to dynamic notebook kernels. Verify effective kernel process caps and `no-new-privileges` before production use. Kernel-to-kernel separation, directory sign-in, remote ingress and backup recovery also require independent testing. See [security status](security-status.md).

## Static architecture pages

The [fully expanded diagram](architecture.html) shows containers, credential journeys, protocols and the empty Windmill scheduler and optional add-ons.

**Later:** an animated, interactive architecture view is planned for a future documentation site; this release contains static diagrams only.

The reusable [architecture graph](architecture/architecture.json) is generated from the detailed SVG by `python3 -I docs/build_architecture.py`. Every semantic box and connection has a stable `id` and `data-node` or `data-edge`; option chips are nodes, while decorative type/status badges and legend samples are notation. The JSON preserves labels, groups, type tags, details, acceptance status, bounds, parent boxes, endpoints, protocols and key notes. `to-do` includes configured but runtime-unverified components; none is marked `tested` merely because a diagram check passed. Edit the annotated SVG, not the generated JSON. Static checks enforce matching IDs in both directions and exact regenerated metadata.

The [README overview source](assets/workspace-architecture.html) is deliberately simplified. Regenerate both overview and full light/dark SVG exports with `python3 -I docs/assets/export_svg.py`. Regenerate the security page from its Markdown with `python3 -I docs/build_pages.py`. Both use only Python's standard library, and CI checks the committed outputs.

GitHub Pages publishes the committed `docs/` directory using the official upload/deploy actions; it starts no workspace and performs no site build. A repository administrator must select **Settings → Pages → Build and deployment → Source: GitHub Actions**. Then a push changing `docs/` on `main`, or a manual run of **Publish static documentation**, publishes the site. This commit does not enable Pages or deploy anything by itself.

The current quickstart executes publication locally: `scripts/publish_demo.py` emits transaction SQL from in-memory fixtures, and `scripts/quickstart` supplies it to `psql -U casebook_publisher -d reporting` via `compose exec -T postgres`. This non-superuser publisher owns the reporting schema. The bootstrap runs only when the publication manifest is absent; it is not a recurring job.
