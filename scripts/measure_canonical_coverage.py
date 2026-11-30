#!/usr/bin/env python3
"""Measure canonical payload field coverage in code_index (read-only)."""
import collections, json, urllib.request
Q = 'http://127.0.0.1:6333'
FIELDS = ['source_type', 'source_id', 'repo', 'status', 'authority',
          'source_modified_at', 'ingested_at', 'git_commit', 'branch']


def req(path, body):
    r = urllib.request.Request(Q + path, data=json.dumps(body).encode(),
                               headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=60) as f:
        return json.loads(f.read())


def main():
    pts, offset = [], None
    while len(pts) < 5000:
        body = {'limit': 500, 'with_payload': FIELDS, 'with_vector': False}
        if offset:
            body['offset'] = offset
        res = req('/collections/code_index/points/scroll', body)['result']
        pts.extend(res['points'])
        offset = res.get('next_page_offset')
        if not offset:
            break
    counts = {f: sum(1 for p in pts if (p.get('payload') or {}).get(f) not in (None, '')) for f in FIELDS}
    print(json.dumps({'sample': len(pts), 'coverage': counts}, indent=2))
    print('example', {k: str(v)[:40] for k, v in pts[0].get('payload', {}).items()})


if __name__ == '__main__':
    main()
