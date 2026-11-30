#!/usr/bin/env python3
"""video-discover — descobrir canais/videos uteis para as lacunas ativas.

Antes: fetch-video-transcript.py so aceitava um ID conhecido (sem busca).
Agora: yt-dlp flat search por tema, score por termos das lacunas, dedup
contra o que ja existe em ~/Books/videos e codacus-transcripts.
NAO baixa nada: só produz candidatos com reason para gate.
"""
import argparse, json, subprocess, time
from pathlib import Path

QUERIES = [
    "local LLM inference hardware efficient",
    "KV cache long context compression LLM",
    "LLM architecture elastic depth loop transformer",
    "lossless compression transformer language model",
    "multimodal local model vision hardware",
    "local AI agent harness browser control",
]
TERMS = ("local", "llm", "kv", "cache", "context", "compress", "quant",
         "loop", "depth", "attention", "transformer", "multimodal", "vision",
         "hardware", "inference", "agent", "harness", "browser", "vram", "memory")

def existing():
    ids = set()
    for root in (Path.home() / "Books/videos", Path.home() / "Books/codacus-transcripts"):
        if not root.is_dir(): continue
        for p in root.rglob("*"):
            if p.is_file(): ids.add(p.name.split(".")[0])
    return ids

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path.home() / "work/hybrid/video-discovery.json"))
    ap.add_argument("--per-query", type=int, default=5)
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    have = existing()
    found, seen = [], set()
    for q in QUERIES:
        cmd = ["yt-dlp", "--flat-playlist", "--dump-single-json", "--no-warnings",
               "--socket-timeout", "15", f"ytsearch{a.per_query}:{q}"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            data = json.loads(r.stdout or "{}")
        except Exception as e:
            print(f"busca falhou ({q[:30]}): {type(e).__name__}", flush=True)
            continue
        for rank, e in enumerate(data.get("entries", [])):
            vid = str(e.get("id") or "")
            if not vid or vid in seen or vid in have:
                continue
            seen.add(vid)
            title = str(e.get("title") or "")
            low = (title + " " + str(e.get("description") or "")).lower()
            hits = sorted(t for t in TERMS if t in low)
            dur = e.get("duration") or 0
            score = len(hits) * 2 + (1 if 600 <= dur <= 3600 else 0) + max(0, 5 - rank)
            found.append({"id": vid, "title": title[:140],
                          "channel": e.get("channel"), "duration_s": dur,
                          "query": q, "terms": hits, "score": score,
                          "url": f"https://youtu.be/{vid}",
                          "status": "candidate"})
    found.sort(key=lambda x: -x["score"])
    out = {"event": "video_discovery", "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "queries": QUERIES, "ja_no_acervo": len(have),
           "candidatos": found[:a.top],
           "note": "candidatos, nao baixados; gate: relevancia + custo de transcricao antes de buscar"}
    Path(a.out).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"candidatos": len(out["candidatos"]), "out": a.out}))

if __name__ == "__main__":
    main()
