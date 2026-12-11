#!/usr/bin/env python3
"""Dependency-free source checks. These do not assert container runtime safety."""
import ast
import csv
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def main():
    files = [p for p in ROOT.rglob('*') if p.is_file()
             and not any(part.startswith(('.git', '.local-', '.venv', '__pycache__')) for part in p.relative_to(ROOT).parts)]
    for path in files:
        if path.suffix == '.py':
            ast.parse(path.read_text(), filename=str(path.relative_to(ROOT)))
        if path.suffix == '.svg':
            ET.fromstring(path.read_text())
        if path.suffix in ('.md', '.html', '.svg'):
            assert chr(183) not in path.read_text(), f'Unexpected separator in {path.name}'
    subprocess.run(['bash', '-n', str(ROOT / 'scripts/quickstart')], check=True)
    subprocess.run(['bash', '-n', str(ROOT / 'scripts/doctor')], check=True)
    # An invalid mode stays non-executing even if the engine refusal regresses.
    refused = subprocess.run([str(ROOT / 'scripts/quickstart'), '--invalid-test-mode'],
        env={**os.environ, 'STACK_ENGINE': 'docker'}, capture_output=True, text=True, timeout=10)
    assert refused.returncode == 2 and 'internal-only network ports' in refused.stderr
    with (ROOT / 'fixtures/synthetic/company_controls.csv').open() as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 12 and all(r['record_id'].startswith('DEMO-') for r in rows)
    assert len({r['company'] for r in rows}) == 3
    module = runpy.run_path(str(ROOT / 'docs/assets/export_svg.py'))
    for path, expected in module['render']():
        assert path.read_text() == expected, f'Regenerate {path.name}'
    assert (ROOT / 'publish.yml').exists(), 'Missing publish.yml'
    publish_cfg = (ROOT / 'publish.yml').read_text()
    for entry in ('"docs/**"', '"stack/**/*.md"', '"examples/**/*.md"', '"fixtures/**/*.md"', '"SECURITY.md"', '"CONTRIBUTING.md"'):
        assert entry in publish_cfg, f'Missing allow entry in publish.yml: {entry}'
    site_yml = (ROOT / '.cyberbaser/site.yml').read_text()
    assert 'baseUrl: cybersader.github.io/grc-analytics-workspace' in site_yml, 'Unexpected site.baseUrl'
    assert 'repository: cybersader/grc-analytics-workspace' in site_yml, 'Unexpected source.repository'
    assert 'stylesheet: site.css' in site_yml, 'Missing appearance.stylesheet'
    assert (ROOT / '.cyberbaser/site.css').read_text().strip(), 'Empty .cyberbaser/site.css'
    readme_text = (ROOT / 'README.md').read_text()
    assert readme_text.startswith('---\n'), 'Missing frontmatter in README.md'
    readme_fm = readme_text.split('\n---\n', 1)[0]
    assert '\ncb-publish: true' in readme_fm and '\nslug: index' in readme_fm, 'README.md must set cb-publish: true and slug: index'
    assert '](architecture.html)' not in (ROOT / 'docs/architecture.md').read_text(), 'docs/architecture.md must not link relatively to architecture.html'
    realm = json.loads((ROOT / 'stack/identity/realm.json').read_text())
    assert realm['realm'] == 'analytics'
    assert all(not client['directAccessGrantsEnabled'] for client in realm['clients'])
    assert all(client['secret'].startswith('${IDENTITY_') for client in realm['clients'])
    identity_compose = (ROOT / 'stack/identity/compose.identity.yaml').read_text()
    assert 'ports:' not in identity_compose and 'build:' not in identity_compose
    assert 'userPassword:' not in (ROOT / 'stack/identity/directory.ldif').read_text()
    graph_builder = runpy.run_path(str(ROOT / 'docs/build_architecture.py'))
    graph_path, expected_graph = graph_builder['render']()
    assert graph_path.read_text() == expected_graph, 'Regenerate architecture.json'
    data = json.loads(graph_path.read_text())
    elements = graph_builder['diagram_elements']()
    for kind in ('node', 'edge'):
        svg_ids = {element.get('data-' + kind) for element, *_ in elements if element.get('data-' + kind)}
        json_ids = {item['id'] for item in data[kind + 's']}
        assert svg_ids == json_ids, f'SVG/JSON {kind} IDs differ'
    route_targets = set()
    for page in files:
        if page.suffix != '.md':
            continue
        source = page.read_text()
        assert source.startswith('---\n'), f'Missing frontmatter: {page.relative_to(ROOT)}'
        frontmatter = source.split('\n---\n', 1)[0]
        assert '\ntitle:' in frontmatter and '\ndescription:' in frontmatter, page.relative_to(ROOT)
        if page == ROOT / 'README.md' or ROOT / 'docs' in page.parents:
            assert not re.search(r'^draft:\s*true\b', frontmatter, re.M), f'Unexpected draft: true in {page.relative_to(ROOT)}'
        slug_match = re.search(r'^slug:\s*([^\s#]+)', frontmatter, re.M)
        if slug_match:
            route_targets.add(f'{slug_match.group(1).strip()}.html')
        alias_inline = re.search(r'^aliases:\s*\[([^\]]+)\]', frontmatter, re.M)
        if alias_inline:
            for item in alias_inline.group(1).split(','):
                if item.strip():
                    route_targets.add(f'{item.strip()}.html')
        alias_block = re.search(r'^aliases:\s*\n((?:[ \t]*-[ \t]*[^\n]+\n?)+)', frontmatter, re.M)
        if alias_block:
            for item in re.findall(r'^[ \t]*-[ \t]*([^\s#]+)', alias_block.group(1), re.M):
                route_targets.add(f'{item.strip()}.html')
    detail = (ROOT / 'docs/architecture.html').read_text()
    assert '<script' not in detail, 'Published diagram must stay static'
    assert 'Job scheduler: Windmill (default)' in detail
    assert 'option, not included/tested' in detail
    assert {'seaweedfs', 'data-lake', 'lake-index'} <= {n['id'] for n in data['nodes']}
    edges = {edge['id']: edge for edge in data['edges']}
    assert edges['worker-objects']['protocol'] == 'S3 API'
    assert edges['worker-lake-index']['protocol'] == 'PostgreSQL'
    assert edges['jobs-reporting']['protocol'] == 'PostgreSQL COPY/INSERT'
    assert 'S3 API, access key' in detail and 'PostgreSQL, lake index login' in detail
    assert 'PostgreSQL COPY/INSERT, publisher login' in detail
    compose = (ROOT / 'stack/compose.yaml').read_text()
    assert 'networks: [default, lake]' in compose
    assert 'LAKE_PASSWORD: ${LAKE_PASSWORD:?' in compose
    assert 'CREATE DATABASE lake_index OWNER lake_writer' in (ROOT / 'stack/init.sql').read_text()
    credentials = json.loads((ROOT / 'stack/seaweedfs-s3.json').read_text())
    assert credentials['identities'][0]['actions'] == ['Read:lake', 'Write:lake', 'List:lake', 'Tagging:lake']
    job = (ROOT / 'stack/examples/windmill/lake_snapshot.py').read_text()
    assert 'https://extensions.duckdb.org' in job and "'httpfs', 'postgres', 'ducklake'" in job
    assert 'scripts/publish_demo.py' in detail and 'psql -U casebook_publisher -d reporting' in detail
    assert {'vpn-option', 'lan-option', 'nginx-proxy-manager-option', 'traefik-option',
            'caddy-proxy-option', 'existing-waf-option', 'oidc-option', 'docker-engine-option',
            'kubernetes-option', 'storage-option', 'history-option', 'scheduler-option',
            'analysis-option'} <= {n['id'] for n in data['nodes']}
    hub_lines = [l for l in (ROOT / 'stack/hub.Dockerfile').read_text().splitlines() if l.strip() and not l.lstrip().startswith('#')]
    assert len(hub_lines) == 4 and 'target.origin' in hub_lines[-1]
    assert not (ROOT / 'stack/kernel.Dockerfile').exists()
    quickstart = (ROOT / 'scripts/quickstart').read_text()
    assert '-U casebook_publisher -d reporting' in quickstart and '-U postgres' not in quickstart
    for path in (ROOT / 'docs').rglob('*.html'):
        for link in re.findall(r'(?:href|src)="([^"]+)"', path.read_text()):
            if '://' not in link and not link.startswith('#'):
                target = link.split('#')[0].split('?')[0]
                assert (path.parent / target).exists() or (path.parent == ROOT / 'docs' and target in route_targets), (
                    f'Broken HTML link in {path.name}: {link}'
                )
    for path in files:
        if path.suffix == '.md':
            for link in re.findall(r'\]\(([^)]+)\)', path.read_text()):
                if '://' not in link and not link.startswith('#'):
                    target = link.split('#')[0]
                    assert '../' not in target, f'Use repo-root /... instead of ../ in {path.relative_to(ROOT)}: {link}'
                    resolved = (ROOT / target.lstrip('/')) if target.startswith('/') else (path.parent / target)
                    assert resolved.exists(), f'Broken link in {path.relative_to(ROOT)}: {link}'
    print('PASS: source syntax, synthetic CSV, SVG exports, graph IDs/metadata, frontmatter and documentation links.')


if __name__ == '__main__':
    main()
