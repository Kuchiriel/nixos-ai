"""Mede o TOKEN REAL por braco, com o servidor do proprio braco no ar, e
cruza com a qualidade que o lab ja mediu no MESMO conjunto.

POR QUE (19/11, sweep-2026-11, item #10): a metrica do video do VIDEU e'
"price per solved job" — recurso por tarefa resolvida. Na casa (preco zero)
isso vira ACURACIA POR TOKEN. O laboratorio NAO grava token na linha ck=v3
(medido: nenhum campo de token nas 465 linhas v3), e o harness tem o numero
mas o perde: o `chat()` devolve so a string, e o `usage.prompt_tokens` fica
no `_last_usage` do LLMClient.

Entao este script mede o token pelo caminho que existe: o proprio servidor
devolve o `usage` no /v1/completions (formato OpenAI), que e' o mesmo
caminho que o LLMClient usa. Uma chamada por fala do conjunto, com o prompt
EXATO do classificador do lab.

O QUE ELE MEDE (por braco):
  - token de entrada e de saida por chamada (mediana e total);
  - quantas chamadas o classificador precisou (o que mede o CUSTO por tarefa);
  - a acuracia do classificador nesse braco, para cruzar com a qualidade que
    o lab ja mediu no MESMO conjunto (heldout3, sem vazamento).

O QUE ELE NAO FAZ: nao mexe no ab_loop.sh, nao mexe no harness, nao pega a
GPU do lab. O servidor do braco e' levantado pelo llm-swap (que devolve a
GPU) e derrubado no fim.
"""
import json
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/nixos/projects/nixos-ai")
sys.path.insert(0, str(REPO / "modules/ai/jarvis/src"))
sys.path.insert(0, str(REPO / "benchmarks/voice"))

CLASS_SYS = (
    "Você é o JARVIS, assistente de voz. Classifique o turno do usuário em "
    "uma palavra: RESPOND, WAIT, SILENCE ou BARGE."
)
LABELS = ("RESPOND", "WAIT", "SILENCE", "BARGE")


def prompt_de(utter):
    return (f"<|im_start|>system\n{CLASS_SYS}<|im_end|>\n"
            f"<|im_start|>user\n{utter}<|im_end|>\n"
            f"<|im_start|>assistant\n")


def mede(base, utter, n_predict=64, timeout=40):
    import urllib.request
    payload = {"prompt": prompt_de(utter), "max_tokens": n_predict,
               "temperature": 0, "stop": ["<|im_end|>"]}
    req = urllib.request.Request(
        base + "/v1/completions", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode())
    u = j.get("usage") or {}
    txt = (j.get("choices") or [{}])[0].get("text", "")
    return txt, u.get("prompt_tokens"), u.get("completion_tokens"), \
        j.get("tokens_predicted")


def rotulo_de(txt):
    limpo = re.sub(r"<think>.*?</think>", " ", txt or "", flags=re.DOTALL)
    limpo = limpo.strip().upper()
    for lab in LABELS:
        if limpo.startswith(lab):
            return lab
    for lab in LABELS:
        if re.search(r"\b" + lab + r"\b", limpo):
            return lab
    return None


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8096"
    try:
        from heldout3 import HELDOUT3
    except Exception:
        from heldout2 import HELDOUT2 as _H2
        HELDOUT3 = [(t, r, "heldout2") for t, r in _H2]

    print(f"1) medindo o token no servidor {base} ({len(HELDOUT3)} falas):")
    pt, ct, cert, lab = [], [], 0, {}
    t0 = time.time()
    for utter, expected, cls in HELDOUT3:
        try:
            txt, p, c, pred = mede(base, utter)
        except Exception as e:
            print(f"   erro: {type(e).__name__}: {e}")
            break
        if p is None:
            print(f"   a resposta nao trouxe usage (tokens_predicted={pred})")
            break
        pt.append(p)
        ct.append(c if c is not None else (pred or 0))
        got = rotulo_de(txt)
        cert += 1 if got == expected else 0
        lab[(expected, got or "NONE")] = lab.get((expected, got or "NONE"), 0) + 1
    dt = time.time() - t0

    if not pt:
        print("   (nenhuma medicao)")
        return 2

    tot_p, tot_c = sum(pt), sum(ct)
    print(f"   chamadas: {len(pt)} | tempo: {dt:.0f}s")
    print(f"   token de entrada: mediana {statistics.median(pt):.0f} | total {tot_p}")
    print(f"   token de saida:   mediana {statistics.median(ct):.0f} | total {tot_c}")
    print(f"   token por chamada (entrada+saida, mediana): "
          f"{statistics.median(pt) + statistics.median(ct):.0f}")
    print(f"   acuracia do classificador neste braco: {cert}/{len(pt)} "
          f"= {cert / len(pt):.0%}")
    print("   por rotulo:")
    for (exp, got), n in sorted(lab.items()):
        print(f"     {exp:8} -> {got:8} {n}")

    out = {
        "base": base, "chamadas": len(pt),
        "prompt_tokens_mediana": statistics.median(pt),
        "completion_tokens_mediana": statistics.median(ct),
        "prompt_tokens_total": tot_p, "completion_tokens_total": tot_c,
        "token_por_chamada": statistics.median(pt) + statistics.median(ct),
        "acertos": cert, "acuracia": round(cert / len(pt), 4),
        "por_rotulo": {f"{e}->{g}": n for (e, g), n in lab.items()},
    }
    Path("/tmp/opencode/token-por-braco.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n   resultado: /tmp/opencode/token-por-braco.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
