#!/usr/bin/env python3
"""Export overview and full architecture as self-contained light/dark SVGs.

Run: python3 -I docs/assets/export_svg.py
The HTML diagrams are the sources of truth. Standard library only.
"""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent


def resolve(css, colors):
    pattern = r'var\(--([\w-]+)(?:,\s*([^()]*))?\)'
    while 'var(' in css:
        updated = re.sub(pattern, lambda m: colors.get(m[1], m[2] or ''), css)
        if updated == css:
            raise ValueError('Unresolved CSS variable')
        css = updated
    return css


def render():
    sources = [(HERE / 'workspace-architecture.html', 'workspace-architecture'),
               (HERE.parent / 'architecture.html', 'architecture-full')]
    for source, prefix in sources:
        page = source.read_text()
        blocks = re.findall(r':root\s*\{(.*?)\}', page, re.S)
        palettes = []
        for block in blocks:
            colors = {key: resolve(value.strip(), {}) for key, value in
                      re.findall(r'--([\w-]+):\s*([^;]+);', block)}
            palettes.append({**(palettes[0] if palettes else {}), **colors})
        if '/* diagram:start */' in page:
            css = page.split('/* diagram:start */', 1)[1].split('/* diagram:end */', 1)[0]
        else:
            css = page[page.index('  text {'):page.index('</style>')]
        svg = page[page.index('<svg '):page.index('</svg>') + 6]
        width, height = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg).groups()
        svg = svg.replace('<svg ', f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" ', 1)
        for theme, colors in zip(('light', 'dark'), palettes):
            body = svg.replace('</defs>', '</defs><style>' + css + '</style>' +
                               f'<rect width="{width}" height="{height}" fill="var(--bg)"/>', 1)
            body = resolve(body, colors)
            assert 'var(' not in body and 'href="http' not in body
            ET.fromstring(body)
            yield HERE / f'{prefix}-{theme}.svg', body + '\n'


def main():
    for path, text in render():
        path.write_text(text)
        print('Wrote', path.name)


if __name__ == '__main__':
    main()
