#!/usr/bin/env python3
"""lab-votos-parse — converte o markdown exportado pelo /lab em JSON validado.

Fonte: botao "exportar votos (markdown)" da UI A/B (localStorage
'lab-ab-votes-v1') em tools/lab-timeline/index.html. Formato lido:

    ### Votação A/B do dono (ISO-8601)

    **real-0** · prompt: Once upon a time
    - voto: **A melhor**

    Resumo: n/15 votados

Regras duras: NUNCA inventa voto. Par sem voto vai para `sem_voto` com valor
null. Duplicata, voto fora de {A,B,empate} ou resumo inconsistente = erro (rc=2).
Uso: python3 scripts/lab-votos-parse.py <entrada.md> --out <saida.json>
     python3 scripts/lab-votos-parse.py --self-test   (fixtures sinteticas, /tmp)
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PAIR_RE = re.compile(r"^\*\*([A-Za-z0-9_.-]+)\*\*\s*·\s*prompt:\s*(.*)$")
VOTE_RE = re.compile(r"^- voto:\s*\*\*(.+?)\*\*\s*$")
NOVOTE_RE = re.compile(r"^- voto:\s*\(sem voto\)\s*$")
HEAD_RE = re.compile(r"^### Votação A/B do dono \((.+?)\)\s*$")
SUM_RE = re.compile(r"^Resumo:\s*(\d+)/(\d+)\s*votados\s*$")
VALID = {"A melhor": "A", "B melhor": "B", "empate": "empate"}


def parse(text, source):
    pairs, order, errors = {}, [], []
    head, summary = None, None
    current = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        m = HEAD_RE.match(line)
        if m:
            if head is not None:
                errors.append("linha %d: segundo cabecalho" % n)
            head = m.group(1)
            continue
        m = PAIR_RE.match(line)
        if m:
            pair = m.group(1)
            if pair in pairs:
                errors.append("linha %d: par duplicado %s" % (n, pair))
            current = pair
            pairs[pair] = {"voto": None, "prompt": m.group(2), "linha": n}
            order.append(pair)
            continue
        m = VOTE_RE.match(line)
        if m:
            if current is None:
                errors.append("linha %d: voto sem par" % n)
                continue
            val = VALID.get(m.group(1))
            if val is None:
                errors.append("linha %d: voto invalido %r" % (n, m.group(1)))
            elif pairs[current]["voto"] is not None:
                errors.append("linha %d: segundo voto para %s" % (n, current))
            else:
                pairs[current]["voto"] = val
                pairs[current]["voto_linha"] = n
            continue
        if NOVOTE_RE.match(line):
            if current is None:
                errors.append("linha %d: sem-voto sem par" % n)
            elif pairs[current]["voto"] is not None:
                errors.append("linha %d: segundo voto para %s" % (n, current))
            continue
        m = SUM_RE.match(line)
        if m:
            summary = (int(m.group(1)), int(m.group(2)))
        current = None if not line else current
    if not pairs:
        errors.append("nenhum par encontrado")
    if head is None:
        errors.append("cabecalho ausente")
    else:
        try:
            datetime.fromisoformat(head.replace("Z", "+00:00"))
        except ValueError:
            errors.append("timestamp do cabecalho invalido: %r" % head)
    n_voted = sum(1 for p in pairs.values() if p["voto"] is not None)
    if summary:
        if summary[1] != len(pairs):
            errors.append("resumo total %d != pares %d" % (summary[1], len(pairs)))
        if summary[0] != n_voted:
            errors.append("resumo votados %d != lidos %d" % (summary[0], n_voted))
    out = {
        "event": "lab-ab-votos",
        "source": source,
        "export_ts": head,
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "parsed_ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_pares": len(pairs),
        "votados": n_voted,
        "sem_voto": [p for p in order if pairs[p]["voto"] is None],
        "votos": {p: pairs[p]["voto"] for p in order},
        "prompts": {p: pairs[p]["prompt"] for p in order},
        "resumo_declarado": {"votados": summary[0], "total": summary[1]} if summary else None,
        "validacao": {"ok": not errors, "erros": errors},
    }
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("entrada", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.entrada or not a.out:
        ap.error("entrada e --out sao obrigatorios (ou --self-test)")
    src = Path(a.entrada)
    out = Path(a.out)
    text = src.read_text(encoding="utf-8")
    doc = parse(text, str(src))
    print(json.dumps({"parsed": doc["total_pares"], "votados": doc["votados"],
                      "sem_voto": len(doc["sem_voto"]),
                      "erros": doc["validacao"]["erros"], "out": str(out)}, ensure_ascii=False))
    if not doc["validacao"]["ok"]:
        return 2
    if out.exists():
        print("recusa sobrescrever arquivo existente: %s" % out, file=sys.stderr)
        return 3
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def self_test():
    tmp = Path("/tmp")
    base = "### Votação A/B do dono (2026-11-28T23:00:00.000Z)\n\n"
    good = base + "**real-0** · prompt: Once upon a time\n- voto: **A melhor**\n\n" \
                  "**real-1** · prompt: The little girl\n- voto: (sem voto)\n\n" \
                  "Resumo: 1/2 votados\n"
    d = parse(good, "fixture-sintetica-nao-e-voto-real")
    assert d["validacao"]["ok"], d["validacao"]["erros"]
    assert d["votos"] == {"real-0": "A", "real-1": None}
    assert d["sem_voto"] == ["real-1"]
    dup = good + "**real-0** · prompt: rep\n- voto: **B melhor**\n\n"
    assert parse(dup, "fixture-duplicata")["validacao"]["erros"]
    bad = base + "**real-0** · prompt: x\n- voto: **C melhor**\n\nResumo: 1/1 votados\n"
    assert parse(bad, "fixture-invalida")["validacao"]["erros"]
    print(json.dumps({"self_test": "PASS", "casos": 3,
                      "fixtures": "sinteticas em /tmp — NAO sao votos reais"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
