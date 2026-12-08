#!/usr/bin/env python3
"""Generate the reusable graph from the annotated, canonical detailed SVG.

Edit labels, details, status and connections in architecture.html, then run:
python3 -I docs/build_architecture.py
No browser, JavaScript bundle or third-party parser is required.
"""
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent


def diagram_elements():
    page = (HERE / 'architecture.html').read_text()
    root = ET.fromstring(page[page.index('<svg '):page.index('</svg>') + 6])

    def walk(element, tx=0.0, ty=0.0, in_defs=False):
        if element.tag == 'defs':
            return
        transform = element.get('transform', '')
        match = re.search(r'translate\(\s*([-\d.]+)[ ,]+([-\d.]+)\s*\)', transform)
        if match:
            tx += float(match[1])
            ty += float(match[2])
        in_defs = in_defs or element.tag == 'defs'
        bounds = {'x': float(element.get('x', 0)) + tx,
                  'y': float(element.get('y', 0)) + ty,
                  'width': float(element.get('width', 0)),
                  'height': float(element.get('height', 0))}
        yield element, bounds, in_defs, ty
        for child in element:
            yield from walk(child, tx, ty, in_defs)

    return list(walk(root))


def inside(container, point):
    return (container['x'] <= point['x'] <= container['x'] + container['width'] and
            container['y'] <= point['y'] <= container['y'] + container['height'])


def graph():
    elements = diagram_elements()
    texts = [(element, bounds) for element, bounds, in_defs, _ in elements
             if element.tag == 'text' and not in_defs]
    nodes, edges = [], []
    for element, bounds, in_defs, offset_y in elements:
        if in_defs:
            continue
        # Legend samples and type/status badges are notation, not architecture nodes.
        if element.tag == 'rect' and element.get('class') in {
                'zone', 'ctr', 'ext', 'panel', 'gate', 'net', 'inner', 'tmu', 'tok', 'tin'} and bounds['y'] < 1662:
            assert element.get('data-node'), 'Semantic box lacks a stable node ID'
        if element.tag == 'path' and 'a' in element.get('class', '').split() and offset_y < 1662:
            assert element.get('data-edge'), 'Connection lacks a stable edge ID'
        if element.get('data-node'):
            node_id = element.get('data-node')
            assert node_id == element.get('id'), 'SVG id must equal data-node'
            lines = [''.join(text.itertext()).strip() for text, point in texts if inside(bounds, point)]
            # Credential creation is intentionally drawn just outside the database card.
            if node_id == 'postgres':
                lines += [''.join(text.itertext()).strip() for text, point in texts
                          if inside({'x':900,'y':535,'width':236,'height':26}, point)]
            if node_id == 'ticketing-source':
                lines += [''.join(text.itertext()).strip() for text, point in texts
                          if inside({'x':190,'y':1390,'width':560,'height':80}, point)]
            nodes.append({'id': node_id, 'label': element.get('data-label'),
                          'group': element.get('data-group'), 'type': element.get('data-type'),
                          'details': '\n'.join(dict.fromkeys(lines)),
                          'status': element.get('data-status'), 'bounds': bounds})
        if element.get('data-edge'):
            edge_id = element.get('data-edge')
            assert edge_id == element.get('id'), 'SVG id must equal data-edge'
            edges.append({'id': edge_id, 'from': element.get('data-from'), 'to': element.get('data-to'),
                          'label': element.get('data-label'), 'protocol': element.get('data-protocol'),
                          'key_notes': element.get('data-key-notes'),
                          'optional': 'opt' in element.get('class', '').split(),
                          'bidirectional': bool(element.get('marker-start'))})
    node_ids = {node['id'] for node in nodes}
    all_ids = [item['id'] for item in nodes + edges]
    assert len(all_ids) == len(set(all_ids)), 'Duplicate architecture ID'
    for node in nodes:
        assert node['label'] and node['group'] and node['type'] and node['details'], node['id']
        assert node['status'] in {'planned', 'tested', 'to-do'}, node['id']
        parents = [parent for parent in nodes if parent['id'] != node['id'] and
                   inside(parent['bounds'], node['bounds']) and
                   inside(parent['bounds'], {'x':node['bounds']['x']+node['bounds']['width'],
                                             'y':node['bounds']['y']+node['bounds']['height']})]
        if parents:
            node['parent'] = min(parents, key=lambda p: p['bounds']['width']*p['bounds']['height'])['id']
    for edge in edges:
        assert edge['from'] in node_ids and edge['to'] in node_ids, edge['id']
        assert edge['label'] and edge['protocol'] and edge['key_notes'], edge['id']
    return {'schema_version': 1, 'source': '../architecture.html',
            'status_scope': 'Deployment acceptance: to-do includes configured but not runtime-verified components; planned integrations are not implemented. Static diagram checks do not establish a tested deployment.',
            'nodes': nodes, 'edges': edges}


def render():
    return HERE / 'architecture/architecture.json', json.dumps(graph(), ensure_ascii=False, indent=2) + '\n'


if __name__ == '__main__':
    path, content = render()
    path.parent.mkdir(exist_ok=True)
    path.write_text(content)
    print('Wrote', path.relative_to(HERE))
