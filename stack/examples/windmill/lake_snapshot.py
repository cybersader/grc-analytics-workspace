# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["duckdb==1.4.4", "psycopg[binary]==3.2.10"]
# ///
"""Optional example code you own: public synthetic fixtures -> lake -> reporting.

Paste into a trusted Windmill Python job; pass fixtures/synthetic/seed.sql as
fixture_sql. No job or schedule is installed by Compose or quickstart.
Never use untrusted SQL or real reporting tables. See the adjacent README.
"""
import json
import os
import urllib.request

import duckdb
import psycopg
from psycopg import sql

# Order preserves the public quickstart's foreign keys when refreshing its tables.
TABLE_KEYS = {
    'companies': 'company_id', 'vendors': 'vendor_id',
    'vendor_findings': 'relationship_id', 'intake': 'relationship_id',
    'vendor_reviews': 'relationship_id', 'attestations': 'relationship_id',
    'employees': 'employee_id', 'applications': 'application_id',
    'accounts': 'account_id', 'access_reviews': 'review_id',
    'access_findings': 'review_id', 'policies': 'policy_id',
    'policy_attestations': 'assignment_id', 'policy_findings': 'assignment_id',
}
PG_TYPES = {'VARCHAR': 'text', 'BOOLEAN': 'boolean', 'INTEGER': 'integer',
            'BIGINT': 'bigint', 'DATE': 'date', 'TIMESTAMP': 'timestamp',
            'HUGEINT': 'numeric', 'UBIGINT': 'numeric'}


def secret(name):
    url = os.environ['BASE_INTERNAL_URL'] + '/api/w/' + os.environ['WM_WORKSPACE']
    request = urllib.request.Request(url + '/variables/get_value/u/admin/' + name,
                                    headers={'Authorization': 'Bearer ' + os.environ['WM_TOKEN']})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(json.load(response))


def quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def ident(value):
    return '"' + value.replace('"', '""') + '"'


def source_select(table):
    prefix = 'company_id * 100 + vendor_id AS relationship_id, ' if TABLE_KEYS[table] == 'relationship_id' else ''
    return f'SELECT {prefix}* FROM memory.{ident(table)}'


def main(fixture_sql: str):
    stage = 'read secret variables'
    try:
        s3, lake_pg, report_pg = (secret(n) for n in ('lake_s3', 'lake_pg', 'reporting_pg'))
        lake_dsn = psycopg.conninfo.make_conninfo(**lake_pg)

        def connect(readonly=False):
            # Reuse the worker's persistent cache volume: download once, then offline.
            con = duckdb.connect(config={'threads': '2', 'memory_limit': '512MB',
                                         'extension_directory': '/tmp/windmill/cache/duckdb_extensions'})
            for extension in ('httpfs', 'postgres', 'ducklake'):
                con.execute(f"INSTALL {extension} FROM 'https://extensions.duckdb.org'")  # no-op once cached
                con.execute(f'LOAD {extension}')
            con.execute(f"CREATE SECRET lake_s3 (TYPE S3, KEY_ID {quote(s3['key'])}, "
                        f"SECRET {quote(s3['secret'])}, ENDPOINT {quote(s3['endpoint'])}, "
                        "REGION 'us-east-1', URL_STYLE 'path', USE_SSL false, SCOPE 's3://lake/')")
            con.execute(f"ATTACH {quote('ducklake:postgres:' + lake_dsn)} AS lake "
                        f"(DATA_PATH 's3://lake/casebook/'{', READ_ONLY' if readonly else ''})")
            return con

        # Hold one lock across ingest and publication: concurrent example runs must
        # not publish a newer job's lake snapshot under an older job's manifest.
        with psycopg.connect(**report_pg) as pg, pg.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('example-casebook-publication'))")
            stage = 'download extensions and ingest synthetic lake snapshot'
            with connect() as con:
                con.execute(fixture_sql)  # Trusted operator SQL only, not a data-upload API.
                counts = {table: con.execute(f'SELECT count(*) FROM ({source_select(table)})').fetchone()[0]
                          for table in TABLE_KEYS}
                con.execute('BEGIN')
                for table in TABLE_KEYS:
                    con.execute(f'CREATE OR REPLACE TABLE lake.{ident(table)} AS {source_select(table)}')
                con.execute('COMMIT')

            stage = 'read committed Parquet and publish reporting transaction'
            with connect(readonly=True) as con:
                con.execute('BEGIN')
                for table, key in TABLE_KEYS.items():
                    rows = con.execute(f'SELECT * FROM lake.{ident(table)} LIMIT 0')
                    columns = sql.SQL(', ').join(sql.SQL('{} {}').format(
                        sql.Identifier(c[0]), sql.SQL(PG_TYPES[str(c[1])])) for c in rows.description)
                    cur.execute(sql.SQL('CREATE TABLE IF NOT EXISTS {} ({}, PRIMARY KEY ({}))').format(
                        sql.Identifier('casebook', table), columns, sql.Identifier(key)))
                # One TRUNCATE covers every managed FK target; no CASCADE into other tables.
                cur.execute(sql.SQL('TRUNCATE {}').format(sql.SQL(', ').join(
                    sql.Identifier('casebook', table) for table in TABLE_KEYS)))
                for table in TABLE_KEYS:
                    rows = con.execute(f'SELECT * FROM lake.{ident(table)}')
                    columns = sql.SQL(', ').join(sql.Identifier(c[0]) for c in rows.description)
                    with cur.copy(sql.SQL('COPY {} ({}) FROM STDIN').format(
                            sql.Identifier('casebook', table), columns)) as copy:
                        while batch := rows.fetchmany(2000):
                            for row in batch:
                                copy.write_row(row)
                    cur.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier('casebook', table)))
                    if cur.fetchone()[0] != counts[table]:
                        raise ValueError('Published count differs from fixture')
                snapshots = con.execute('SELECT count(*) FROM lake.snapshots()').fetchone()[0]
                con.execute('COMMIT')
            cur.execute('''CREATE TABLE IF NOT EXISTS casebook.publish_status (
                relation text PRIMARY KEY, row_count bigint NOT NULL,
                fixture_revision bigint NOT NULL, fixture_cutoff timestamptz NOT NULL,
                published_at timestamptz NOT NULL DEFAULT now())''')
            cur.execute('DELETE FROM casebook.publish_status')
            cur.executemany('''INSERT INTO casebook.publish_status
                (relation, row_count, fixture_revision, fixture_cutoff)
                VALUES (%s, %s, 1, '2026-12-03T00:00:00Z')''', list(counts.items()))
        # Reporting tables commit together. A failed publication can leave an
        # unreported lake snapshot; retry the job, never claim a distributed commit.
        return {'tables': counts, 'snapshots': snapshots, 'duckdb': duckdb.__version__}
    except Exception as exc:
        # Driver errors can embed credentials or SQL; do not send their text to job logs.
        raise RuntimeError(f'{stage}: {type(exc).__name__}; inspect configuration privately') from None
