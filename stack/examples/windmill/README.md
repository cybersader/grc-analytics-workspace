---
title: Optional DuckLake Windmill job
description: Manual Windmill Python job demonstrating synthetic fixture ingestion into DuckLake on SeaweedFS and PostgreSQL reporting publication.
tags:
  - windmill
  - ducklake
  - examples
---

# Optional DuckLake example job

**Example code you own, not a maintained ingestion service.** SeaweedFS + DuckLake is the recommended default for lake history. DuckLake is a DuckDB extension, not another server: its index lives in PostgreSQL (`lake_index`) and its Parquet files live on SeaweedFS over S3. Runtime acceptance on a clean host is pending.

The existing **load once at setup** quickstart is retained. It publishes directly to reporting without using the lake. This optional job demonstrates the lake path separately; Compose does not install it or any schedule. Run quickstart first to get reporting foreign keys and sample dashboards. The job also creates primary-keyed reporting tables when none exist, but does not configure Metabase or install the quickstart's foreign keys.

## Manual setup in Windmill

1. Rotate the upstream initial administrator password and create a workspace. Permit only trusted operators to create or run this job: `fixture_sql` is executable SQL, not an untrusted upload.
2. Create these **secret variables** (not plain job arguments). Each variable's value is JSON. Replace the placeholders from your own local `.env`; never paste real values in an issue, commit or screenshot. Restrict variable access to the job's trusted execution identity.

| Secret variable path | JSON value template |
|---|---|
| `u/admin/lake_s3` | `{"key":"REPLACE_WITH_S3_ACCESS_KEY","secret":"REPLACE_WITH_S3_SECRET_KEY","endpoint":"seaweedfs:8333"}` |
| `u/admin/lake_pg` | `{"host":"postgres","dbname":"lake_index","user":"lake_writer","password":"REPLACE_WITH_LAKE_PASSWORD"}` |
| `u/admin/reporting_pg` | `{"host":"postgres","dbname":"reporting","user":"casebook_publisher","password":"REPLACE_WITH_PUBLISHER_PASSWORD"}` |

3. Create a Python script from [lake_snapshot.py](lake_snapshot.py), preserving its dependency header. Pass the entire contents of [the public fixture](/fixtures/synthetic/seed.sql) as `fixture_sql`. Use only this fixture: vendor assurance, access reviews and policy attestations. The job expects its fixed table contract and fixture cutoff.
4. Run manually, without a schedule. The worker downloads pinned Python packages and DuckDB's `httpfs`, `postgres` and `ducklake` extensions over HTTPS at runtime. The first run needs network access to package and extension hosts; both are then cached on the worker's `worker-cache` volume, so later runs reuse them without downloading again (lab-tested). Extension versions follow the pinned `duckdb` package.
5. Check the returned table counts against the public fixture, inspect a DuckLake snapshot, and query reporting as `casebook_reader`. Repeat the job and verify stable reporting counts and an additional lake snapshot. Independently verify anonymous S3 denial, kernel-to-storage denial, restricted database roles and persistence before trusting the recipe.

## What the job does

The worker uses **S3 API, access key** for SeaweedFS and **PostgreSQL, lake index login** for the DuckLake index. It loads the fixture in memory, adds the same relationship keys as the direct sample loader and commits the tables into DuckLake. A fresh connection reads the committed Parquet, then uses **PostgreSQL COPY/INSERT, publisher login** to replace only the managed reporting tables in one transaction. Existing saved queries and quickstart foreign keys are preserved. An advisory lock serializes this example job's runs; do not run the manual direct publisher concurrently.

Reporting publication and lake ingestion are separate commits. Failure can leave a lake snapshot that has not been published; reporting rolls back, and the job can be retried. There is no distributed transaction, incremental ingestion, schema migration, retention policy or production recovery system. Replacing the fixture or changing its cutoff also requires changing the job contract and manifest. Never point either sample publisher at real reporting tables.

## Alternatives and limits

- **Storage:** MinIO or any compatible S3 service instead of SeaweedFS. Configure endpoint, TLS, region, bucket and credentials explicitly; this local example hardcodes HTTP on its private container network and the `lake` bucket.
- **History:** plain PostgreSQL tables instead of a lake. The direct quickstart already demonstrates reporting without lake dependencies.
- **Scheduler:** Windmill is the default; n8n or Dagster are options requiring their own setup and validation.

SeaweedFS mini mode is a single-node example, not a highly available object store. Its filer health check does not establish authenticated S3 or DuckLake health. Back up the PostgreSQL index and SeaweedFS object volume consistently, along with reporting, project files and keys. Restore remains unverified.
