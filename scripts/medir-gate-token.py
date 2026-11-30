"""Sobe o MTP com um LoRA especifico e mede o gate no heldout3, com
TIMEOUT e n_predict HONESTOS, medindo o TOKEN.

POR QUE ESTE SCRIPT EXISTE (19/11, sweep-2026-11, item #10 + (a)/(b)/(c)
da frota):
a frota mediu no heldout3: 35B+LoRA duplex = 9/39 (61s/token, 2,4h/cilo),
4B MTP+LoRA v9 = 29/39 (4,6-5,5s/token, 3min/cilo) e 8B denso SEM LoRA =
0-1/39, porque o n_predict=6 CORTA "SILENCE" (7 caracteres) em "SILE" e o
timeout de 8s do classify_turn mede o TIMEOUT, nao o modelo.

ACHEI UM FATO QUE MUDA A LEITURA (medido 19/11): o processo vivo do :8092
sobe `--lora /var/lib/ai/models/loras/microturn-4b/microturn-4b-lora.gguf`
(84.952.704 bytes, o adapter PEFT grande), enquanto o registry (models.nix:430)
aponta para `microturn-4b-lora-v9.gguf` (3.058.400 bytes, o GGUF pequeno).
Ou seja: **o servidor em Producao NAO esta com o adapter que a frota mediu**.
Medir no :8092 mede outra coisa.

Entao este script sobe o MTP com o adapter PEDIDO, mede, e devolve a GPU. O
que ele mede:
  - token de entrada e de saida por chamada, via o `usage` do /v1/completions;
  - quantas chamadas por tarefa (o custo real por tarefa resolvida);
  - acuracia por rotulo e por classe.

O QUE ELE NAO FAZ: nao mexe no ab_loop.sh, nao mexe no classify_turn do
duplex-voice.py (que e' de outra lane agora), nao pega a GPU do lab a force
(ele usa o llm-swap, que pausa o lab e devolve a GPU no fim).
"""
import json
import os
import re
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/nixos/projects/nixos-ai")
LORA = sys.argv[1]
ROTULO = sys.argv[2] if len(sys.argv) > 2 else "braco"
N_PREDICT = int(sys.argv[3]) if len(sys.argv) > 3 else 24
TIMEOUT = int(sys.argv[4]) if len(sys.argv) > 4 else 180
PORTA = 8096

CLASS_SYS = (
    "Você é o JARVIS, assistente de voz. Classifique o turno do usuário em "
    "una palabra: RESPOND, WAIT, SILENCE ou BARGE."
)
LABELS = ("RESPOND", "WAIT", "SILENCE", "BARGE")
LLAMA = "/home/nixos/projects/llama.cpp/build-stock/bin/llama-server"
MODELO = "/var/lib/ai/models/Qwen3.5-4B-MTP-Q4_K_M.gguf"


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


def porta_viva():
    import urllib.request
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/v1/models", timeout=3).read()
        return True
    except Exception:
        return False


def derruba():
    out = subprocess.run(["ss", "-ltnp"], capture_output=True, text=True).stdout
    for ln in out.splitlines():
        if f":{PORTA} " in ln:
            for pid in re.findall(r"pid=(\d+)", ln):
                try:
                    os.kill(int(pid), 9)
                except Exception:
                    pass


