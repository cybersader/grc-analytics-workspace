#!/usr/bin/env python3
"""Prepare self-contained test pages for static diagram layout checks.

Run: python3 -I tests/prepare_diagram_checks.py
Render at 728 and 1100 CSS pixels, light and dark. Failures throw; passes appear
in the console. No browser, server or dependency installation is launched here.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.local-diagram-checks'


def main():
    OUT.mkdir(exist_ok=True)
    tests = (ROOT / 'tests/diagram_browser_checks.js').read_text()
    for source, name in [('docs/architecture.html', 'detailed.html'),
                         ('docs/assets/workspace-architecture.html', 'overview.html')]:
        page = (ROOT / source).read_text()
        result = page.replace('</body>', '<script>' + tests + '</script></body>')
        (OUT / name).write_text(result)
        print('Wrote', name)


if __name__ == '__main__':
    main()
