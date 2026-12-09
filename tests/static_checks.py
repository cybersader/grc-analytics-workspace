#!/usr/bin/env python3
"""Dependency-free source checks. These do not assert container runtime safety."""
import ast
import csv
import json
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
    with (ROOT / 'fixtures/synthetic/company_controls.csv').open() as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 12 and all(r['record_id'].startswith('DEMO-') for r in rows)
    assert len({r['company'] for r in rows}) == 3
    module = runpy.run_path(str(ROOT / 'docs/assets/export_svg.py'))
    for path, expected in module['render']():
        assert path.read_text() == expected, f'Regenerate {path.name}'
    page_builder = runpy.run_path(str(ROOT / 'docs/build_pages.py'))
    path, expected = page_builder['render']()
    assert path.read_text() == expected, f'Regenerate {path.name}'
    graph_builder = runpy.run_path(str(ROOT / 'docs/build_architecture.py'))
    graph_path, expected_graph = graph_builder['render']()
    assert graph_path.read_text() == expected_graph, 'Regenerate architecture.json'
    data = json.loads(graph_path.read_text())
    elements = graph_builder['diagram_elements']()
    for kind in ('node', 'edge'):
        svg_ids = {element.get('data-' + kind) for element, *_ in elements if element.get('data-' + kind)}
        json_ids = {item['id'] for item in data[kind + 's']}
        assert svg_ids == json_ids, f'SVG/JSON {kind} IDs differ'
    for page in (ROOT / 'docs').rglob('*.md'):
        source = page.read_text()
        assert source.startswith('---\n'), f'Missing frontmatter: {page.name}'
        frontmatter = source.split('\n---\n', 1)[0]
        assert '\ntitle:' in frontmatter and '\ndescription:' in frontmatter, page.name
    detail = (ROOT / 'docs/architecture.html').read_text()
    assert '<script' not in detail, 'Published diagram must stay static'
    assert 'Job scheduler (Windmill): add your own jobs' in detail
    assert 'option, not included/tested' in detail
    assert not {'ingest-step', 'copy-step', 'seaweedfs', 'data-lake'} & {n['id'] for n in data['nodes']}
    assert 'scripts/publish_demo.py' in detail and 'psql -U casebook_publisher -d reporting' in detail
    assert {'vpn-option', 'lan-option', 'nginx-proxy-manager-option', 'traefik-option',
            'caddy-proxy-option', 'existing-waf-option', 'oidc-option', 'docker-engine-option',
            'kubernetes-option', 'storage-option', 'history-option', 'scheduler-option',
            'analysis-option'} <= {n['id'] for n in data['nodes']}
    assert len((ROOT / 'stack/hub.Dockerfile').read_text().splitlines()) == 4
    assert not (ROOT / 'stack/kernel.Dockerfile').exists()
    quickstart = (ROOT / 'scripts/quickstart').read_text()
    assert '-U casebook_publisher -d reporting' in quickstart and '-U postgres' not in quickstart
    for path in (ROOT / 'docs').rglob('*.html'):
        for link in re.findall(r'(?:href|src)="([^"]+)"', path.read_text()):
            if '://' not in link and not link.startswith('#'):
                target = link.split('#')[0].split('?')[0]
                assert (path.parent / target).exists(), f'Broken HTML link in {path.name}: {link}'
    for path in files:
        if path.suffix == '.md':
            for link in re.findall(r'\]\(([^)]+)\)', path.read_text()):
                if '://' not in link and not link.startswith('#'):
                    assert (path.parent / link.split('#')[0]).exists(), f'Broken link in {path.name}: {link}'
    print('PASS: source syntax, synthetic CSV, SVG exports, graph IDs/metadata, frontmatter and documentation links.')


if __name__ == '__main__':
    main()
