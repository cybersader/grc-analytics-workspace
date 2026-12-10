---
title: GRC Analytics Workspace
description: A single-host blueprint for shared GRC analysis using Metabase, marimohub, PostgreSQL, SeaweedFS + DuckLake and Windmill.
cb-publish: true
slug: index
---

# GRC Analytics Workspace

A **blueprint for teams** that want a shared place to explore GRC data, investigate exceptions and write findings instead of passing around disconnected spreadsheets. Start on one Linux machine with synthetic data, then evaluate the pattern before adapting it.

Metabase provides visual questions, pivots, dashboards and written findings. marimohub adds Python notebooks for investigations that need code. PostgreSQL separates published reporting tables from derived notebook results. **SeaweedFS + DuckLake is the recommended default for lake history:** a PostgreSQL index plus Parquet on SeaweedFS over S3. Windmill is the default scheduler; add your own jobs or try the optional lake example.

**Experimental, synthetic data only. Not production-hardened.** Runtime acceptance on a clean host is pending. A team adopting this should complete the [hardening checklist](docs/security-status.md) and its own acceptance tests before using sensitive data or providing remote access.

## Architecture

<!-- architecture:start -->
<a href="https://cybersader.github.io/grc-analytics-workspace/architecture.html">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/workspace-architecture-dark.svg">
  <img alt="Open the detailed architecture. Analysts' browsers reach reports and Python investigations through a chosen access path, with optional Keycloak and directory identity shown separately from default logins. Shared reporting tables receive included sample data; the recommended DuckLake default combines a PostgreSQL index and Parquet on SeaweedFS, with Windmill jobs and alternatives shown separately." src="docs/assets/workspace-architecture-light.svg">
</picture>
</a>
<!-- architecture:end -->

**Sample data is included:** fake GRC records still load directly into reporting tables once at setup. **Windmill starts empty:** the [optional example job](stack/examples/windmill/README.md) demonstrates fixture → DuckLake → reporting, downloading its DuckDB extensions once, then reusing them from the worker cache. It is example code you own, not a maintained pipeline. Alternatives are MinIO or any S3 service for storage, plain PostgreSQL tables instead of a lake, and n8n or Dagster instead of Windmill; those integrations are not included or tested.

