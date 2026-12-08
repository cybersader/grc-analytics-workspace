# Vendor-name matching notebook

This example creates a deliberately messy supplier list from the synthetic reporting tables, matches it back to fictional vendors and pivots the result. It needs no uploaded procurement file. It is a teaching exercise, not an automated vendor-approval rule.

1. Start the demo and sign in to marimohub as `operator`.
2. As an administrator, configure an encrypted environment integration named `GRC_SANDBOX_PG` with a PostgreSQL connection string: `host=postgres port=5432 dbname=reporting user=analyst_sandbox_writer password=<SANDBOX_PASSWORD>`. Obtain that local password from `stack/.env`; never paste it into notebook source or commit it.
3. Import `notebook.py` into a new project and enable that integration for the project. Start a fresh session so the environment is injected.
4. Move the match threshold, inspect unmatched rows and compare the pivot. All input is fictional.
5. The optional save button replaces `analyst_sandbox.marimohub_vendor_matches`. Other readers of that shared schema can see the result after Metabase's next schema refresh.

The database extension is built into the kernel image because kernels cannot rely on public downloads. The hub UI/integration procedure and notebook runtime still require acceptance testing in the public starter. If the integration is unavailable, the notebook fails rather than embedding or guessing a credential.
