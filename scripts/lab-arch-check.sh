#!/usr/bin/env bash
# lab-arch-check — fumaça do painel mach-arch no Vite 5173 (aditivo).
# rc 0 = HTTP/SSR/dados/assets + gerador idempotente; rc 1 = diagnóstico.
set -euo pipefail
T="$HOME/projects/nixos-ai/tools/lab-timeline"
IDX="$T/index.html"
BASE="http://127.0.0.1:5173"
TMP="$(mktemp /tmp/mach-arch-check.XXXXXX)"
falhas=0
ok() { echo "OK    $1"; }
bad() { echo "FALHA $1"; falhas=$((falhas + 1)); }

code="$(curl --connect-timeout 5 --max-time 15 -s -o /dev/null -w '%{http_code}' "$BASE/lab-arquitetura" || echo 000)"
[ "$code" = "200" ] && ok "/lab-arquitetura responde 200" || bad "/lab-arquitetura responde $code"

b=$(grep -c "LAB_ARCH_BEGIN" "$IDX" || true); e=$(grep -c "LAB_ARCH_END" "$IDX" || true)
{ [ "$b" = "1" ] && [ "$e" = "1" ]; } && ok "marcadores únicos (BEGIN=1, END=1)" || bad "marcadores duplicados/ausentes (BEGIN=$b, END=$e)"

# SSR e dados MACH_ARCH reais (sem depender do 8091).
html="$(curl --connect-timeout 5 --max-time 20 -s "$BASE/lab-arquitetura" || true)"
for marker in 'id="machArch"' 'id="lab3d"' 'Arquitetura real' 'Máquina 3D'; do
  if [[ "$html" == *"$marker"* ]]; then ok "SSR contém $marker"; else bad "SSR sem $marker"; fi
done
if node -e 'const fs=require("fs");const s=fs.readFileSync(process.argv[1],"utf8");const d=JSON.parse(s.slice(s.indexOf("=")+1).trim().replace(/;$/,""));if(!Array.isArray(d.medidos)||d.medidos.length!==13)throw Error("medidos");if(!Array.isArray(d.serie)||d.serie.length!==6)throw Error("serie");if(!Array.isArray(d.frente_viva))throw Error("frente_viva");if(d.micro&&d.micro.steps!==160000)throw Error("steps");console.log(`MACH_ARCH ${d.medidos.length} medidos, ${d.serie.length} série, steps=${d.micro?.steps}`)' "$T/mach-arch.generated.js"; then
  ok "MACH_ARCH parseia: 13 medidos, 6 série, 160k"
else
  bad "MACH_ARCH inválido ou divergente"
fi

assets=(/lab-legacy/mach-arch.generated.js /lab-legacy/mach-arch.js /lab-legacy/three-inline.js /lab-legacy/mach-stages.generated.js /lab-legacy/machine3d-data.js /lab-legacy/machine3d.js)
ok_assets=0
for asset in "${assets[@]}"; do
  code="$(curl --connect-timeout 5 --max-time 20 -s -o /dev/null -w '%{http_code}' "$BASE$asset" || echo 000)"
  [ "$code" = "200" ] && ok_assets=$((ok_assets + 1)) || bad "asset $asset $code"
done
[ "$ok_assets" -eq 6 ] && ok "6/6 assets reais respondem 200" || falhas=$((falhas + 1))

# Idempotência: a parte estável não muda entre dois syncs consecutivos.
s1=$(wc -c < "$IDX")
rc1=0; python3 "$HOME/projects/nixos-ai/scripts/lab-arch-sync.py" >/dev/null 2>&1 || rc1=$?
s2=$(wc -c < "$IDX")
cp "$IDX" "$TMP.sync2"
rc2=0; python3 "$HOME/projects/nixos-ai/scripts/lab-arch-sync.py" >/dev/null 2>&1 || rc2=$?
s3=$(wc -c < "$IDX")
cp "$IDX" "$TMP.sync3"
if [ "$rc1" -eq 0 ] && [ "$rc2" -eq 0 ] && python3 "$HOME/projects/nixos-ai/scripts/lab_arch_payload.py" "$TMP.sync2" "$TMP.sync3"; then
  ok "idempotente (payload estável; bytes $s2/$s3 podem variar por live-status)"
else
  bad "não idempotente (sync rc=$rc1/$rc2; bytes $s2/$s3 ou payload mudou)"
fi
rm -f "$TMP" "$TMP.sync2" "$TMP.sync3"
if [ "$falhas" -gt 0 ]; then echo "RESULTADO: $falhas falha(s)"; exit 1; fi
echo "RESULTADO: tudo ok"; exit 0
