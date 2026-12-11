---
title: GRC Analytics Workspace
description: A single-host blueprint for shared GRC analysis using Metabase, marimohub, PostgreSQL, SeaweedFS + DuckLake and Windmill.
cb-publish: true
slug: index
---

<div class="kb-repo-hero" align="center">
  <img src="docs/assets/grcpp-logo.svg" alt="GRC++" width="96" height="96">
  <h1>GRC Analytics Workspace</h1>
  <p><strong>A single-host Compose blueprint for shared GRC analysis</strong><br>Metabase OSS, marimohub Python notebooks, PostgreSQL, SeaweedFS + DuckLake, and Windmill CE.</p>
  <p>
    <a href="https://cybersader.github.io/grc-analytics-workspace/"><img src="https://img.shields.io/badge/Docs-GitHub%20Pages-055296?style=flat-square&logo=githubpages&logoColor=white" alt="Documentation Site"></a>
    <a href="https://cybersader.github.io/grc-analytics-workspace/architecture.html"><img src="https://img.shields.io/badge/Diagram-Full%20Architecture-0865A5?style=flat-square" alt="Full Architecture Diagram"></a>
    <a href="https://github.com/cybersader/grc-analytics-workspace/actions/workflows/static.yml"><img src="https://github.com/cybersader/grc-analytics-workspace/actions/workflows/static.yml/badge.svg" alt="Static Checks"></a>
    <a href="https://github.com/cybersader/grc-analytics-workspace/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-599BD9?style=flat-square" alt="MIT License"></a>
    <img src="https://img.shields.io/badge/Runtime-Rootless%20Podman%205.8%2B-892CA0?style=flat-square&logo=podman&logoColor=white" alt="Rootless Podman 5.8+">
  </p>
</div>

**Quick jump:** [Documentation Site](https://cybersader.github.io/grc-analytics-workspace/) | [Full-Screen Diagram](https://cybersader.github.io/grc-analytics-workspace/architecture.html) | [Enterprise IT and InfoSec Handoff](docs/it-handoff.md) | [Setup and Operations](stack/README.md)

All application images are stock except a small `hub.Dockerfile` adding the Docker CLI and a one-line WebSocket `Origin` fix for `marimohub 0.7.3`.

> [!WARNING]
> **Experimental, synthetic data only.** Complete the [security checklist](/docs/security-status.md) and clean-VM acceptance before using sensitive data or exposing remote access.

## Architecture

<!-- architecture:start -->
<a href="https://cybersader.github.io/grc-analytics-workspace/architecture.html">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/workspace-architecture-dark.svg">
  <img alt="Open the detailed architecture. Analysts' browsers reach reports and Python investigations through a chosen access path, with optional Keycloak and directory identity shown separately from default logins. Shared reporting tables receive included sample data; the recommended DuckLake default combines a PostgreSQL index and Parquet on SeaweedFS, with Windmill jobs and alternatives shown separately." src="docs/assets/workspace-architecture-light.svg">
</picture>
</a>
<!-- architecture:end -->

Open the [documentation site](https://cybersader.github.io/grc-analytics-workspace/) or the [standalone full-screen diagram](https://cybersader.github.io/grc-analytics-workspace/architecture.html). The starter loads synthetic GRC tables once into PostgreSQL; Windmill starts empty, with an [optional DuckLake example job](stack/examples/windmill/README.md) demonstrating fixture → DuckLake (Parquet on SeaweedFS + PostgreSQL index) → reporting.

## Stack at a glance

| Layer | Component | Role | Default access |
|---|---|---|---|
| **BI & dashboards** | Metabase OSS | Shared GRC dashboards, pivot tables, and starter questions | `127.0.0.1:28080` |
| **Python notebooks** | marimohub + Caddy | Reactive Python investigations with isolated per-session kernels | `127.0.0.1:28082` |
| **Shared reporting DB** | PostgreSQL | Separated `reporting.casebook` (read-only), `analyst_sandbox`, and app state | Internal network only |
| **Lakehouse default** | DuckLake + SeaweedFS | PostgreSQL catalog (`lake_index`) + Parquet objects over S3 | Internal `lake` network only |
| **Job scheduler** | Windmill CE | Adopter-owned ETL/ingestion scripts and scheduled refreshes | `127.0.0.1:28084` |
| **Identity (optional)** | Keycloak + LDAP/OIDC | Optional SSO and directory group mapping add-on | [Identity guide](docs/identity.md) |

## Documentation map

| Area | Guides |
|---|---|
| **Architecture & sizing** | [Architecture overview](docs/architecture.md), [Deployment targets and VM sizing](docs/deployment-targets.md), [Enterprise IT and InfoSec handoff](docs/it-handoff.md) |
| **Setup & data** | [Setup and operations](stack/README.md), [Synthetic practice data](fixtures/synthetic/README.md), [Optional DuckLake Windmill job](stack/examples/windmill/README.md), [Vendor-name matching notebook](examples/vendor-match/README.md) |
| **Identity & governance** | [Optional identity and offboarding](docs/identity.md), [Keycloak and directory add-on](stack/identity/README.md) |
| **Security & operations** | [Security status and adoption checklist](docs/security-status.md), [Enterprise patching and container security](docs/operations.md) |

## Quickstart

**Target host:** native Linux with rootless Podman 5.8+, delegated cgroup v2, `pasta`, a Compose v2 client, Python 3, and [uv](https://docs.astral.sh/uv/). Using Docker instead? See [Docker lab results and the notebook blocker](stack/README.md#docker-instead-of-podman).

After [provisioning a dedicated `grcstack` user and Podman socket](stack/README.md#provision-the-dedicated-engine) and exporting `STACK_ENGINE_SOCKET`:

```sh
./scripts/quickstart --demo
```

This generates unique local credentials in `stack/.env` (mode `0600`), builds the hub add-on, loads the synthetic dataset once as `casebook_publisher`, seeds Metabase's starter questions and dashboard, and rotates Windmill's default password. Use `DEMO_ADMIN_PASSWORD` from `stack/.env` at:

| Application | Local URL | Initial login |
|---|---|---|
| Metabase | http://127.0.0.1:28080 | `operator@example.test` |
| marimohub | http://127.0.0.1:28082 | `operator` |
| Windmill | http://127.0.0.1:28084 | `admin@windmill.dev` |

Do not share `stack/.env`, publish these loopback ports directly, or reuse demo credentials outside evaluation. Full setup, persistence, and manual Compose steps are in [setup and operations](stack/README.md). To run static validation without containers or downloads, use `./scripts/quickstart --check`.

## First investigation

In Metabase, open **Synthetic investigations → Synthetic GRC reviews** (fixed cutoff **2026-12-03**) to inspect past-due vendor reviews, quarterly access review queues, and policy attestation progress across `casebook`. For Python investigations, follow [the vendor-match example](examples/vendor-match/README.md).

## Resources, license, and contributions

Plan around **4 CPU cores, 16 GiB RAM, and 40 GiB free disk** for small examples and one or two notebooks. A fresh-clone Podman quickstart and a 61-check existing-data upgrade passed on synthetic data; a clean-VM reboot and disaster-restore drill plus dynamic-kernel hardening (`pids_limit` and `no-new-privileges`) remain open.

Original code, docs, and diagrams are under the [MIT License](LICENSE); third-party image licenses (including Metabase AGPL and Windmill) are noted in [NOTICE](NOTICE). Use only synthetic data and follow [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
