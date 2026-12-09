#!/usr/bin/env python3
"""Build the static security and identity pages. Standard library only.

Supports the headings, paragraphs, lists, links and tables used by these pages,
not arbitrary Markdown. Pages deploys the committed HTML without a build step.
"""
from html import escape
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PAGES = {
    'security-status': 'Security status and adoption checklist',
    'identity': 'Optional identity and offboarding',
    'operations': 'Enterprise patching and container security',
}


def inline(text):
    for name in PAGES:
        text = text.replace(f']({name}.md)', f']({name}.html)')
    text = escape(text)
    text = text.replace('](../stack/', '](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/')
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', text)


def render(name='security-status'):
    blocks = []
    source = (HERE / f'{name}.md').read_text()
    if source.startswith('---\n'):
        _, source = source[4:].split('\n---\n', 1)
    for block in source.strip().split('\n\n'):
        if block.startswith('## '):
            title = block[3:]
            anchor = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
            blocks.append(f'<h2 id="{anchor}">' + inline(title) + '</h2>')
        elif block.startswith('# '):
            blocks.append('<h1>' + inline(block[2:]) + '</h1>')
        elif block.startswith('- '):
            lines = block.splitlines()
            assert all(line.startswith('- ') for line in lines), 'Unsupported list layout'
            blocks.append('<ul>' + ''.join('<li>' + inline(line[2:]) + '</li>' for line in lines) + '</ul>')
        elif block.startswith('|'):
            rows = [[cell.strip() for cell in line.strip('|').split('|')] for line in block.splitlines()]
            assert len(rows) >= 2 and all(re.fullmatch(r':?-+:?', cell) for cell in rows[1]), 'Invalid table header'
            assert all(len(row) == len(rows[0]) for row in rows), 'Invalid table width'
            header = '<thead><tr>' + ''.join('<th scope="col">' + inline(cell) + '</th>' for cell in rows[0]) + '</tr></thead>'
            body = '<tbody>' + ''.join('<tr>' + ''.join('<td>' + inline(cell) + '</td>' for cell in row) + '</tr>' for row in rows[2:]) + '</tbody>'
            blocks.append('<div class="table-scroll"><table>' + header + body + '</table></div>')
        else:
            assert not block.startswith(('#', '```', '>')), 'Unsupported Markdown block'
            blocks.append('<p>' + inline(block.replace('\n', ' ')) + '</p>')
    content = f'''<!doctype html>
<!-- Generated from {name}.md by build_pages.py; edit the Markdown. -->
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{PAGES[name]}</title><link rel="stylesheet" href="site.css"></head>
<body><main><nav><a href="index.html">Documentation</a> | <a href="architecture.html">Architecture</a></nav>
''' + '\n'.join(blocks) + '\n</main></body></html>\n'
    return HERE / f'{name}.html', content


if __name__ == '__main__':
    for name in PAGES:
        path, content = render(name)
        path.write_text(content)
        print('Wrote', path.name)
