# /// script
# requires-python = "==3.13.*"
# dependencies = ["duckdb==1.4.4"]
# ///
"""Generate transactional PostgreSQL demo SQL from synthetic source only.

Illustrative rules live only in the fixture's three findings tables. The
publisher copies relations as they are and adds stable keys, foreign keys between
relations, and a publish_status manifest. Table and field names remain stable
so saved Metabase queries can continue to address them.
"""
import csv
import io
import sys

from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

REL = 'company_id * 100 + vendor_id'          # one company/vendor relationship (vendor_id < 29)
# table: (source SELECT, primary key, [(column, referenced table, referenced column)])
TABLES = {
    'companies': ('SELECT * FROM companies', 'company_id', []),
    'vendors': ('SELECT * FROM vendors', 'vendor_id', []),
    'vendor_findings': (f'SELECT {REL} AS relationship_id, * FROM vendor_findings', 'relationship_id',
                        [('company_id', 'companies', 'company_id'), ('vendor_id', 'vendors', 'vendor_id')]),
    'intake': (f'SELECT {REL} AS relationship_id, * FROM intake', 'relationship_id',
               [('relationship_id', 'vendor_findings', 'relationship_id')]),
    'vendor_reviews': (f'SELECT {REL} AS relationship_id, * FROM vendor_reviews', 'relationship_id',
                       [('relationship_id', 'vendor_findings', 'relationship_id')]),
    'attestations': (f'SELECT {REL} AS relationship_id, * FROM attestations', 'relationship_id',
                     [('relationship_id', 'vendor_findings', 'relationship_id')]),
    'employees': ('SELECT * FROM employees', 'employee_id', [('company_id', 'companies', 'company_id')]),
    'applications': ('SELECT * FROM applications', 'application_id', [('company_id', 'companies', 'company_id')]),
    'accounts': ('SELECT * FROM accounts', 'account_id',
                 [('application_id', 'applications', 'application_id'), ('employee_id', 'employees', 'employee_id')]),
    'access_reviews': ('SELECT * FROM access_reviews', 'review_id', [('account_id', 'accounts', 'account_id')]),
    'access_findings': ('SELECT * FROM access_findings', 'review_id', [('review_id', 'access_reviews', 'review_id')]),
    'policies': ('SELECT * FROM policies', 'policy_id', []),
    'policy_attestations': ('SELECT * FROM policy_attestations', 'assignment_id',
                            [('employee_id', 'employees', 'employee_id'), ('policy_id', 'policies', 'policy_id')]),
    'policy_findings': ('SELECT * FROM policy_findings', 'assignment_id',
                       [('assignment_id', 'policy_attestations', 'assignment_id')]),
}
PG_TYPES = {'BIGINT': 'bigint', 'INTEGER': 'integer', 'VARCHAR': 'text', 'BOOLEAN': 'boolean',
            'DATE': 'date', 'TIMESTAMP': 'timestamp', 'HUGEINT': 'numeric', 'UBIGINT': 'numeric'}


def fixture_connection():
    import duckdb
    fixture = duckdb.connect(config={'threads': '2', 'memory_limit': '400MB'})
    fixture.execute((ROOT / 'fixtures/synthetic/seed.sql').read_text())
    return fixture


def main():
    stream = io.StringIO()
    # init.sql owns schema creation; the publisher has no database-level CREATE grant.
    stream.write('BEGIN;\n')
    stream.write('DROP TABLE IF EXISTS ' + ', '.join(f'casebook.{t}' for t in [*TABLES, 'publish_status'])
                 + ' CASCADE;\n')
    counts = {}
    writer = csv.writer(stream, quoting=csv.QUOTE_NOTNULL, lineterminator='\n')
    with fixture_connection() as fixture:
        snapshot, snapshot_time = 1, '2026-12-03T00:00:00Z'
        for table, (select, key, _) in TABLES.items():
            columns = ','.join(f'"{name}" {PG_TYPES[kind]}'
                               for name, kind, *_ in fixture.execute(f'DESCRIBE {select}').fetchall())
            stream.write(f'CREATE TABLE casebook.{table} ({columns}, PRIMARY KEY ({key}));\n')
            source_count = fixture.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
            counts[table] = fixture.execute(f'SELECT count(*) FROM ({select})').fetchone()[0]
            if counts[table] != source_count:
                raise RuntimeError(f'Key plumbing changed the row count of {table}')
            stream.write(f'COPY casebook.{table} FROM STDIN WITH (FORMAT csv);\n')
            result = fixture.execute(select)
            while batch := result.fetchmany(4096):
                writer.writerows(batch)
            stream.write('\\.\n')
            stream.write(f"DO $$ BEGIN IF (SELECT count(*) FROM casebook.{table}) <> {counts[table]} "
                         f"THEN RAISE EXCEPTION 'Source count mismatch for {table}'; END IF; END $$;\n")
    for table, (_, _, fks) in TABLES.items():
        for column, target, target_column in fks:
            stream.write(f'ALTER TABLE casebook.{table} ADD FOREIGN KEY ({column}) '
                         f'REFERENCES casebook.{target} ({target_column});\n')
    stream.write('''
        CREATE TABLE casebook.publish_status (relation text PRIMARY KEY, row_count bigint NOT NULL,
            fixture_revision bigint NOT NULL, fixture_cutoff timestamptz NOT NULL,
            published_at timestamptz NOT NULL DEFAULT now());
        COPY casebook.publish_status (relation, row_count, fixture_revision, fixture_cutoff) FROM STDIN WITH (FORMAT csv);
        ''')
    writer.writerows((table, count, snapshot, snapshot_time) for table, count in counts.items())
    stream.write('\\.\n')
    stream.write('''
        CREATE INDEX access_review_account ON casebook.access_reviews (account_id);
        CREATE INDEX policy_assignment_employee ON casebook.policy_attestations (employee_id, policy_id);
        REVOKE ALL ON SCHEMA casebook FROM PUBLIC;
        REVOKE ALL ON SCHEMA casebook FROM casebook_reader;
        REVOKE ALL ON ALL TABLES IN SCHEMA casebook FROM PUBLIC, casebook_reader;
        GRANT USAGE ON SCHEMA casebook TO casebook_reader;
        GRANT SELECT ON ALL TABLES IN SCHEMA casebook TO casebook_reader, analyst_sandbox_writer;
        COMMIT;
        ''')
    print(stream.getvalue())
    print('Synthetic publication SQL generated: ' +
          ', '.join(f'{table}={count}' for table, count in counts.items()), file=sys.stderr)


if __name__ == '__main__':
    main()
