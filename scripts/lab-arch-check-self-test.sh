#!/usr/bin/env bash
# Self-test determinístico do lab-arch-check.
# O caso volatile deve passar (rc=0); o caso stable deve falhar (rc=1).
# O wrapper rc=0 significa que os dois comportamentos foram observados.
set -euo pipefail
S="$HOME/projects/nixos-ai/scripts"
falhas=0

run_case() {
  local case="$1" expected="$2" out rc
  rc=0
  out="$(python3 "$S/lab-arch-check-self-test.py" --case "$case" 2>&1)" || rc=$?
  printf '%s :: actual_rc=%s expected_rc=%s\n' "$out" "$rc" "$expected"
  [ "$rc" -eq "$expected" ] || falhas=$((falhas + 1))
}

run_case volatile 0
run_case stable 1

if [ "$falhas" -gt 0 ]; then
  echo "RESULTADO: $falhas caso(s) fora do contrato"
  exit 1
fi
echo "RESULTADO: SELFTEST_OK (volatile PASS, stable FAIL)"
exit 0
