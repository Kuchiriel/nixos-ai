#!/usr/bin/env python3
"""alien-sampling v2 dinâmico — idea atoms com proveniência do RAG.

Substitui as 6 queries fixas por: seeds amplas -> atoms dinâmicos ->
pares por coerência -> proxy de disponibilidade -> hipóteses com gate.
"""
import argparse, itertools, json, re, time
from pathlib import Path

# Seeds dinamicos: temas NOVOS descobertos no RAG/papers (nao os 6 fixos
# que saturaram em 4 execucoes). Cada seed puxa trechos com proveniencia.
# (01/12) sementes NOVAS vindas do paper 2604.06169 (In-Place TTT) lido hoje —
# as 6 antigas saturaram em 8/8 hipoteses identicas por 2 rodadas seguidas.
NEW_SEEDS = ("in-place test-time training fast weights final projection MLP",
             "chunk-wise weight update inference next token prediction")
SEEDS = ("elastic latent recurrence loop index conditioning",
         "per-token halting KL convergence fixed point",
         "lossless speculative decoding draft verify",
         "byte EOT tokenizer data efficiency",
         "curated educational corpus filtering threshold",
         "residual normalization massive activations stages")
COLLS = ("code_index", "books", "jarvis_test_frontier_2026_11")
TECH = ("residual", "normalization", "attention", "mlp", "loop", "recurrent",
        "depth", "kv", "cache", "context", "compression", "entropy", "arithmetic",
        "quantization", "ternary", "tokenizer", "byte", "multimodal", "vision",
        "prelude", "coda", "scaling", "exponent", "harness", "memory", "latency",
        # (01/12) atomos do paper 2604.06169 (In-Place TTT) lido hoje — expande o
        # vocabulario para gerar pares NOVOS, nao so reordenar os antigos.
        "ttt", "fast", "projection", "chunk", "inference", "adapt", "finetune")

PHRASES = ("elastic latent recurrence", "per-token halting", "fixed point",
           "lossless speculative", "multi-token", "byte-level", "educational corpus",
           "residual normalization", "massive activations", "scaling exponent",
           "loop index", "KV cache", "in-place ttt", "fast weights",
           "final projection", "chunk-wise update")

def atoms(text):
    low = text.lower()
    out = [t for t in TECH if re.search(r"\b" + re.escape(t) + r"\w*", low)]
    out += [ph for ph in PHRASES if ph in low]
    return sorted(set(out))

def bootstrap():
    """Auto-conserto de invocacao (medido 28/11): o script quebrava com
    'No module named jarvis'/'requests' quando rodado com o python3 do sistema.
    Se o import ja funciona, segue; senao re-exec com o venv lab + PYTHONPATH
    do jarvis. Uma vez so (ALIEN_BOOTSTRAPPED evita loop)."""
    import os
    import sys
    if os.environ.get("ALIEN_BOOTSTRAPPED"):
        return
    try:
        import requests  # noqa: F401
        sys.path.insert(0, os.path.expanduser(
            "~/projects/nixos-ai/modules/ai/jarvis/src"))
        import jarvis.core.rag  # noqa: F401
        return
    except Exception:
        pass
    venv = os.path.expanduser("~/.venvs/lab/bin/python")
    src = os.path.expanduser("~/projects/nixos-ai/modules/ai/jarvis/src")
    # NixOS: realpath do python3 do sistema e do venv podem ser O MESMO binario
    # (medido 28/11) — nao comparar realpath; o venue cumpre o papel pelo
    # pyvenv.cfg do diretorio. A bandeira ALIEN_BOOTSTRAPPED evita o loop.
    if os.path.exists(venv):
        env = dict(os.environ, ALIEN_BOOTSTRAPPED="1")
        old = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = src + (":" + old if old else "")
        os.execve(venv, [venv] + sys.argv, env)

FAILED_FILES = [
    "/home/nixos/projects/ai-mesh/docs/alien-testados-nao-serviu.md",
    "/home/nixos/work/hybrid/alien-testados-nao-serviu.md",
    "/home/nixos/Books/papers/frontier-2026-11-27/alien-testados-nao-serviu.md",
]

# (03/12) os registros por frente vivem em alien-registros/*.md (loop-mini family,
# dory two-point, braco C, piso real, core). Antes NAO entravam no filtro: o
# sampler bloqueava 11 termos e ignorava 'molt-kv'/'ternario' documentados la.
FAILED_DIRS = [
    "/home/nixos/Books/papers/alien-registros",
]

