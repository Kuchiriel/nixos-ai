#!/usr/bin/env bash
# lab-check-all — 1 comando para a regressão do /lab (aditivo).
# Roda os 3 validadores da casa e agrega: rc 0 = tudo ok.
#   (1) HTTP /lab 200          (2) lab-3d-check.js (gerador 3D, 52 stages)
#   (3) lab-arch-check.sh      (painel 2D mach-arch, 13 checagens)
# Uso: bash ~/projects/nixos-ai/scripts/lab-check-all.sh
set -euo pipefail
S="$HOME/projects/nixos-ai/scripts"
URL="http://127.0.0.1:5173/lab"
falhas=0

echo "== lab-check-all ($(date -u +%H:%M:%SZ)) =="

# (1) HTTP
code="$(curl --connect-timeout 5 --max-time 15 -s -o /dev/null -w '%{http_code}' "$URL")"
if [ "$code" = "200" ]; then
  echo "HTTP : /lab 200"
else
  echo "HTTP : FALHA /lab $code"; falhas=$((falhas + 1))
fi

# (2) gerador 3D
rc3d=0; out3d="$(node "$S/lab-3d-check.js" 2>/dev/null)" || rc3d=$?
l3d="$(printf '%s\n' "$out3d" | grep '^lab-3d-check:' | head -1)" || true
if [ "$rc3d" -eq 0 ]; then
  echo "3D   : OK — ${l3d#lab-3d-check: }"
else
  echo "3D   : FALHA — ${l3d#lab-3d-check: }"; falhas=$((falhas + 1))
fi

# (3) painel 2D (mach-arch)
rca=0; outa="$(bash "$S/lab-arch-check.sh" 2>/dev/null)" || rca=$?
oks="$(printf '%s\n' "$outa" | grep -c '^OK')" || true
fls="$(printf '%s\n' "$outa" | grep -c '^FALHA')" || true
if [ "$rca" -eq 0 ]; then
  echo "2D   : OK — $oks checagens"
else
  echo "2D   : FALHA — $fls checagem(ns) falhando"; falhas=$((falhas + 1))
  printf '%s\n' "$outa" | grep '^FALHA' | sed 's/^/       /' || true
fi

if [ "$falhas" -gt 0 ]; then
  echo "RESULTADO: $falhas validador(es) falhando"; exit 1
fi
echo "RESULTADO: 3/3 validadores OK"; exit 0
# (4) SSR + assets (01/12: o lab vive no vite; validar sem JS e com assets reais)
if [ "${LAB_CHECK_SSR:-1}" = "1" ]; then
  html="$(curl --connect-timeout 5 --max-time 20 -s "$URL" || true)"
  if printf '%s' "$html" | grep -qE 'Laboratório|Comece|lab-|<div id=.app'; then
    echo "SSR  : /lab HTML com conteudo sem JS"
  else
    echo "SSR  : FALHA (HTML sem marcador)"; falhas=$((falhas + 1))
  fi
  ok=0
  for a in $(printf '%s' "$html" | grep -oE '(src|href)="/[^"]+\.(js|css)"' | sed -E 's/.*"(.*)"/\1/' | sort -u | head -6); do
    c=$(curl --connect-timeout 5 --max-time 15 -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:5173$a")
    [ "$c" = "200" ] && ok=$((ok + 1))
  done
  echo "ASSETS: $ok/6 (200)"
  [ "$ok" -lt 4 ] && falhas=$((falhas + 1))
fi
