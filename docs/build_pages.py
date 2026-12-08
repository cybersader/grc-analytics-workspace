#!/usr/bin/env python3
"""Build the static security page from its Markdown source. Standard library only.

This intentionally supports only the headings, paragraphs, lists and inline
emphasis/code used in security-status.md, and rejects other block syntax.
Run before committing doc changes; Pages deploys docs without a build step.
"""
from html import escape
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def inline(text):
    text = escape(text)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    return re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)


def render():
    blocks = []
    source = (HERE / 'security-status.md').read_text()
    if source.startswith('---\n'):
        _, source = source[4:].split('\n---\n', 1)
    for block in source.strip().split('\n\n'):
        if block.startswith('## '):
            blocks.append('<h2>' + inline(block[3:]) + '</h2>')
        elif block.startswith('# '):
            blocks.append('<h1>' + inline(block[2:]) + '</h1>')
        elif block.startswith('- '):
            lines = block.splitlines()
            assert all(line.startswith('- ') for line in lines), 'Unsupported list layout'
            blocks.append('<ul>' + ''.join('<li>' + inline(line[2:]) + '</li>' for line in lines) + '</ul>')
        else:
            assert not block.startswith(('#', '```', '>', '|')), 'Unsupported Markdown block'
            blocks.append('<p>' + inline(block.replace('\n', ' ')) + '</p>')
    content = '''<!doctype html>
<!-- Generated from security-status.md by build_pages.py; edit the Markdown. -->
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Security status and adoption checklist</title><link rel="stylesheet" href="site.css"></head>
<body><main><nav><a href="index.html">Documentation</a> | <a href="architecture.html">Architecture</a></nav>
''' + '\n'.join(blocks) + '\n</main></body></html>\n'
    return HERE / 'security-status.html', content


if __name__ == '__main__':
    path, content = render()
    path.write_text(content)
    print('Wrote', path.name)
