#!/usr/bin/env bash
# lab-check-all — 1 comando para a regressão do /lab (aditivo).
# Roda os 3 validadores da casa e agrega: rc 0 = tudo ok.
#   (1) HTTP /lab 200          (2) lab-3d-check.js (gerador 3D, 52 stages)
#   (3) lab-arch-check.sh      (painel 2D mach-arch, 13 checagens)
# Uso: bash ~/projects/nixos-ai/scripts/lab-check-all.sh
set -uo pipefail
S="$HOME/projects/nixos-ai/scripts"
URL="http://127.0.0.1:8091/lab"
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
out3d="$(node "$S/lab-3d-check.js" 2>/dev/null)"; rc3d=$?
l3d="$(printf '%s\n' "$out3d" | grep '^lab-3d-check:' | head -1)"
if [ "$rc3d" -eq 0 ]; then
  echo "3D   : OK — ${l3d#lab-3d-check: }"
else
  echo "3D   : FALHA — ${l3d#lab-3d-check: }"; falhas=$((falhas + 1))
fi

# (3) painel 2D (mach-arch)
outa="$(bash "$S/lab-arch-check.sh" 2>/dev/null)"; rca=$?
oks="$(printf '%s\n' "$outa" | grep -c '^OK')"
fls="$(printf '%s\n' "$outa" | grep -c '^FALHA')"
if [ "$rca" -eq 0 ]; then
  echo "2D   : OK — $oks checagens"
else
  echo "2D   : FALHA — $fls checagem(ns) falhando"; falhas=$((falhas + 1))
  printf '%s\n' "$outa" | grep '^FALHA' | sed 's/^/       /'
fi

if [ "$falhas" -gt 0 ]; then
  echo "RESULTADO: $falhas validador(es) falhando"; exit 1
fi
echo "RESULTADO: 3/3 validadores OK"; exit 0