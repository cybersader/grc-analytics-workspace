# GRC Analytics Workspace

A **blueprint for teams** that want a shared place to explore GRC data, investigate exceptions and write findings instead of passing around disconnected spreadsheets. Start on one Linux machine with synthetic data, then evaluate the pattern before adapting it.

Metabase provides visual questions, pivots, dashboards and written findings. marimohub adds Python notebooks for investigations that need code. PostgreSQL separates published reporting tables from derived notebook results; Windmill and SeaweedFS provide a foundation for future ingestion jobs and lake storage.

**Experimental, synthetic data only. Not production-hardened.** The public starter has static configuration checks, not a verified clean-host installation. A team adopting this should complete the [hardening checklist](docs/security-status.md) and its own acceptance tests before using sensitive data or providing remote access.

## Architecture

<!-- architecture:start -->
<a href="https://cybersader.github.io/grc-analytics-workspace/architecture.html">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/workspace-architecture-dark.svg">
  <img alt="Open the detailed architecture. Analysts' browsers reach reports and Python investigations through a chosen access path. Shared reporting tables receive included sample data; a planned pipeline would pull GRC records, keep history and refresh reports." src="docs/assets/workspace-architecture-light.svg">
</picture>
</a>
<!-- architecture:end -->

**Sample data is included:** fake GRC records load into reporting tables once at setup. **The data pipeline is planned:** Windmill would pull from your GRC tools, keep history in a data lake and refresh the reporting tables. That integration is not implemented or tested yet.

Explore the [fully expanded architecture](https://cybersader.github.io/grc-analytics-workspace/architecture.html), including access-path options for home labs and teams. The Pages site is static: no workspace or services need to run. [Architecture notes](docs/architecture.md) remain available in the repository.

## What's included

- **One Compose file:** PostgreSQL, Metabase OSS, marimohub, its Caddy sign-in proxy, Windmill server/worker and SeaweedFS, plus kernel-image preparation.
- **Useful synthetic content:** 29 fictional vendors, 147 quarterly account reviews, 444 policy assignments and a small control-review CSV.
- **First-start content:** reporting tables, seven saved Metabase questions and a starter dashboard. A vendor-match notebook is included for manual import.
- **Standalone data demo:** a DuckLake fixture generator and offline pivot table, without starting the full stack.
- **Generic security guidance:** documented limits rather than a claim of hardened isolation.

This is an analysis pattern, not compliance certification, an evidence-approval system or a case-management product. Authorization, data separation and attribution requirements must be assessed by each adopter.

## Quickstart

**Target:** native Linux, rootless Podman 5.8+, delegated cgroup v2, pasta, Docker CLI with Compose v2 or newer, Python 3 and [uv](https://docs.astral.sh/uv/). The Docker CLI is a client of a dedicated Podman engine, not a system Docker daemon. Ordinary Docker Engine, Docker Desktop, macOS and WSL are **untested and not supported by this launcher**.

From the project directory:

```sh
./scripts/quickstart --demo
```

The launcher generates unique local credentials, starts a dedicated engine, builds images, loads fictional reporting data once, initializes sample Metabase content and replaces Windmill's public first-login password. Cold start requires downloads. It stays in the foreground: **Ctrl-C stops the stack and preserves data**. Rerun the same command to resume.

First-login credentials are in the locally generated `stack/.env`, readable only by the current user. Use `DEMO_ADMIN_PASSWORD` with:

| Application | Default address on the deployment host | Initial login |
|---|---|---|
| Metabase | http://127.0.0.1:18277 | `operator@example.test` |
| marimohub | http://127.0.0.1:18280 | `operator` |
| Windmill | http://127.0.0.1:18282 | `admin@windmill.dev` (upstream bootstrap identity) |

Do not share `.env`, publish these ports, or reuse these credentials outside the demo. See [setup and operations](stack/README.md) for prerequisites, data persistence and known limitations.

### Validate without starting services

```sh
./scripts/quickstart --check
```

This runs Compose parsing and dependency-free static checks. It neither starts an engine nor downloads packages. It does **not** prove runtime health, notebook isolation or fresh-install compatibility.

### Try the dataset without containers

```sh
uv run --python 3.13 fixtures/synthetic/lake/demo.py
```

Open `.local-casebook/pivot.html` after generation. The first run downloads the pinned DuckDB package and DuckLake extension. This is an offline report after generation, not a browser database engine.

## First investigation

Open Metabase's **Synthetic investigations → Synthetic GRC reviews** dashboard. Inspect the **Past-due vendor reviews** question, compare assurance states, and browse `casebook.vendor_findings` to create a visual-builder question or pivot. Then inspect the quarterly access review queue and policy attestation progress by department. The reporting cutoff is fixed at **2026-12-03**, not today's date. The dataset and its illustrative rules are invented; they are not descriptions of any real deployment.

For Python, follow [the vendor-match example](examples/vendor-match/README.md). It generates a messy supplier list from the fictional data, matches names and can save derived results into `analyst_sandbox`.

## Resources and status

Plan for approximately **4 CPU cores, 16 GiB RAM and 40 GiB free disk** for small examples and one or two notebooks. These are planning estimates, not measured minimums. Notebook profiles request 1 CPU and 1 GiB each. Only the configuration is statically checked in this snapshot; clean-host startup, cold-cache downloads, browser workflows, persistence and restore still need runtime verification. Processor-architecture support is not yet established.

## License and contributions

Original code, documentation and diagrams: [MIT License](LICENSE), copyright the grc-analytics-workspace contributors. Third-party software and artwork keep their own terms: see [NOTICE](NOTICE), particularly Metabase AGPL and Windmill's separately licensed published image. This repository references upstream images; it does not distribute their binaries or provide an exhaustive image license inventory.

Contributions should use synthetic data and include reproducible steps. Never submit credentials, real records, private endpoints or identifying screenshots. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
