# Architecture

The workspace separates **data preparation** from **analysis**. A team adopting this pattern should publish validated, stable reporting tables, then let analysis tools read those tables instead of handing every notebook administrative access to source systems.

## Included data path

1. `fixtures/synthetic/lake/seed.sql` deterministically invents source records and derived findings.
2. `scripts/publish_demo.py` runs that fixture in memory using DuckDB 1.4.4. It generates a PostgreSQL transaction with row-count checks, keys, relations and a publication manifest. Quickstart executes it only when `casebook.publish_status` is absent.
3. PostgreSQL stores reports in `reporting.casebook`. `casebook_reader` can read but not change them. `analyst_sandbox_writer` can read reports and create derived tables in `reporting.analyst_sandbox`.
4. Metabase connects with `casebook_reader`. The setup script creates three table questions and a dashboard. Use the visual builder for custom pivots.
5. marimohub starts Python kernels on an internal network. The example notebook uses an explicitly configured restricted database integration and can write derived results to the sandbox schema.

The publisher labels its source with a fixed fixture revision and cutoff. It does not claim a live lake snapshot or current source freshness. Demo publication replaces its managed tables within a single transaction if invoked manually; never run it against real reporting data.

## Applications and storage

- PostgreSQL has separate databases for reports, lake metadata, Metabase state and Windmill state.
- marimohub stores projects in a persistent volume. Caddy authenticates local notebook requests and replaces forwarded identity headers.
- The dedicated rootless Podman engine manages this stack and its dynamic kernels only. Only the hub receives the engine socket; it remains a powerful credential.
- SeaweedFS provides S3-compatible object storage. Windmill provides a job server and worker. Both start, but a recurring ingestion job is **not included**.
- The standalone DuckLake demo uses local Parquet files and a local catalog. It is separate from the stack's SeaweedFS and PostgreSQL lake database.

## Future ingestion pattern

An adopter can implement source extraction, validation, history retention and publication through Windmill, DuckLake and S3-compatible storage. Publish only after validation succeeds, and expose timestamps and row counts. These are design suggestions, not claims about an existing integration.

## Boundaries to validate

Compose limits apply to declared containers, not automatically to dynamic notebook kernels. The notebook process cap and `no-new-privileges` remain unverified gaps. Kernel-to-kernel separation, directory sign-in, remote ingress and backup recovery also require independent testing. See [security status](security-status.md).

The [diagram source](diagrams/workspace-architecture.html) distinguishes the included demo path from the future ingestion path. Regenerate its SVGs with `python3 -I docs/diagrams/export_svg.py`.
