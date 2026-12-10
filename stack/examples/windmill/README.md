---
title: Optional DuckLake Windmill job
description: Manual Windmill Python job demonstrating synthetic fixture ingestion into DuckLake on SeaweedFS and PostgreSQL reporting publication.
tags:
  - windmill
  - ducklake
  - examples
---

# Optional DuckLake example job

Example code demonstrating the recommended **SeaweedFS + DuckLake** lake default (DuckLake extension inside Windmill worker: `lake_index` in PostgreSQL + Parquet on SeaweedFS over S3). Windmill starts empty with no bundled schedules; the load-once quickstart bypasses the lake directly.

## Setup in Windmill

1. Rotate Windmill's default password, create a workspace, and limit job authorship/execution to trusted operators (`fixture_sql` executes SQL).
2. Create these **secret variables** using values from your local `stack/.env`:

   | Secret variable path | JSON value template |
   |---|---|
   | `u/admin/lake_s3` | `{"key":"REPLACE_WITH_S3_ACCESS_KEY","secret":"REPLACE_WITH_S3_SECRET_KEY","endpoint":"seaweedfs:8333"}` |
   | `u/admin/lake_pg` | `{"host":"postgres","dbname":"lake_index","user":"lake_writer","password":"REPLACE_WITH_LAKE_PASSWORD"}` |
   | `u/admin/reporting_pg` | `{"host":"postgres","dbname":"reporting","user":"casebook_publisher","password":"REPLACE_WITH_PUBLISHER_PASSWORD"}` |

3. Create a Python script from [lake_snapshot.py](lake_snapshot.py) (keeping its inline dependency header) and pass [the public fixture](/fixtures/synthetic/seed.sql) as `fixture_sql`.
4. Run manually. First run requires outbound HTTPS to download pinned Python packages and DuckDB's `httpfs`, `postgres`, and `ducklake` extensions, which are cached on `worker-cache` for later runs.
5. Verify output counts, a new DuckLake snapshot, and `casebook_reader` queries, then re-run to confirm idempotent reporting counts and a second snapshot.

## Behavior and boundaries

- The worker ingests the fixture into DuckLake, reads committed Parquet on a fresh connection, and replaces the managed reporting tables in one PostgreSQL transaction (preserving quickstart foreign keys and saved Metabase questions; an advisory lock serializes runs).
- Lake ingestion and reporting publication are separate commits: if reporting publish fails, reporting rolls back cleanly and the job can be retried, though an unpublished lake snapshot may remain.
- SeaweedFS Mini is single-node (not HA), internal S3 uses HTTP (not a remote storage pattern), and MinIO/S3, plain PostgreSQL history, or n8n/Dagster require separate setup and validation. Back up `lake_index` and the SeaweedFS object volume consistently.
