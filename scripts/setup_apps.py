#!/usr/bin/env python3
"""Initialize only this localhost demo; reruns reuse named content, never reset accounts."""
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
OPENER = build_opener(ProxyHandler({}))


def credentials():
    return dict(line.split('=', 1) for line in (ROOT / 'stack/.env').read_text().splitlines()
                if line and not line.startswith('#'))


def call(port, path, method='GET', body=None, headers=None):
    headers = dict(headers or {})
    data = None
    if body is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(body).encode()
    request = Request(f'http://127.0.0.1:{port}/api{path}', data=data, headers=headers, method=method)
    try:
        with OPENER.open(request, timeout=120) as response:
            raw = response.read().decode()
    except HTTPError as error:
        # Never dump response bodies: they may contain connection credentials.
        raise RuntimeError(f'Local API port {port}, {path}: HTTP {error.code}') from None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def main():
    cfg = credentials()
    password, email = cfg['DEMO_ADMIN_PASSWORD'], cfg['DEMO_ADMIN_EMAIL']
    properties = call(18277, '/session/properties')
    token = properties.get('setup-token')
    if token:
        call(18277, '/setup', 'POST', {
            'token': token,
            'user': {'first_name': 'Demo', 'last_name': 'Analyst', 'email': email, 'password': password},
            'prefs': {'site_name': 'Synthetic GRC workspace', 'allow_tracking': False},
        })
    session = call(18277, '/session', 'POST', {'username': email, 'password': password})['id']
    auth = {'X-Metabase-Session': session}
    def mb(path, method='GET', body=None):
        return call(18277, path, method, body, auth)
    databases = mb('/database')['data']
    name = 'Synthetic GRC casebook'
    database = next((d for d in databases if d['name'] == name), None)
    if database is None:
        database = mb('/database', 'POST', {
            'name': name, 'engine': 'postgres', 'details': {
                'host': 'postgres', 'port': 5432, 'dbname': 'reporting', 'user': 'casebook_reader',
                'password': cfg['READER_PASSWORD'], 'ssl': False, 'schema-filters-type': 'inclusion',
                'schema-filters-patterns': 'casebook,analyst_sandbox'},
            'is_full_sync': True, 'is_on_demand': False})
    collection_name = 'Synthetic investigations'
    collection = next((c for c in mb('/collection') if c['name'] == collection_name), None)
    if collection is None:
        collection = mb('/collection', 'POST', {'name': collection_name, 'description': 'Invented learning examples only.'})
    questions = [
        ('Past-due vendor reviews', "SELECT company, vendor, owner, next_review_due, assurance_state FROM casebook.vendor_findings WHERE review_state='Past due' ORDER BY next_review_due, company, vendor"),
        ('Vendor assurance summary', 'SELECT owner, review_state, assurance_state, count(*) AS relationships FROM casebook.vendor_findings GROUP BY 1,2,3 ORDER BY 1,2,3'),
        ('Quarterly access review queue', "SELECT company, application, account, employee, reviewer, due_date, decision, review_state FROM casebook.access_findings WHERE decision IS NULL ORDER BY due_date, company, application, account"),
        ('Access decisions by application', 'SELECT company, application, decision, review_state, count(*) AS account_reviews FROM casebook.access_findings GROUP BY 1,2,3,4 ORDER BY 1,2,3,4'),
        ('Policy attestation progress', 'SELECT company, department, policy, completion_state, count(*) AS assignments FROM casebook.policy_findings GROUP BY 1,2,3,4 ORDER BY 1,2,3,4'),
        ('Overdue policy attestations', "SELECT company, employee, department, policy, due_date FROM casebook.policy_findings WHERE completion_state='Overdue' ORDER BY due_date, company, employee, policy"),
        ('Demo data freshness', 'SELECT relation, row_count, fixture_revision, fixture_cutoff, published_at FROM casebook.publish_status ORDER BY relation'),
    ]
    existing = mb('/card')
    cards = []
    for title, sql in questions:
        card = next((c for c in existing if c['name'] == title and c.get('collection_id') == collection['id']), None)
        if card is None:
            card = mb('/card', 'POST', {'name': title, 'display': 'table',
                'collection_id': collection['id'], 'visualization_settings': {},
                'dataset_query': {'database': database['id'], 'type': 'native', 'native': {'query': sql}}})
        cards.append(card)
    title = 'Synthetic GRC reviews'
    dashboard = next((d for d in mb('/dashboard') if d['name'] == title and d.get('collection_id') == collection['id']), None)
    if dashboard is None:
        dashboard = mb('/dashboard', 'POST', {'name': title, 'collection_id': collection['id'], 'parameters': []})
    if not mb(f"/dashboard/{dashboard['id']}").get('dashcards'):
        mb(f"/dashboard/{dashboard['id']}", 'PUT', {'dashcards': [
            {'id': -(index + 1), 'card_id': card['id'], 'row': index * 5, 'col': 0,
             'size_x': 24, 'size_y': 5, 'parameter_mappings': [], 'visualization_settings': {}}
            for index, card in enumerate(cards)]})
    mb('/session', 'DELETE')

    # The upstream first-login password is public; rotate it before declaring readiness.
    identity = 'admin@windmill.dev'
    try:
        token = call(18282, '/auth/login', 'POST', {'email': identity, 'password': password})
    except RuntimeError:
        token = call(18282, '/auth/login', 'POST', {'email': identity, 'password': 'changeme'})
        call(18282, '/users/setpassword', 'POST', {'password': password}, {'Authorization': 'Bearer ' + token})
    call(18282, '/users/whoami', headers={'Authorization': 'Bearer ' + token})
    print('Demo reporting connection, saved questions and dashboard configured; initial job-console password replaced.')


if __name__ == '__main__':
    main()
