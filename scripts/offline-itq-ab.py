#!/usr/bin/env python3
"""A/B: FTS5/BM25 vs ITQ binary codes on the offline blackout corpus."""
import hashlib, json, math, re, sqlite3, sys
import numpy as np

DB = '/home/nixos/projects/nixos-ai/data/offline/corpus.db'
DB2 = '/home/nixos/projects/termux-assistant/offline-corpus/corpus.db'
DIM = 256
TOKEN = re.compile(r'[a-z0-9]+')
STOP = set('a an the and or of to in for on with at by from is are was were be been being this that these those it its as if then than so not no nor but do does did have has had can could should would may might must will shall de da do das dos e ou o a os as um uma para por com sem em no na aos que se como onde quando porque qual quais seu sua'.split())

def db_path():
    for p in (DB, DB2, '/data/data/com.termux/files/home/offline-corpus/corpus.db'):
        try:
            c = sqlite3.connect('file:' + p + '?mode=ro', uri=True, timeout=10)
            n = c.execute('select count(*) from docs').fetchone()[0]
            c.close()
            if n:
                return p, n
        except Exception:
            pass
    raise RuntimeError('corpus.db nao encontrado')

def toks(s):
    return [w for w in TOKEN.findall(s.lower()) if len(w) > 2 and w not in STOP]

def hashed(text):
    v = np.zeros(DIM, dtype=np.float32)
    ts = toks(text)
    for w in ts:
        h = hashlib.blake2b(w.encode(), digest_size=8).digest()
        i = int.from_bytes(h[:4], 'big') % DIM
        sgn = 1.0 if h[4] & 1 else -1.0
        v[i] += sgn
    if v.any():
        v /= np.linalg.norm(v)
    return v

def itq(z, iters=50, seed=0):
    rng = np.random.default_rng(seed)
    q, _ = np.linalg.qr(rng.normal(size=(DIM, DIM)))
    r = q
    for _ in range(iters):
        b = np.sign(z @ r)
        u, _, vt = np.linalg.svd(b.T @ z, full_matrices=False)
        r = u @ vt
    return z @ r, r

def fts(c, q, k=8):
    words = toks(q)
    if not words:
        return []
    expr = ' OR '.join(words[:8])
    try:
        rows = c.execute('select source from docs where docs match ? order by rank limit ?',
                         (expr, k)).fetchall()
        return [r[0] for r in rows]
    except Exception:
        return []

def main():
    path, n = db_path()
    c = sqlite3.connect('file:' + path + '?mode=ro', uri=True, timeout=30)
    rows = c.execute('select title,body,source from docs').fetchall()
    queries = []
    for title, body, source in rows:
        m = re.search(r'Pergunta do dono:\s*"([^"]{12,180})"', body or '')
        if m:
            queries.append((m.group(1), source))
        if len(queries) >= 40:
            break
    if not queries:
        queries = [(r[0], r[2]) for r in rows[:40]]
    idx = {r[2]: i for i, r in enumerate(rows)}
    Z = np.asarray([hashed(r[0] + ' ' + (r[1] or '')[:4000]) for r in rows], dtype=np.float32)
    aligned, R = itq(Z[:min(4000, len(Z))])
    codes = (Z @ R > 0).astype(np.int8)
    hit_fts = hit_bin = hit_union = hit_rrf = 0
    ranks = []
    for q, want in queries:
        f = fts(c, q)
        hit_fts += want in f
        qv = hashed(q)
        code = (qv @ R > 0).astype(np.int8)
        dist = np.count_nonzero(codes != code, axis=1)
        top = np.argsort(dist)[:8]
        b = [rows[i][2] for i in top]
        hit_bin += want in b
        hit_union += want in f or want in b
        fused = {}
        for lst in (f, b):
            for i, src in enumerate(lst):
                fused[src] = fused.get(src, 0.0) + 1.0 / (60 + i + 1)
        rr = [x for x, _ in sorted(fused.items(), key=lambda kv: -kv[1])[:8]]
        hit_rrf += want in rr
        ranks.append((q[:60], want.split('/')[-1], want in f, want in b, want in rr))
    print(json.dumps({'db': path, 'docs': n, 'queries': len(queries),
                      'recall@8': {'fts5_bm25': round(hit_fts/len(queries),3),
                                   'itq_binary': round(hit_bin/len(queries),3),
                                   'union': round(hit_union/len(queries),3),
                                   'rrf': round(hit_rrf/len(queries),3)},
                      'samples': ranks[:12]}, indent=2, ensure_ascii=False))

if __name__ == '__main__':
    main()
