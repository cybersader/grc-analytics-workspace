#!/usr/bin/env python3
"""Export the editable HTML map to self-contained, theme-specific README SVGs.

Run: python3 -I docs/diagrams/export_svg.py
Only uses the standard library. No browser, network requests or absolute paths.
"""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent


def render():
    page = (HERE / 'workspace-architecture.html').read_text()
    blocks = re.findall(r':root\s*\{(.*?)\}', page, re.S)
    palettes = [dict(re.findall(r'--([a-z]+):\s*([^;]+);', block)) for block in blocks]
    css = page.split('/* diagram:start */', 1)[1].split('/* diagram:end */', 1)[0]
    svg = page[page.index('<svg '):page.index('</svg>') + 6]
    symbols = (HERE / 'symbols.svg').read_text().split('<defs>', 1)[1].split('</defs>', 1)[0]
    svg = svg.replace('<defs>', '<defs>' + symbols, 1).replace('symbols.svg#', '#')
    svg = svg.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="850" ', 1)
    for theme, colors in zip(('light', 'dark'), palettes):
        body = svg.replace('</defs>', '</defs><style>' + css + '</style>' +
                           '<rect width="1080" height="850" fill="var(--bg)"/>', 1)
        body = re.sub(r'var\(--([a-z]+)\)', lambda match: colors[match.group(1)], body)
        assert 'var(' not in body and 'href="http' not in body
        ET.fromstring(body)
        yield HERE / f'workspace-architecture-{theme}.svg', body + '\n'


def main():
    for path, text in render():
        path.write_text(text)
        print('Wrote', path.name)


if __name__ == '__main__':
    main()
