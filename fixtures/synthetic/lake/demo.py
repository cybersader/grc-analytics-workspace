# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["duckdb==1.4.4"]
# ///
"""Seed once, then open a new read-only DuckLake session to verify and build the demo."""
import argparse
import json
from pathlib import Path
import duckdb

HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parents[2] / '.local-casebook'


def quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def connect(folder, readonly):
    con = duckdb.connect(config={'threads': '2', 'memory_limit': '400MB'})
    try:
        con.execute('LOAD ducklake')
    except duckdb.Error:
        con.execute("INSTALL ducklake FROM 'https://extensions.duckdb.org'")
        con.execute('LOAD ducklake')
    uri = 'ducklake:' + str(folder / 'catalog.ducklake')
    con.execute(f"ATTACH {quote(uri)} AS demo (DATA_PATH {quote(folder / 'data')}{', READ_ONLY' if readonly else ''})")
    con.execute('USE demo')
    return con


def checked(con, sql, expected):
    actual = con.sql(sql).fetchone()[0]
    if actual != expected:
        raise ValueError(f'{sql}: expected {expected}, got {actual}')


def verify(con):
    checked(con, 'SELECT count(*) FROM vendors', 29)
    checked(con, 'SELECT count(*) FROM vendor_findings', 70)
    checked(con, "SELECT count(*) FROM vendor_findings WHERE review_state='Past due'", 24)
    checked(con, 'SELECT count(*) FROM accounts', 147)
    checked(con, 'SELECT count(DISTINCT review_id) FROM access_findings', 147)
    checked(con, "SELECT count(*) FROM access_findings WHERE review_state='Overdue'", 10)
    checked(con, 'SELECT count(*) FROM employees', 111)
    checked(con, 'SELECT count(DISTINCT assignment_id) FROM policy_findings', 444)
    checked(con, "SELECT count(*) FROM policy_findings WHERE completion_state='Overdue'", 37)
    checked(con, "SELECT count(*)>0 FROM ducklake_list_files('demo','access_reviews')", True)
    checked(con, 'SELECT count(*)>0 FROM demo.snapshots()', True)


def records(con, query):
    result = con.execute(query)
    keys = [c[0] for c in result.description]
    return [dict(zip(keys, row)) for row in result.fetchall()]


def export(con, folder):
    cases = [
        ('Vendor assurance', 'Review state', 'Assurance', 'Company', 'Vendor relationships',
         'SELECT company AS Company,vendor AS Vendor,owner AS Owner,review_state AS "Review state",assurance_state AS Assurance,1 AS n FROM vendor_findings ORDER BY company,vendor'),
        ('Quarterly access reviews', 'Application', 'Review state', 'Company', 'Account reviews',
         "SELECT company AS Company,application AS Application,account AS Account,employee AS Employee,department AS Department,reviewer AS Reviewer,quarter AS Quarter,due_date::VARCHAR AS \"Due date\",coalesce(decision,'Undecided') AS Decision,review_state AS \"Review state\",1 AS n FROM access_findings ORDER BY company,application,account"),
        ('Policy attestations', 'Department', 'Completion state', 'Company', 'Policy assignments',
         'SELECT company AS Company,employee AS Employee,department AS Department,policy AS Policy,due_date::VARCHAR AS "Due date",attested_on::VARCHAR AS "Attested on",attestation_state AS Attestation,completion_state AS "Completion state",1 AS n FROM policy_findings ORDER BY company,employee,policy'),
    ]
    payload = [dict(name=name,row=row,column=col,filter=filt,unit=unit,records=records(con,query)) for name,row,col,filt,unit,query in cases]
    page = (HERE/'pivot.html').read_text().replace('/*DATA*/null', json.dumps(payload).replace('<','\\u003c'))
    (folder/'pivot.html').write_text(page)
    print('Verified DuckDB', duckdb.__version__, 'and DuckLake snapshots:', con.sql('SELECT count(*) FROM demo.snapshots()').fetchone()[0])
    for case in payload:
        print(case['name'], sum(r['n'] for r in case['records']), case['unit'])
    print('Interactive report:', folder/'pivot.html')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=DEFAULT)
    args = parser.parse_args()
    folder = args.directory.resolve()
    if not folder.exists():
        folder.mkdir(parents=True, exist_ok=False)
        with connect(folder, False) as con:
            con.execute('BEGIN')
            con.execute((HERE/'seed.sql').read_text())
            con.execute('COMMIT')
    elif not (folder/'catalog.ducklake').is_file():
        parser.error('Existing directory has no casebook catalog; choose a fresh directory.')
    with connect(folder, True) as con:
        verify(con)
        export(con, folder)


if __name__ == '__main__':
    main()
