#!/usr/bin/env python3
"""Fixture determinístico do comparador usado por lab-arch-check.sh.

Casos:
  volatile: muda ts/micro/frente_viva e deve PASSAR (rc=0).
  stable: muda baseline (titulo), serie e medidos e deve FALHAR (rc=1).

O wrapper lab-arch-check-self-test.sh executa os dois casos e exige os rcs.
"""
from __future__ import annotations

import argparse
import copy
import json
import pathlib
import tempfile

from lab_arch_payload import changed_stable_fields

BASE = {
    "titulo": "ScaleLM ngpt_only · baseline F206 (seed 51)",
    "ts": "29/11 12:00Z",
    "micro": {"step": 100, "gpu_mib": 5000},
    "frente_viva": ["job-a"],
    "serie": [{"id": "F206", "val": "1,4020"}],
    "medidos": [{"k": "val_loss", "v": "1,4020"}],
    "gate_atual": "gate congelado",
}


def write_payload(directory: pathlib.Path, name: str, payload: dict) -> pathlib.Path:
    path = directory / name
    path.write_text(
        "<script>window.MACH_ARCH=" + json.dumps(payload, ensure_ascii=False) + ";</script>",
        encoding="utf-8",
    )
    return path


def run_case(case: str) -> int:
    changed = copy.deepcopy(BASE)
    if case == "volatile":
        changed["ts"] = "29/11 12:01Z"
        changed["micro"] = {"step": 200, "gpu_mib": 5100}
        changed["frente_viva"] = ["job-a", "job-b"]
        expected = 0
    elif case == "stable":
        changed["titulo"] = "ScaleLM ngpt_only · baseline F207 (seed 52)"
        changed["serie"] = [{"id": "F207", "val": "1,3990"}]
        changed["medidos"] = [{"k": "val_loss", "v": "1,3990"}]
        expected = 1
    else:
        raise ValueError(f"caso desconhecido: {case}")

    with tempfile.TemporaryDirectory(prefix="lab-arch-selftest-") as tmp:
        directory = pathlib.Path(tmp)
        before = write_payload(directory, "before.html", BASE)
        after = write_payload(directory, "after.html", changed)
        # Import local again para manter a função testada como a de produção.
        from lab_arch_payload import load_payload

        fields = changed_stable_fields(load_payload(before), load_payload(after))

    if expected == 0:
        passed = not fields
        actual = 0 if passed else 1
        detail = "nenhum campo estável mudou" if passed else ", ".join(fields)
    else:
        passed = bool(fields)
        actual = 1 if passed else 0
        detail = ", ".join(fields) if fields else "nenhum campo estável foi detectado"
    print(f"case={case} expected_rc={expected} actual_rc={actual} stable_changed={detail}")
    return actual


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True, choices=("volatile", "stable"))
    args = parser.parse_args()
    return run_case(args.case)


if __name__ == "__main__":
    raise SystemExit(main())