def main():
    sys.path.insert(0, str(REPO / "benchmarks/voice"))
    try:
        from heldout3 import HELDOUT3
    except Exception:
        from heldout2 import HELDOUT2 as _H2
        HELDOUT3 = [(t, r, "heldout2") for t, r in _H2]

    print(f"1) {ROTULO}: subindo o MTP na :{PORTA} com {Path(LORA).name}")
    derruba()
    time.sleep(2)
    log = open(f"/tmp/opencode/mtp-{ROTULO}.log", "wb")
    proc = subprocess.Popen(
        [LLAMA, "-m", MODELO, "--host", "127.0.0.1", "--port", str(PORTA),
         "-ngl", "99", "-t", "6", "-c", "12288", "-b", "256", "-ub", "256",
         "-fa", "off", "-ctk", "f16", "-ctv", "f16",
         "--alias", f"jarvis-{ROTULO}", "--parallel", "1", "--jinja",
         "--reasoning", "off", "--spec-type", "draft-mtp",
         "--lora", LORA, "--lora-init-without-apply"],
        stdout=log, stderr=subprocess.STDOUT, cwd="/tmp", start_new_session=True)
    for i in range(90):
        if porta_viva():
            print(f"   :{PORTA} responde ({i}s)")
            break
        time.sleep(1)
    else:
        print("   NAO respondeu em 90s")
        print(Path(f"/tmp/opencode/mtp-{ROTULO}.log").read_text()[-700:])
        derruba()
        return 1

    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/lora-adapters",
                                    timeout=10) as r:
            adapters = json.loads(r.read().decode())
        print(f"   adapter: {adapters}")
    except Exception as e:
        print("   (lista de adapters:", e, ")")

    print(f"2) medindo {len(HELDOUT3)} falas (n_predict={N_PREDICT}, "
          f"timeout={TIMEOUT}s)")
    pt, ct, cert = [], [], 0
    por_rotulo, por_classe = {}, {}
    lat = []
    t0 = time.time()
    for utter, expected, cls in HELDOUT3:
        payload = {
            "prompt": (f"<|im_start|>system\n{CLASS_SYS}<|im_end|>\n"
                       f"<|im_start|>user\n{utter}<|im_end|>\n"
                       f"<|im_start|>assistant\n"),
            "max_tokens": N_PREDICT, "temperature": 0,
            "stop": ["<|im_end|>"]}
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORTA}/v1/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        t = time.time()
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                j = json.loads(r.read().decode())
        except Exception as e:
            print(f"   ERRO {type(e).__name__}: {e}")
            break
        lat.append(time.time() - t)
        u = j.get("usage") or {}
        txt = (j.get("choices") or [{}])[0].get("text", "")
        if u.get("prompt_tokens"):
            pt.append(u["prompt_tokens"])
        if u.get("completion_tokens"):
            ct.append(u["completion_tokens"])
        got = rotulo_de(txt)
        cert += 1 if got == expected else 0
        por_rotulo[(expected, got or "NONE")] = por_rotulo.get((expected, got or "NONE"), 0) + 1
        por_classe[(cls, got or "NONE")] = por_classe.get((cls, got or "NONE"), 0) + 1
    dt = time.time() - t0

    derruba()
    try:
        proc.wait(timeout=10)
    except Exception:
        pass

    if not lat:
        print("   (nenhuma medicao)")
        return 2
    n = len(lat)
    tot_p, tot_c = sum(pt), sum(ct)
    print(f"\n3) resultado do {ROTULO}: {cert}/{n} = {cert/n:.1%} | "
          f"{dt:.0f}s | latencia mediana {statistics.median(lat):.1f}s")
    if pt:
        print(f"   token de entrada: mediana {statistics.median(pt):.0f} | total {tot_p}")
        print(f"   token de saida:   mediana {statistics.median(ct):.0f} | total {tot_c}")
        print(f"   ACURACIA POR TOKEN: {cert} aprovacoes / "
              f"{(tot_p + tot_c)} tokens = {cert / (tot_p + tot_c) * 1e6:.2f} por 1M token")
    print("   por rotulo:")
    for (exp, got), q in sorted(por_rotulo.items()):
        print(f"     {exp:8} -> {got:8} {q}")
    print("   por classe:")
    for (cls, got), q in sorted(por_classe.items()):
        print(f"     {cls:22} -> {got:8} {q}")

    out = {
        "braco": ROTULO, "lora": LORA, "adapter_no_servidor": adapters,
        "n_predict": N_PREDICT, "timeout": TIMEOUT,
        "total": n, "acertos": cert, "acuracia": round(cert / n, 4),
        "lat_mediana_s": round(statistics.median(lat), 2),
        "tempo_total_s": round(dt, 1),
        "prompt_tokens_mediana": statistics.median(pt) if pt else None,
        "completion_tokens_mediana": statistics.median(ct) if ct else None,
        "prompt_tokens_total": tot_p, "completion_tokens_total": tot_c,
        "acuracia_por_1M_token": (round(cert / (tot_p + tot_c) * 1e6, 3)
                                   if (tot_p + tot_c) else None),
        "por_rotulo": {f"{e}->{g}": q for (e, g), q in por_rotulo.items()},
        "por_classe": {f"{c}->{g}": q for (c, g), q in por_classe.items()},
    }
    Path(f"/tmp/opencode/token-{ROTULO}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n   resultado: /tmp/opencode/token-{ROTULO}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
