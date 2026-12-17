---
title: GRC Analytics Workspace
description: Shared dashboards, repeatable GRC checks, and Python notebooks. Deploy on one Linux VM (Compose) or Kubernetes (plain YAML, zero Helm).
cb-publish: true
slug: index
---

<div class="kb-repo-hero" align="center">
  <img src="docs/assets/grcpp-logo.svg" alt="GRC++" width="96" height="96">
  <h1>GRC Analytics Workspace</h1>
  <p><strong>Shared dashboards, repeatable GRC checks, and Python notebooks</strong><br>7 steady containers (Metabase OSS, marimohub + Caddy, PostgreSQL, SeaweedFS + DuckLake, Windmill CE) plus 1 ephemeral kernel per active notebook — deployable on one Linux VM (Compose) or Kubernetes (plain YAML, zero Helm).</p>
  <p>
    <a href="https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml"><img src="https://img.shields.io/badge/Compose-7%20Base%20Containers-055296?style=flat-square&logo=docker&logoColor=white" alt="Compose File: 7 Base Containers"></a>
    <a href="https://cybersader.github.io/grc-analytics-workspace/"><img src="https://img.shields.io/badge/Docs-GitHub%20Pages-0865A5?style=flat-square&logo=githubpages&logoColor=white" alt="Documentation Site"></a>
    <a href="https://cybersader.github.io/grc-analytics-workspace/architecture.html"><img src="https://img.shields.io/badge/Diagram-Full%20Architecture-0865A5?style=flat-square" alt="Full Architecture Diagram"></a>
    <a href="https://github.com/cybersader/grc-analytics-workspace/actions/workflows/static.yml"><img src="https://github.com/cybersader/grc-analytics-workspace/actions/workflows/static.yml/badge.svg" alt="Static Checks"></a>
    <a href="https://github.com/cybersader/grc-analytics-workspace/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-599BD9?style=flat-square" alt="MIT License"></a>
  </p>
</div>