def failed_filter():
    """Le o registro canônico de TESTADO-NAO-SERVIU e devolve (termos, motivos, fonte).

    03/12: passou a somar TODOS os arquivos de alien-registros/ (registro por
    frente) e a descartar cabecalho/boilerplate dos motivos — antes o filtro
    lia so 1 arquivo e devolvia 6 linhas que eram titulo/secao, nao motivo.
    """
    fps = [Path(x) for x in FAILED_FILES if Path(x).exists()]
    for d in FAILED_DIRS:
        dp = Path(d)
        if dp.is_dir():
            fps += sorted(dp.glob("alien-testados-*.md"))
    if not fps:
        return [], [], None
    txt = "\n".join(f.read_text(encoding="utf-8", errors="replace")
                     for f in fps).lower()
    termos = ["cma", "curriculum", "ngpt_only", "molt-kv", "flt", "tensorio", "ternario",
              "ttt", "two-point", "dory", "loop-mini", "floodgate", "tala", "wsd",
              "stateloop"]
    ativos = [t for t in termos if t in txt]
    ruido = ("nunca sugerir", "checar", "registro para o alien-sampling",
             "sugerir varia", "falsificado / nao serviu", "falsificado / não serviu",
             "## falsificado", "testado e nao serviu", "testado e não serviu")
    motivos = []
    for l in txt.splitlines():
        l = l.strip()
        if not l or l.startswith("#") or l.startswith("//"):
            continue
        if not ("falsificado" in l or "nao serviu" in l or "não serviu" in l
                or "invalido" in l or "inválido" in l):
            continue
        if any(l.startswith(r) or r in l[:40] for r in ruido):
            continue
        motivos.append(l[:110])
        if len(motivos) >= 8:
            break
    return ativos, motivos, str(fps[0]) + (" (+%d)" % (len(fps) - 1) if len(fps) > 1 else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--offset", type=int, default=0,
                    help="rota as sementes (novidade em rodadas repetidas)")
    ap.add_argument("--strategy", choices=("greedy", "random"), default="greedy",
                    help="greedy preserva o top-N por coerencia; random amostra pares com seed deterministica")
    ap.add_argument("--seed", type=int, default=42,
                    help="seed da amostragem quando --strategy random")
    ap.add_argument("--top-k", type=int, default=5,
                    help="docs por seed/colecao no RAG (3->5 mediu 32->50 assinaturas)")
    ap.add_argument("--triades", action="store_true",
                    help="inclui combinacoes de 3 evidencias (+12 assinaturas medidas)")
    a = ap.parse_args()
    bootstrap()
    from jarvis.core.rag import HybridSearch
    hs = HybridSearch()
    seeds_all = NEW_SEEDS + SEEDS
    off = a.offset % len(seeds_all)
    seed_list = seeds_all[off:] + seeds_all[:off]
    pool, seen = [], set()
    for seed in seed_list:
        for coll in COLLS:
            for h in hs.search(seed, top_k=a.top_k, collection=coll, use_rerank=False):
                if h.path in seen: continue
                seen.add(h.path)
                p = h.payload or {}
                txt = str(p.get("content", ""))[:1200]
                pool.append({"seed": seed, "collection": coll, "path": h.path,
                             "arxiv": p.get("arxiv_id"), "title": str(p.get("title") or "")[:120],
                             "atoms": atoms(txt + " " + str(p.get("title") or "")),
                             "snippet": txt[:200]})
    hist_path = Path("/home/nixos/work/hybrid/alien-ids-historico.json")
    historico = json.loads(hist_path.read_text()) if hist_path.exists() else []
    pairs, seen_ev = [], set()
    for x, y in itertools.combinations(pool, 2):
        shared = sorted(set(x["atoms"]) & set(y["atoms"]))
        if len(shared) < 2: continue
        evkey = (x["path"], y["path"])
        if evkey in seen_ev: continue
        seen_ev.add(evkey)
        sig = "|".join(shared)
        pairs.append({"shared": shared, "coherence": len(shared), "ev": [x, y],
                      "novel": sig not in historico})
    if a.triades:
        for x, y, z in itertools.combinations(pool, 3):
            shared = sorted(set(x["atoms"]) & set(y["atoms"]) & set(z["atoms"]))
            if len(shared) < 2: continue
            sig = "|".join(shared)
            pairs.append({"shared": shared, "coherence": len(shared), "ev": [x, y],
                          "third": z, "novel": sig not in historico})
    # v2: guloso por coerencia sobre lista ja dedupada -> top-8 todo no historico -> 0.
    # v3: novidade PRIMEIRO, depois coerencia; a dedup contra o historico continua
    # sendo feita na saida (abaixo), entao nada "ja testado" volta a entrar.
    pairs.sort(key=lambda z: (not z["novel"], -z["coherence"]))
    if a.strategy == "random":
        import random
        random.Random(a.seed).shuffle(pairs)
    out = []
    for c in pairs:
        if len(out) >= a.top: break
        aa = c["shared"][:2]
        # Proxy antigo usava len(top_k=3) por colecao e saturava em 9.
        # Agora: paths unicos + soma dos scores de rerank (BM25/RRF) em top_k=20.
        hits = []
        for coll in COLLS:
            for h in hs.search(f"{aa[0]} {aa[1]}", top_k=20, collection=coll,
                               use_rerank=False):
                hits.append((h.path, float(h.score)))
        avail_paths = len({path for path, _ in hits})
        avail_score = round(sum(sc for _, sc in hits), 3)
        score = round(c["coherence"] / max(1, avail_paths), 3)
        x, y = c["ev"]
        out.append({"id": f"dyn-{'_'.join(aa)}-{len(out)}-r{a.offset}",
                    "atoms_sig": "|".join(c["shared"]),
                    "atoms": c["shared"],
                    "coherence": c["coherence"], "availability_paths": avail_paths,
                    "availability_score_sum": avail_score,
                    "alien_score": score,
                    "hypothesis": f"Combinar '{aa[0]}' de {x['title'] or x['collection']} com '{aa[1]}' de {y['title'] or y['collection']} — ganho mensuravel com orçamento igual?",
                    "sources": [{"collection": z["collection"], "path": z["path"],
                                 "arxiv": z["arxiv"], "snippet": z["snippet"]}
                                for z in ([x, y] + ([c["third"]] if c.get("third") else []))],
                    "promotion_gate": "PRE-REGISTRAR metrica/baseline/limite/custo antes de promover; alien_score so ordena candidatos",
                    "status": "candidate"})
    # v3: sem a dedup PRE-selecao, uma assinatura pode aparecer 3x na saida.
    seen_sig, dedup = set(), []
    for h in out:
        if h["atoms_sig"] in seen_sig: continue
        seen_sig.add(h["atoms_sig"]); dedup.append(h)
    out = dedup
    failed, motivos, failed_src = failed_filter()
    # (01/12) dedup por PAR DE ATOMOS contra o historico (novidade REAL, nao so ID)
    hist_path = Path("/home/nixos/work/hybrid/alien-ids-historico.json")
    historico = json.loads(hist_path.read_text()) if hist_path.exists() else []
    antes = len(out)
    out = [h for h in out if h["atoms_sig"] not in historico]
    novidade = len(out)
    historico += [h["atoms_sig"] for h in out]
    hist_path.write_text(json.dumps(historico[-500:], ensure_ascii=False))
    # hipotese que repete termo/atom/paper FALSIFICADO sem reabertura motivada = PULAR
    def _hits_failed(h):
        blob = " ".join([
            h.get("hypothesis",""), " ".join(h.get("atoms",[])), h.get("atoms_sig",""),
            " ".join(str(s.get("arxiv","")) for s in h.get("sources",[])),
            " ".join(str(s.get("path","")) for s in h.get("sources",[])),
        ]).lower()
        return any(t in blob for t in failed)
    out2 = []
    for h in out:
        if _hits_failed(h) and "reabertura" not in h.get("hypothesis","" ).lower():
            continue
        out2.append(h)
    out = out2
    res = {"event": "alien_dynamic_v3", "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "seeds": seed_list, "offset": a.offset, "strategy": a.strategy,
           "random_seed": a.seed if a.strategy == "random" else None,
           "pool": len(pool), "hypotheses": out,
           "novidade": {"antes_dedup": antes, "novas_assinaturas": novidade,
                        "historico_total": len(historico)},
           "filtro_falhas": {"termos": failed, "motivos": motivos, "fonte": failed_src,
                             "hipoteses_antes": antes, "hipoteses_depois": len(out),
                             "puladas": antes - len(out)},
           "novos": [h["id"] for h in out if not h["id"].startswith(("kv_", "codigo_", "compressao_"))],
           "note": "idea atoms dinamicos com proveniencia; nao e' evidencia"}
    Path(a.out).write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"pool": len(pool), "hipoteses": len(out),
                      "novas": novidade, "out": a.out}))

if __name__ == "__main__":
    main()