Explore the [documentation site](https://cybersader.github.io/grc-analytics-workspace/) or open the [standalone full-screen architecture diagram](https://cybersader.github.io/grc-analytics-workspace/architecture.html). The Pages knowledge base is built with Cyberbaser (`publish.yml`, `.cyberbaser/site.yml` and the pinned Quartz renderer) and stays static in production. [Architecture notes](docs/architecture.md) cover containers, data paths and access choices in detail.

## Documentation map

- **Architecture & sizing:** [Architecture overview](docs/architecture.md) | [Deployment targets and VM sizing](docs/deployment-targets.md) | [Diagram validation](docs/diagram-validation.md)
- **Setup & data:** [Setup and operations](stack/README.md) | [Synthetic practice data](fixtures/synthetic/README.md) | [Optional DuckLake Windmill job](stack/examples/windmill/README.md) | [Vendor-name matching notebook](examples/vendor-match/README.md)
- **Identity & governance:** [Optional identity and offboarding](docs/identity.md) | [Keycloak and directory add-on](stack/identity/README.md)
- **Security & operations:** [Security status and adoption checklist](docs/security-status.md) | [Enterprise patching and container security](docs/operations.md)

## What's included

- **One Compose file:** PostgreSQL, SeaweedFS, Metabase OSS, marimohub, its Caddy sign-in proxy, Windmill server/worker, plus a stock notebook image.
- **Recommended lake default:** DuckLake's PostgreSQL index and SeaweedFS Parquet storage, demonstrated by an optional Windmill job. No custom worker image or installed schedule.
- **Useful synthetic content:** 29 fictional vendors, 147 quarterly account reviews, 444 policy assignments and a small control-review CSV.
- **First-start content:** reporting tables, seven saved Metabase questions and a starter dashboard. A vendor-match notebook is included for manual import.
- **One custom piece:** a four-line hub image recipe adds the Docker CLI required by upstream marimohub. No custom notebook or worker image.
- **Generic security guidance:** documented limits rather than a claim of hardened isolation. [Enterprise operations](docs/operations.md) covers patch approvals, registry mirrors, image scans/SBOMs and recovery gates. A synthetic existing-data image upgrade passed 61 checks with zero failures; the kernel production gate remains.
- **Optional identity:** [group pattern, measured lab cutoffs and offboarding checklist](docs/identity.md), plus a [stock Keycloak + directory add-on](stack/identity/README.md). Public app wiring remains adopter-owned; default logins are unchanged.

This is an analysis pattern, not compliance certification, an evidence-approval system or a case-management product. Authorization, data separation and attribution requirements must be assessed by each adopter.

## Quickstart

**Current complete target:** native Linux, rootless Podman 5.8+, delegated cgroup v2, pasta, a Compose-v2-compatible client, Python 3 and [uv](https://docs.astral.sh/uv/). Prefer Docker for an existing standard or tooling? [Docker instead of Podman](stack/README.md#docker-instead-of-podman) explains the rootless Docker lab results and the unresolved notebook-networking blocker. The launcher remains Podman-only; a shared or rootful engine socket is never an acceptable substitute. Docker Desktop, macOS and WSL remain unvalidated.

Provision a dedicated rootless engine (a dedicated account plus Podman's user socket; copy-paste commands in [setup and operations](stack/README.md#provision-the-dedicated-engine)) and export `STACK_ENGINE_SOCKET`. Then, from the project directory:

```sh
./scripts/quickstart --demo
```

The optional quickstart generates unique credentials, uses ordinary Compose against that engine, builds only the hub add-on, loads fictional data once with a restricted publisher role, initializes sample Metabase content and replaces Windmill's public first-login password. Cold start requires downloads. It exits with services running; stopping and restarting are ordinary Compose operations. Plain Compose with manual app setup is also documented.

First-login credentials are in the locally generated `stack/.env`, readable only by the current user. Use `DEMO_ADMIN_PASSWORD` with:

| Application | Default address on the deployment host | Initial login |
|---|---|---|
| Metabase | http://127.0.0.1:28080 | `operator@example.test` |
| marimohub | http://127.0.0.1:28082 | `operator` |
| Windmill | http://127.0.0.1:28084 | `admin@windmill.dev` (upstream bootstrap identity) |

Do not share `.env`, publish these ports, or reuse these credentials outside the demo. See [setup and operations](stack/README.md) for prerequisites, data persistence and known limitations.

### Validate without starting services

```sh
./scripts/quickstart --check
```

This runs Compose parsing and dependency-free static checks. It neither starts an engine nor downloads packages. It does **not** prove runtime health, notebook isolation or fresh-install compatibility.

## First investigation

Open Metabase's **Synthetic investigations → Synthetic GRC reviews** dashboard. Inspect the **Past-due vendor reviews** question, compare assurance states, and browse `casebook.vendor_findings` to create a visual-builder question or pivot. Then inspect the quarterly access review queue and policy attestation progress by department. The reporting cutoff is fixed at **2026-12-03**, not today's date. The dataset and its illustrative rules are invented; they are not descriptions of any real deployment.

For Python, follow [the vendor-match example](examples/vendor-match/README.md). It generates a messy supplier list from the fictional data, matches names and explores pivots using the stock notebook image. Writing derived tables requires an adopter-supplied database client; the role and schema are provided.

## Resources and status

Plan for approximately **4 CPU cores, 16 GiB RAM and 40 GiB free disk** for small examples and one or two notebooks. These are planning estimates, not measured minimums. Notebook profiles request 1 CPU and 1 GiB each. A fresh-clone quickstart on an empty engine passed (services, sign-in, dashboard, restart persistence); a brand-new VM run is pending. Cold-cache downloads, the public example workflows, persistence and restore still need independent runtime verification. Processor-architecture support is not yet established.

## License and contributions

Original code, documentation and diagrams: [MIT License](LICENSE), copyright the grc-analytics-workspace contributors. Third-party software and artwork keep their own terms: see [NOTICE](NOTICE), particularly Metabase AGPL and Windmill's separately licensed published image. This repository references upstream images; it does not distribute their binaries or provide an exhaustive image license inventory.

Contributions should use synthetic data and include reproducible steps. Never submit credentials, real records, private endpoints or identifying screenshots. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
