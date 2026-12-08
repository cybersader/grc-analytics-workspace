#!/usr/bin/env python3
"""Dependency-free source checks. These do not assert container runtime safety."""
import ast
import csv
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
    module = runpy.run_path(str(ROOT / 'docs/diagrams/export_svg.py'))
    for path, expected in module['render']():
        assert path.read_text() == expected, f'Regenerate {path.name}'
    for path in files:
        if path.suffix == '.md':
            for link in re.findall(r'\]\(([^)]+)\)', path.read_text()):
                if '://' not in link and not link.startswith('#'):
                    assert (path.parent / link.split('#')[0]).exists(), f'Broken link in {path.name}: {link}'
    print('PASS: Python syntax, shell syntax, synthetic CSV, SVG XML/exports and local documentation links.')


if __name__ == '__main__':
    main()
