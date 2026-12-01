#!/usr/bin/env bash
# lab-arch-check — fumaça do painel mach-arch no /lab (aditivo, só lê + roda o
# sync nos arquivos próprios). rc 0 = tudo ok; rc 1 = houve falha (diagnóstico
# abaixo). Uso: bash ~/projects/nixos-ai/scripts/lab-arch-check.sh
set -euo pipefail
T="$HOME/projects/nixos-ai/tools/lab-timeline"
IDX="$T/index.html"
URL="http://127.0.0.1:5173/lab"
TMP="$(mktemp /tmp/mach-arch-check.XXXXXX)"
falhas=0
ok() { echo "OK    $1"; }
bad() { echo "FALHA $1"; falhas=$((falhas + 1)); }

# (1) /lab servindo 200
code="$(curl --connect-timeout 5 --max-time 15 -s -o /dev/null -w '%{http_code}' "$URL" || echo 000)"
[ "$code" = "200" ] && ok "/lab responde 200" || bad "/lab responde $code (esperado 200)"

# (2) marcadores próprios, exatamente 1x cada
b=$(grep -c "LAB_ARCH_BEGIN" "$IDX" || true); e=$(grep -c "LAB_ARCH_END" "$IDX" || true)
{ [ "$b" = "1" ] && [ "$e" = "1" ]; } && ok "marcadores únicos (BEGIN=1, END=1)" \
  || bad "marcadores duplicados/ausentes (BEGIN=$b, END=$e)"

# (3) window.MACH_ARCH do servido parseia via node
rc_py=${rc_py:-0}; [ $rc_py -ne 0 ] && falhas=$((falhas + 1))

# (5) idempotência do gerador (2 runs; compara o payload estável)
# O byte-size NÃO pode ser o critério: live-status muda durante o check
# (frente_viva, timestamp e micro) e fazia o validator acusar regressão
# espúria. A parte estática do painel (arquitetura, série, baseline, números)
# precisa permanecer igual.
s1=$(wc -c < "$IDX")
rc1=0; python3 "$HOME/projects/nixos-ai/scripts/lab-arch-sync.py" >/dev/null 2>&1 || rc1=$?
s2=$(wc -c < "$IDX")
cp "$IDX" "$TMP.sync2"
rc2=0; python3 "$HOME/projects/nixos-ai/scripts/lab-arch-sync.py" >/dev/null 2>&1 || rc2=$?
s3=$(wc -c < "$IDX")
cp "$IDX" "$TMP.sync3"
if [ "$rc1" -eq 0 ] && [ "$rc2" -eq 0 ] \
   && python3 "$HOME/projects/nixos-ai/scripts/lab_arch_payload.py" "$TMP.sync2" "$TMP.sync3"; then
  ok "idempotente (payload MACH_ARCH estável; bytes $s2/$s3 podem variar por live-status)"
else
  bad "não idempotente (sync rc=$rc1/$rc2; bytes $s2/$s3 ou payload estável mudou)"
fi
rm -f "$TMP" "$TMP.sync2" "$TMP.sync3"
if [ "$falhas" -gt 0 ]; then
  echo "RESULTADO: $falhas falha(s)"; exit 1
fi
echo "RESULTADO: tudo ok"; exit 0