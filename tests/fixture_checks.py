#!/usr/bin/env python3
"""Check synthetic source and publisher key plumbing with DuckDB 1.4.4, no extensions."""
import ast
import contextlib
import io
from pathlib import Path
import runpy
import duckdb

ROOT = Path(__file__).resolve().parents[1]


def main():
    assert duckdb.__version__ == '1.4.4'
    publisher = runpy.run_path(str(ROOT / 'scripts/publish_demo.py'))
    with publisher['fixture_connection']() as fixture:
        expected = {'companies': 3, 'vendors': 29, 'intake': 70, 'vendor_reviews': 60,
                    'attestations': 47, 'vendor_findings': 70, 'employees': 111,
                    'applications': 7, 'accounts': 147, 'access_reviews': 147,
                    'access_findings': 147, 'policies': 4, 'policy_attestations': 444,
                    'policy_findings': 444}
        for table, count in expected.items():
            assert fixture.sql(f'SELECT count(*) FROM {table}').fetchone()[0] == count, table
        def scalar(query):
            return fixture.sql(query).fetchone()[0]
        assert scalar("SELECT count(*) FROM vendor_findings WHERE review_state='Past due'") == 24
        assert scalar("SELECT count(*) FROM vendor_findings WHERE review_state='Not reviewed'") == 10
        assert scalar("SELECT count(*) FROM vendor_findings WHERE assurance_state='Newer report requested'") == 10
        assert scalar("SELECT count(*) FROM access_findings WHERE review_state='Overdue'") == 10
        assert scalar("SELECT count(*) FROM access_findings WHERE decision='Revoke'") == 29
        assert scalar("SELECT count(*) FROM policy_findings WHERE completion_state='Overdue'") == 37
        assert scalar("SELECT count(*) FROM policy_findings WHERE completion_state='Completed late'") == 25
        # Due today is not overdue. A completion after its due date is still complete.
        assert scalar("SELECT count(*) FROM access_findings WHERE due_date=DATE '2026-12-03' AND review_state='Pending'") == 10
        assert scalar("SELECT count(*) FROM policy_findings WHERE due_date=DATE '2026-12-03' AND completion_state='Pending'") == 33
        assert scalar("SELECT count(*) FROM access_findings WHERE (review_state='Overdue') <> (decision IS NULL AND due_date<DATE '2026-12-03')") == 0
        assert scalar("SELECT count(*) FROM policy_findings WHERE (completion_state='Overdue') <> (attested_on IS NULL AND due_date<DATE '2026-12-03')") == 0
        assert scalar("SELECT count(*) FROM policy_findings WHERE attested_on>DATE '2026-12-03'") == 0
        assert scalar("SELECT count(*) FROM access_findings WHERE (decision IS NULL) <> (decided_on IS NULL)") == 0
        assert scalar('SELECT count(*) FROM accounts JOIN applications USING(application_id) JOIN employees USING(employee_id) WHERE applications.company_id<>employees.company_id') == 0
        for table, (query, key, foreign_keys) in publisher['TABLES'].items():
            base_count = fixture.sql(f'SELECT count(*) FROM {table}').fetchone()[0]
            assert fixture.sql(f'SELECT count(*) FROM ({query})').fetchone()[0] == base_count
            assert fixture.sql(f'SELECT count(*) FROM (SELECT {key} FROM ({query}) GROUP BY {key})').fetchone()[0] == base_count
            for column in key.split(','):
                assert scalar(f'SELECT count(*) FROM ({query}) WHERE {column} IS NULL') == 0
            for column, target, target_column in foreign_keys:
                target_query = publisher['TABLES'][target][0]
                missing = fixture.sql(f'SELECT count(*) FROM ({query}) a WHERE a.{column} IS NOT NULL AND NOT EXISTS '
                                   f'(SELECT 1 FROM ({target_query}) b WHERE b.{target_column}=a.{column})').fetchone()[0]
                assert missing == 0, (table, column, target)
        # Load only the lake job's pure table contract, without installing its
        # PostgreSQL client or downloading extensions. Both paths must publish
        # identical rows, columns and keys into existing reporting tables.
        job = ast.parse((ROOT / 'stack/examples/windmill/lake_snapshot.py').read_text())
        pure = [node for node in job.body
                if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name)
                    and t.id == 'TABLE_KEYS' for t in node.targets))
                or (isinstance(node, ast.FunctionDef) and node.name in {'ident', 'source_select'})]
        contract = {}
        exec(compile(ast.Module(body=pure, type_ignores=[]), '<lake contract>', 'exec'), contract)
        assert list(contract['TABLE_KEYS']) == list(publisher['TABLES'])
        for table, (query, key, _) in publisher['TABLES'].items():
            lake_query = contract['source_select'](table)
            assert contract['TABLE_KEYS'][table] == key
            assert fixture.execute(f'DESCRIBE {lake_query}').fetchall() == fixture.execute(f'DESCRIBE {query}').fetchall()
            assert fixture.execute(f'({lake_query}) EXCEPT ALL ({query})').fetchall() == []
            assert fixture.execute(f'({query}) EXCEPT ALL ({lake_query})').fetchall() == []
        # Compile every saved question against the publication shape, without API calls.
        fixture.execute('CREATE SCHEMA casebook')
        for table, (query, _, _) in publisher['TABLES'].items():
            fixture.execute(f'CREATE TABLE casebook.{table} AS {query}')
        fixture.execute('CREATE TABLE casebook.publish_status (relation VARCHAR, row_count BIGINT, '
                     'fixture_revision BIGINT, fixture_cutoff TIMESTAMP, published_at TIMESTAMP)')
        setup = ast.parse((ROOT / 'scripts/setup_apps.py').read_text())
        questions = next(ast.literal_eval(node.value) for node in ast.walk(setup)
                         if isinstance(node, ast.Assign)
                         and any(isinstance(target, ast.Name) and target.id == 'questions' for target in node.targets))
        assert len(questions) == 7
        for _, query in questions:
            fixture.execute(query).fetchall()
    sql = io.StringIO()
    with contextlib.redirect_stdout(sql):
        publisher['main']()
    text = sql.getvalue()
    assert text.startswith('BEGIN;') and text.strip().endswith('COMMIT;')
    assert 'CREATE SCHEMA' not in text, 'Publisher must not need database-level CREATE permission'
    assert 'SCHEMA public' not in text, 'Publisher must not modify an administrator-owned schema'
    assert text.count('COPY casebook.') == len(publisher['TABLES']) + 1
    assert 'fixture_revision' in text and 'fixture_cutoff' in text
    assert 'GRANT SELECT ON ALL TABLES IN SCHEMA casebook TO casebook_reader, analyst_sandbox_writer;' in text
    print('PASS: synthetic rules, lake/direct publication parity, keys/foreign keys, seven saved queries, transactional SQL and reporting grants.')


if __name__ == '__main__':
    main()