**Quick jump:** [Compose File (`stack/compose.yaml`)](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml) | [Kubernetes (Plain YAML, Zero Helm)](k8s/README.md) | [Documentation Site](https://cybersader.github.io/grc-analytics-workspace/) | [Full-Screen Diagram](https://cybersader.github.io/grc-analytics-workspace/architecture.html) | [Enterprise IT and InfoSec Handoff](docs/it-handoff.md) | [Setup and Operations](stack/README.md)

**Zero custom application code.** Every service runs a stock, digest-pinned upstream OCI vendor image unchanged except `marimohub`, which uses a small upstream-recipe wrapper ([stack/hub.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/hub.Dockerfile) for single-host Compose, or [k8s/hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/hub-k8s.Dockerfile) for Kubernetes).

> [!NOTE]
> **Reference deployment blueprint.** Plain `stack/compose.yaml` and `k8s/` start empty for your own GRC data. Designed to stay **internal-only** (private LAN/subnet, VPN, or internal HTTPS proxy — no public internet exposure required). Before loading sensitive data, review the [security checklist](docs/security-status.md) and [IT handoff](docs/it-handoff.md).

## Architecture

<!-- architecture:start -->
<a href="https://cybersader.github.io/grc-analytics-workspace/architecture.html">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/workspace-architecture-dark.svg">
  <img alt="Open the detailed architecture. 7 always-on base containers in stack/compose.yaml plus 1 ephemeral kernel per active notebook: analysts' browsers connect over HTTPS with optional SSO (Entra ID, Okta, Active Directory, or Keycloak) to Metabase OSS (1 container) and marimohub + Caddy (2 containers plus 1 per session), backed by PostgreSQL 17 (1 container), Windmill server and worker (2 containers), and DuckLake + SeaweedFS S3 (1 container). Plain Compose starts completely empty with no sample data." src="docs/assets/workspace-architecture-light.svg">
</picture>
</a>
<!-- architecture:end -->

Open the [documentation site](https://cybersader.github.io/grc-analytics-workspace/) or the [standalone full-screen diagram](https://cybersader.github.io/grc-analytics-workspace/architecture.html). **Plain `stack/compose.yaml` starts completely empty** (zero sample tables, zero jobs, Metabase's built-in sample database disabled); synthetic GRC fixtures are loaded **only** if you explicitly opt in with `./scripts/quickstart --demo`. An [optional DuckLake example job](stack/examples/windmill/README.md) is also included for reference.

## Container footprint and declarative config

The entire base workspace is declared in one Compose file: **[stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml)** (**7 always-on containers**, plus 1 one-shot `kernel-image` pre-puller that exits immediately):

| Layer | Compose service(s) | Containers | Role | Exposure |
|---|---|---|---|---|
| **BI & dashboards** | `metabase` | 1 | Metabase OSS dashboards, pivot tables, and starter questions | Private LAN/VPN or internal HTTPS (`:28080`) |
| **Python notebooks** | `marimohub`, `signin` (Caddy) | 2 (+1 per active session) | Reactive Python investigations with ephemeral per-session kernels (capped at 2/user, 30 min idle timeout) | Private LAN/VPN or internal HTTPS (`:28082`) |
| **Shared reporting DB** | `postgres` | 1 | PostgreSQL 17 holding `reporting.casebook` (read-only), `analyst_sandbox`, app state, and `lake_index` | Internal network only |
| **Lakehouse storage** | `seaweedfs` | 1 | SeaweedFS Mini storing DuckLake Parquet objects over S3 | Internal `lake` network only |
| **Job scheduler** | `windmill-server`, `windmill-worker` | 2 | Adopter-owned ETL/ingestion scripts and scheduled refreshes | Private LAN/VPN or internal HTTPS (`:28084`) |
| **Total (base stack)** | **[stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml)** | **7 steady + 1/notebook** | Complete single-host analytics workspace | Loopback-only until you pick an internal access path |

**How teams access it (zero public exposure required):** Base app ports bind to `127.0.0.1` as a fail-safe so nothing opens on the network until you choose your access path — a **private LAN/VLAN subnet**, **corporate or mesh VPN**, your existing **internal reverse proxy / LB / WAF**, or the optional [on-VM Caddy HTTPS override](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml). No public internet exposure or external WAF is required (see [IT & InfoSec handoff](docs/it-handoff.md#edge-reverse-proxy-and-waf-rules-every-platform)).

<details>
<summary>Why Caddy is included (and when enterprises drop it)</summary>

You do **not** need Caddy for external HTTPS ingress if you already run F5, NetScaler, ALB, Application Gateway, NGINX, Traefik, Cloudflare, or Zscaler. Inside the base stack, `signin` is a tiny lightweight Go reverse proxy (Caddy, 128 MB cap) acting purely as a single-operator local sign-in shim because `marimohub` has no built-in local password screen. Once you wire `marimohub` directly to your corporate OIDC IdP (Entra ID, Okta, or Keycloak) and switch its listener/port cleanly ([Compose example](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) or [Kubernetes OIDC cutover](k8s/README.md#switching-marimohub-to-corporate-oidc)), you can remove the `signin` container completely (6 base containers total).

</details>

**Optional Compose overrides (off by default):**
- **On-VM HTTPS ingress (+1 container):** [stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) adds one Caddy TLS container (skip if terminating TLS at your existing LB/WAF).
- **Eval identity lab (+2 containers):** [stack/identity/compose.identity.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/identity/compose.identity.yaml) adds Keycloak + OpenLDAP (skip when wiring your existing Entra ID, Okta, or Active Directory).
- **Corporate CA and proxy template (+0 containers):** [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) layers internal Root CA truststores and proxy variables onto the base services.

## Documentation map

| Area | Guides |
|---|---|
| **Architecture & sizing** | [Architecture overview](docs/architecture.md), [Deployment targets and VM sizing](docs/deployment-targets.md), [Enterprise IT and InfoSec handoff](docs/it-handoff.md), [Kubernetes (plain YAML, zero Helm)](k8s/README.md) |
| **Setup & data** | [Setup and operations](stack/README.md), [Synthetic practice data](fixtures/synthetic/README.md), [Optional DuckLake Windmill job](stack/examples/windmill/README.md), [Vendor-name matching notebook](examples/vendor-match/README.md) |
| **Identity & governance** | [Optional identity and offboarding](docs/identity.md), [Keycloak and directory add-on](stack/identity/README.md) |
| **Security & operations** | [Security status and adoption checklist](docs/security-status.md), [Enterprise patching and container security](docs/operations.md) |

## Runtime choices and quickstart

This is a **standard OCI Compose stack** — you do **not** have to switch your organization to Podman to adopt the architecture:

- **Docker shops:** `PostgreSQL`, `SeaweedFS`, `Metabase`, and `Windmill` run cleanly on standard Docker Compose without socket mounts. On a single VM, `marimohub 0.7.3` hits a narrow upstream Docker limitation (Docker blocks published ports on `internal: true` no-egress bridges — see [Docker notes](stack/README.md#docker-instead-of-podman)), so run notebooks on **Kubernetes** (no engine socket) or the **rootless Podman 5.8+ starter** instead.
- **Kubernetes shops:** Plain Kubernetes YAML + Kustomize manifests (**zero Helm charts**) ship in [k8s/README.md](k8s/README.md) for the full stack (6 steady workloads / 7 containers + native Kubernetes kernel Pods with no container-engine socket).
- **Turnkey single-VM starter (rootless Podman 5.8+):** Gives strict no-egress `internal: true` kernel isolation out of the box with `./scripts/quickstart --demo`.

### Clean start (no sample data)

With the Compose v2 client targeting your provisioned rootless Podman socket (see [plain Compose setup](stack/README.md#starting-the-stack) to populate `stack/.env`), running Compose directly brings up all 7 base containers with **empty databases and no synthetic data**:

```sh
docker compose --env-file stack/.env -f stack/compose.yaml up -d --build
```

### Optional synthetic demo

To evaluate the workspace with fictional GRC records and a pre-seeded Metabase dashboard (after [provisioning the starter engine](stack/README.md#provision-the-dedicated-engine) and exporting `STACK_ENGINE_SOCKET`):

```sh
./scripts/quickstart --demo
```

`--demo` generates unique local credentials in `stack/.env` (mode `0600`), builds the hub add-on, loads the synthetic dataset once as `casebook_publisher`, seeds Metabase's starter questions and dashboard, and rotates Windmill's default password. For local evaluation (directly on the host or over an SSH tunnel), sign in with `DEMO_ADMIN_PASSWORD` from `stack/.env`:

| Application | Local eval URL (host / SSH tunnel) | Initial login |
|---|---|---|
| Metabase | `http://127.0.0.1:28080` | `operator@example.test` |
| marimohub | `http://127.0.0.1:28082` | `operator` |
| Windmill | `http://127.0.0.1:28084` | `admin@windmill.dev` |

In shared environments, put HTTPS in front via your existing LB/WAF or [stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) rather than exposing those ports directly. **Never share `stack/.env` or reuse demo credentials outside evaluation.** Full setup, persistence, and manual Compose steps are in [setup and operations](stack/README.md). To run static validation without containers or downloads, use `./scripts/quickstart --check`.

## First investigation

In Metabase, open **Synthetic investigations → Synthetic GRC reviews** (fixed cutoff **2026-12-03**) to inspect past-due vendor reviews, quarterly access review queues, and policy attestation progress across `casebook`. For Python investigations, follow [the vendor-match example](examples/vendor-match/README.md).

## Resources, license, and contributions

Plan around **4 CPU cores, 16 GiB RAM, and 40 GiB free disk** on a single VM (or `~1.3 CPU / 2.1 GiB` requests + `55 GiB` PVCs on Kubernetes). Review the 60-second trust boundary, Compose vs. Kubernetes open gates, and secret buckets in [security status](docs/security-status.md) before sharing access.

Original code, docs, and diagrams are under the [MIT License](https://github.com/cybersader/grc-analytics-workspace/blob/main/LICENSE); third-party image licenses (including Metabase AGPL and Windmill) are noted in [NOTICE](https://github.com/cybersader/grc-analytics-workspace/blob/main/NOTICE). Never commit real company data to Git or issue reports; see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
