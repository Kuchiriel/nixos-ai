#!/usr/bin/env bash
# lab-check-all — regressão HTTP + 3D + 2D/SSR/assets no Vite 5173.
# Uso: bash ~/projects/nixos-ai/scripts/lab-check-all.sh
set -euo pipefail
S="$HOME/projects/nixos-ai/scripts"
BASE="http://127.0.0.1:5173"
falhas=0

echo "== lab-check-all ($(date -u +%H:%M:%SZ)) =="
for route in /lab /lab-arquitetura; do
  code="$(curl --connect-timeout 5 --max-time 15 -s -o /dev/null -w '%{http_code}' "$BASE$route" || echo 000)"
  if [ "$code" = "200" ]; then echo "HTTP : $route 200"; else echo "HTTP : FALHA $route $code"; falhas=$((falhas + 1)); fi
done

rc3d=0; out3d="$(node "$S/lab-3d-check.js" 2>/dev/null)" || rc3d=$?
l3d="$(printf '%s\n' "$out3d" | grep '^lab-3d-check:' | head -1)" || true
if [ "$rc3d" -eq 0 ]; then echo "3D   : OK — ${l3d#lab-3d-check: }"; else echo "3D   : FALHA — ${l3d#lab-3d-check: }"; falhas=$((falhas + 1)); fi

rca=0; outa="$(bash "$S/lab-arch-check.sh" 2>/dev/null)" || rca=$?
oks="$(printf '%s\n' "$outa" | grep -c '^OK')" || true
fls="$(printf '%s\n' "$outa" | grep -c '^FALHA')" || true
if [ "$rca" -eq 0 ]; then echo "2D   : OK — $oks checagens"; else
  echo "2D   : FALHA — $fls checagem(ns) falhando"; falhas=$((falhas + 1))
  printf '%s\n' "$outa" | grep '^FALHA' | sed 's/^/       /' || true
fi

# SSR: a rota precisa entregar conteúdo útil antes do JS, não um shell vazio.
html="$(curl --connect-timeout 5 --max-time 20 -s "$BASE/lab-arquitetura" || true)"
ssr_ok=1
for marker in 'id="machArch"' 'id="lab3d"' 'Arquitetura real' 'Máquina 3D'; do
  if [[ "$html" != *"$marker"* ]]; then
    echo "SSR  : FALHA marcador ausente: $marker"; falhas=$((falhas + 1)); ssr_ok=0
  fi
done
[ "$ssr_ok" -eq 1 ] && echo "SSR  : machArch + lab3d + conteúdo real"

# Seis assets REAIS usados pela rota (não os bundles genéricos do Svelte).
assets=(
  /lab-legacy/mach-arch.generated.js
  /lab-legacy/mach-arch.js
  /lab-legacy/three-inline.js
  /lab-legacy/mach-stages.generated.js
  /lab-legacy/machine3d-data.js
  /lab-legacy/machine3d.js
)
ok_assets=0
for asset in "${assets[@]}"; do
  code="$(curl --connect-timeout 5 --max-time 20 -s -o /dev/null -w '%{http_code}' "$BASE$asset" || echo 000)"
  if [ "$code" = "200" ]; then ok_assets=$((ok_assets + 1)); else echo "ASSET: FALHA $asset $code"; fi
done
echo "ASSETS: $ok_assets/6 (200)"
[ "$ok_assets" -eq 6 ] || falhas=$((falhas + 1))

if [ "$falhas" -gt 0 ]; then echo "RESULTADO: $falhas validador(es) falhando"; exit 1; fi
echo "RESULTADO: 3/3 validadores OK + SSR + 6/6 assets"
