-- Runs only on the first start of an empty PostgreSQL volume. No rendered SQL secrets.
\set ON_ERROR_STOP on
\getenv mb_password MB_DB_PASSWORD
\getenv reader_password READER_PASSWORD
\getenv sandbox_password SANDBOX_PASSWORD
\getenv lake_password LAKE_PASSWORD
\getenv wm_password WINDMILL_PASSWORD
CREATE ROLE metabase_app LOGIN PASSWORD :'mb_password';
CREATE ROLE casebook_reader LOGIN PASSWORD :'reader_password';
CREATE ROLE analyst_sandbox_writer LOGIN PASSWORD :'sandbox_password';
CREATE ROLE lake_owner LOGIN PASSWORD :'lake_password';
-- Windmill manages these two internal RLS roles; its login is not a cluster superuser.
CREATE ROLE windmill LOGIN PASSWORD :'wm_password';
CREATE ROLE windmill_admin NOLOGIN BYPASSRLS;
CREATE ROLE windmill_user NOLOGIN;
GRANT windmill_admin, windmill_user TO windmill;
CREATE DATABASE metabase_app OWNER metabase_app;
CREATE DATABASE reporting;
CREATE DATABASE lake_catalog OWNER lake_owner;
CREATE DATABASE windmill OWNER windmill;
REVOKE ALL ON DATABASE postgres, template1, metabase_app, reporting, lake_catalog, windmill FROM PUBLIC;
GRANT CONNECT ON DATABASE reporting TO casebook_reader, analyst_sandbox_writer;
ALTER ROLE casebook_reader SET idle_in_transaction_session_timeout = '60s';
ALTER ROLE analyst_sandbox_writer SET idle_in_transaction_session_timeout = '60s';
ALTER ROLE casebook_reader SET statement_timeout = '120s';
ALTER ROLE analyst_sandbox_writer SET statement_timeout = '120s';
\connect reporting
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA casebook;
CREATE SCHEMA analyst_sandbox AUTHORIZATION analyst_sandbox_writer;
GRANT USAGE ON SCHEMA casebook, analyst_sandbox TO casebook_reader;
GRANT USAGE ON SCHEMA casebook TO analyst_sandbox_writer;
GRANT SELECT ON ALL TABLES IN SCHEMA casebook, analyst_sandbox TO casebook_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA casebook TO analyst_sandbox_writer;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA casebook
  GRANT SELECT ON TABLES TO casebook_reader, analyst_sandbox_writer;
ALTER DEFAULT PRIVILEGES FOR ROLE analyst_sandbox_writer IN SCHEMA analyst_sandbox
  GRANT SELECT ON TABLES TO casebook_reader;
-- Future publisher must SET ROLE postgres or explicitly grant its own created tables.
-- scripts/quickstart loads deterministic synthetic data after service initialization.
