#!/usr/bin/env python3
"""Map code_index payload paths to the git commit that last touched each file."""
import collections, json, subprocess, urllib.request

Q = 'http://127.0.0.1:6333'
REPO = '/home/nixos/projects/nixos-ai'


def req(method, path, body=None, timeout=180):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(Q + path, data=data, method=method,
                               headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return json.loads(f.read())


def paths():
    out, offset = [], None
    while True:
        body = {'limit': 1000, 'with_payload': ['path'], 'with_vector': False}
        if offset:
            body['offset'] = offset
        res = req('POST', '/collections/code_index/points/scroll', body)['result']
        out.extend(str((p.get('payload') or {}).get('path', '')) for p in res['points'])
        offset = res.get('next_page_offset')
        if not offset:
            break
    return out


def main():
    ps = paths()
    c = collections.Counter(ps)
    git_paths = [p for p in c if p.startswith(REPO + '/')]
    rels = [p[len(REPO) + 1:] for p in git_paths]
    # mapa arquivo -> ultimo commit via git log --name-only (uma passagem)
    log = subprocess.run(['git', '-C', REPO, 'log', '--format=COMMIT %H',
                          '--name-only', '--no-renames'],
                         capture_output=True, text=True, timeout=180).stdout.splitlines()
    last, commit = {}, None
    for line in log:
        if line.startswith('COMMIT '):
            commit = line[7:]
        elif line.strip() and line not in last:
            last[line.strip()] = commit
    mapped = {p: last.get(r) for p, r in zip(git_paths, rels)}
    found = sum(1 for v in mapped.values() if v)
    others = [p for p in c if p and not p.startswith(REPO + '/')]
    print(json.dumps({
        'points': sum(c.values()), 'unique_paths': len(c),
        'repo_paths': len(git_paths), 'repo_points': sum(c[p] for p in git_paths),
        'repo_paths_with_commit': found,
        'repo_points_with_commit': sum(c[p] for p in git_paths if mapped.get(p)),
        'other_paths': len(others), 'other_points': sum(c[p] for p in others),
        'other_samples': others[:8],
        'no_commit_samples': [p for p in git_paths if not mapped.get(p)][:8],
    }, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
