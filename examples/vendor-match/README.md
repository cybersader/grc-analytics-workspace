---
title: Vendor-name matching notebook
description: Example marimo Python notebook connecting to PostgreSQL reporting tables via ConnectorX to match and pivot synthetic supplier names.
tags:
  - notebooks
  - examples
---

# Vendor-name matching notebook

This example invents a messy supplier list from the synthetic reporting tables, matches it back to fictional vendors and pivots the result. It needs no uploaded procurement file. It is a teaching exercise, not an automated vendor-approval rule.

1. Start the demo and sign in to marimohub as `operator`.
2. As an administrator, configure an encrypted environment integration named `GRC_REPORTING_PG` with a PostgreSQL URI: `postgresql://casebook_reader:<READER_PASSWORD>@postgres:5432/reporting` on single-VM Compose (obtain `READER_PASSWORD` from `stack/.env`), or `postgresql://casebook_reader:<READER_PASSWORD>@postgres.grc-analytics.svc.cluster.local:5432/reporting` on Kubernetes where kernels run in `grc-kernels` (obtain `READER_PASSWORD` from the `grc-secrets` Secret). Never put credentials into notebook source, and URL-encode passwords if using characters outside a hexadecimal alphabet.
3. Import `notebook.py` into a project and enable the integration. Start a fresh session so the environment is injected.
4. Move the match threshold, inspect unmatched rows and compare the pivot. All input is fictional.

The stock notebook image includes ConnectorX for PostgreSQL reads. DuckDB handles the local matching without loading its PostgreSQL extension or downloading packages. This example is read-only; writing derived results requires an adopter-provided database client and the separate sandbox-writer role. No custom notebook image is maintained here.

This example targets the optional synthetic demo fixtures (adapt the table names for your own reporting schema). If the integration is unavailable, the notebook fails rather than embedding or guessing a credential.
