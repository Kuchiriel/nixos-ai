#!/usr/bin/env bash
# lab-arch-check — fumaça do painel mach-arch no /lab (aditivo, só lê + roda o
# sync nos arquivos próprios). rc 0 = tudo ok; rc 1 = houve falha (diagnóstico
# abaixo). Uso: bash ~/projects/nixos-ai/scripts/lab-arch-check.sh
set -uo pipefail
T="$HOME/projects/nixos-ai/tools/lab-timeline"
IDX="$T/index.html"
URL="http://127.0.0.1:8091/lab"
TMP="$(mktemp /tmp/mach-arch-check.XXXXXX)"
falhas=0
ok() { echo "OK    $1"; }
bad() { echo "FALHA $1"; falhas=$((falhas + 1)); }

# (1) /lab servindo 200
code="$(curl -s -o /dev/null -w '%{http_code}' "$URL")"
[ "$code" = "200" ] && ok "/lab responde 200" || bad "/lab responde $code (esperado 200)"

# (2) marcadores próprios, exatamente 1x cada
b=$(grep -c "LAB_ARCH_BEGIN" "$IDX"); e=$(grep -c "LAB_ARCH_END" "$IDX")
{ [ "$b" = "1" ] && [ "$e" = "1" ]; } && ok "marcadores únicos (BEGIN=1, END=1)" \
  || bad "marcadores duplicados/ausentes (BEGIN=$b, END=$e)"

# (3) window.MACH_ARCH do servido parseia via node
curl -s "$URL" | grep -o 'window.MACH_ARCH=.*' | head -1 | sed 's/;$//' > "$TMP"
if [ -s "$TMP" ]; then
  node -e '
    const fs = require("fs");
    const raw = fs.readFileSync(process.argv[1], "utf8");
    const i = raw.indexOf("window.MACH_ARCH=");
    if (i < 0) { console.error("marcador window.MACH_ARCH nao encontrado"); process.exit(1); }
    let s = raw.slice(i + "window.MACH_ARCH=".length).trim();
    if (s.endsWith(";")) s = s.slice(0, -1);
    const d = JSON.parse(s);
    const erros = [];
    if (!d.titulo || !/baseline/.test(d.titulo)) erros.push("titulo sem baseline");
    if (!Array.isArray(d.serie) || d.serie.length < 3) erros.push("serie < 3 (" + (d.serie || []).length + ")");
    if (!Array.isArray(d.medidos) || d.medidos.length < 10) erros.push("medidos < 10");
    if (!d.gate_atual) erros.push("gate_atual vazio");
    if (!Array.isArray(d.frente_viva)) erros.push("frente_viva ausente");
    const tipos = new Set((d.medidos || []).map(m => m.t));
    ["REAL", "DERIVADO", "CONCEITUAL"].forEach(t => { if (!tipos.has(t)) erros.push("badge ausente: " + t); });
    if (!d.detalhe || !d.detalhe.rec1 || !d.detalhe.rec1.f) erros.push("nivel 3 (formula) ausente");
    if (erros.length) { console.error(erros.join("; ")); process.exit(1); }
    console.log("titulo=" + d.titulo + " serie=" + d.serie.length + " medidos=" + d.medidos.length);
  ' "$TMP" && ok "MACH_ARCH parseia e tem titulo/serie>=3/medidos>=10/gate/viva/badges/nivel-3" \
    || bad "MACH_ARCH do servido nao parseia ou esta incompleto"
else
  bad "window.MACH_ARCH nao encontrado no HTML servido"
fi

# (4) peças renderizadas no HTML servido
#     Verificacao em PYTHON com normalizacao NFC dos dois lados: padrão com
#     acento em composição diferente (NFC vs NFD) casava falso no bash+grep
#     — achado medido 28/11.
python3 - "$URL" <<'PY'
import subprocess, sys, unicodedata
url = sys.argv[1]
html = unicodedata.normalize('NFC', subprocess.run(
    ['curl', '-s', url], capture_output=True, text=True).stdout)
padroes = ['Arquitetura real', 'Série medida', 'gate atual', 'em execução',
           'nível 3 · fórmula', 'Procedência', 'ver em 3D',
           'Atalhos: ←/→ percorrem']
falhas = 0
for p in padroes:
    if unicodedata.normalize('NFC', p) in html:
        print('OK    servido contém:', p)
    else:
        print('FALHA servido NAO contém:', p)
        falhas += 1
sys.exit(1 if falhas else 0)
PY
[ $? -ne 0 ] && falhas=$((falhas + 1))

# (5) idempotência do gerador (2 runs; compara o payload estável)
# O byte-size NÃO pode ser o critério: live-status muda durante o check
# (frente_viva, timestamp e micro) e fazia o validator acusar regressão
# espúria. A parte estática do painel (arquitetura, série, baseline, números)
# precisa permanecer igual.
s1=$(wc -c < "$IDX")
python3 "$HOME/projects/nixos-ai/scripts/lab-arch-sync.py" >/dev/null 2>&1
rc1=$?
s2=$(wc -c < "$IDX")
cp "$IDX" "$TMP.sync2"
python3 "$HOME/projects/nixos-ai/scripts/lab-arch-sync.py" >/dev/null 2>&1
rc2=$?
s3=$(wc -c < "$IDX")
cp "$IDX" "$TMP.sync3"
if [ "$rc1" -eq 0 ] && [ "$rc2" -eq 0 ] && python3 - "$TMP.sync2" "$TMP.sync3" <<'PY'
import json, pathlib, sys

VOLATIL = {"ts", "micro", "frente_viva"}

def payload(path):
    raw = pathlib.Path(path).read_text(encoding="utf-8")
    marker = "window.MACH_ARCH="
    i = raw.find(marker)
    if i < 0:
        raise ValueError(f"{path}: window.MACH_ARCH ausente")
    data, _ = json.JSONDecoder().raw_decode(raw[i + len(marker):])
    return data

a = payload(sys.argv[1])
b = payload(sys.argv[2])
stable_a = {k: v for k, v in a.items() if k not in VOLATIL}
stable_b = {k: v for k, v in b.items() if k not in VOLATIL}
if stable_a != stable_b:
    changed = sorted(k for k in set(stable_a) | set(stable_b)
                     if stable_a.get(k) != stable_b.get(k))
    print("campos estáveis mudaram: " + ", ".join(changed))
    raise SystemExit(1)
print("payload estável igual; voláteis podem mudar")
PY
then
  ok "idempotente (payload MACH_ARCH estável; bytes $s2/$s3 podem variar por live-status)"
else
  bad "não idempotente (sync rc=$rc1/$rc2; bytes $s2/$s3 ou payload estável mudou)"
fi
rm -f "$TMP" "$TMP.sync2" "$TMP.sync3"
if [ "$falhas" -gt 0 ]; then
  echo "RESULTADO: $falhas falha(s)"; exit 1
fi
echo "RESULTADO: tudo ok"; exit 0