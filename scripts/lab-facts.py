#!/usr/bin/env python3
"""lab-facts — gerador IDEMPOTENTE e NAO DESTRUTIVO do JSON unico de gates.

Historico: a versao antiga (27/11) reconstruia o arquivo do zero com apenas
8 gates e 3 campos, apagando 24 gates medidos e 5 campos consolidados em
28/11 (medido: /tmp/lab-facts-oldgen.json). Esta versao:

  * PRESERVA todos os gates/campos existentes (nunca remove);
  * so preenche `value` de gates antigos quando o JSON medido correspondente
    tem numero e o valor atual e' nulo — veredito/status nunca e' reescrito;
  * e' IDEMPOTENTE: se o conteudo (exceto `ts`) nao muda, NAO grava (mtime
    intacto) e imprime `no_change`;
  * `--check` mostra o diff potencial e falha (rc=2) se qualquer gate/campo
    seria removido.

Uso: python3 scripts/lab-facts.py [--check]
"""
import argparse
import copy
import json
import time
from pathlib import Path

H = Path("/home/nixos")
B = H / "work/hybrid"
OUT = H / "projects/ai-mesh/docs/lab-facts.json"
# Piso medido em 28/11 (32 gates consolidados). Nao e' teto: novos gates podem
# aumentar. Reduzir exige decicao explicita + doc + commit — nunca silencioso.
MIN_GATES = 32


def load(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def fingerprint(obj):
    c = copy.deepcopy(obj)
    c.pop("ts", None)
    return json.dumps(c, sort_keys=True, ensure_ascii=False)


def build(prev):
    arch = load(B / "arch-facts.json", {}).get("models", [])
    f52 = load(B / "f52-150m-68k-s42.json", {})
    f79 = load(B / "f79-20k-s42.json", {})

    # modelos: preserva os medidos e so acrescenta/atualiza o que veio do arch-facts
    models = list(prev.get("models") or [])
    index = {str(m.get("label")): m for m in models}
    for raw in arch:
        item = {k: raw.get(k) for k in ("label", "d", "params", "val", "acc", "steps", "corpus")}
        label = str(item.get("label"))
        if label in index:
            for k, v in item.items():
                if v is not None and index[label].get(k) is None:
                    index[label][k] = v
        else:
            models.append(item)
            index[label] = item
    if f79 and not any("F79" in str(m.get("label", "")) for m in models):
        models.append({"label": "F79 · 20k curado", "d": f79.get("d"),
                       "val": f79.get("val_loss"), "acc": f79.get("acc"),
                       "steps": f79.get("steps"), "corpus": "SimpleStories 210M"})

    # gates: a lista antiga e' apenas base; os gates consolidados sao PRESERVADOS
    gates = {}
    for g in prev.get("gates") or []:
        gates[str(g.get("id"))] = copy.deepcopy(g)
    base = [
        ("F52-gate-1.5", f52.get("val_loss"), "<=1.5", "f52-150m-68k-s42.json"),
        ("F76-curadoria-vs-volume", None, "F53 1.7334 vs F43 1.9762", "f53/f43 json"),
        ("F86-H3-20k", f79.get("val_loss"), "<=1.5999", "f79-watch-result.json"),
        ("F69-compressao-dedup8", 2.7304, "<1.95", "f72-gate-dedup8 doc"),
        ("F96-KV-nao-binding", 4.95, ">=25% da VRAM", "f96-kv-baseline-2026-11-27.md"),
        ("F91-ablacao-beta", None, "3/3 tamanhos, Delta>=0.01 nat", "f91 doc"),
        ("F102-byte-EOT", None,
         "val<=2.05 em 19.660.800 tokens vistos E custo de logits<=1/5 do baseline",
         "idle-wait-work-byte-eot-2026-11-27.md"),
        ("F106-weight-entropy", 21.9839,
         "<=24 bits/peso e 2/3 grupos + decode<=10% do tempo/token",
         "f107-ans-decode-cost-resultado-2026-11-27.md"),
    ]
    for gid, value, threshold, source in base:
        if gid in gates:
            cur = gates[gid]
            # NUNCA muda status/veredito; so completa value vazio com numero medido
            if cur.get("value") is None and value is not None:
                cur["value"] = value
                cur["source"] = source
        else:
            gates[gid] = {"id": gid, "status": "pendente" if value is None else "medido",
                          "value": value, "threshold": threshold, "source": source}

    out = dict(prev)  # preserva baselines, note, execution_priority, candidates,
                      # freeze_new_prep, protocol_corrections, pendencias, ...
    out.update({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": str(prev.get("source") or "lab-facts.py (arch-facts + JSONs das frentes)"),
        "models": models,
        "gates": list(gates.values()),
        "generator": {
            "version": 2,
            "policy": "idempotente; preserva gates/campos existentes; nunca remove",
            "evidence": "ai-mesh:docs/lab-facts-gerador-idempotente-2026-11-28.md",
        },
    })
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="mostra diff potencial sem gravar; rc=2 se removeria gates/campos")
    a = ap.parse_args()

    prev = load(OUT, {}) or {}
    nxt = build(prev)
    before_ids = {str(g.get("id")) for g in prev.get("gates") or []}
    after_ids = {str(g.get("id")) for g in nxt.get("gates") or []}
    removed_gates = sorted(before_ids - after_ids)
    removed_fields = sorted(set(prev) - set(nxt))
    below_floor = max(0, MIN_GATES - len(after_ids))
    changed = fingerprint(prev) != fingerprint(nxt)

    if removed_gates or removed_fields or below_floor:
        print(json.dumps({"status": "GUARD", "removed_gates": removed_gates,
                          "removed_fields": removed_fields,
                          "below_floor": below_floor, "min_gates": MIN_GATES,
                          "gates_after": len(after_ids)}, ensure_ascii=False))
        return 2
    if a.check:
        print(json.dumps({"status": "would_change" if changed else "no_change",
                          "gates_before": len(before_ids), "gates_after": len(after_ids),
                          "added_gates": sorted(after_ids - before_ids),
                          "changed": changed}, ensure_ascii=False))
        return 0
    if not changed:
        print(json.dumps({"status": "no_change", "gates": len(after_ids),
                          "written": False}, ensure_ascii=False))
        return 0
    OUT.write_text(json.dumps(nxt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": "written", "gates": len(after_ids),
                      "written": True, "ts": nxt["ts"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
