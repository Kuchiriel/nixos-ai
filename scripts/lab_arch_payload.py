#!/usr/bin/env python3
"""Extrai e compara o payload estável de window.MACH_ARCH.

Volátil (pode mudar enquanto o live-status avança): ts, micro, frente_viva.
Todo o restante é estrutural e precisa permanecer igual entre dois syncs.
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

MARKER = "window.MACH_ARCH="
VOLATILE_FIELDS = frozenset({"ts", "micro", "frente_viva"})


def load_payload(path: str | pathlib.Path) -> dict[str, Any]:
    raw = pathlib.Path(path).read_text(encoding="utf-8")
    i = raw.find(MARKER)
    if i < 0:
        raise ValueError(f"{path}: {MARKER} ausente")
    data, _ = json.JSONDecoder().raw_decode(raw[i + len(MARKER):])
    if not isinstance(data, dict):
        raise ValueError(f"{path}: payload MACH_ARCH não é objeto")
    return data


def stable_projection(payload: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in payload.items() if k not in VOLATILE_FIELDS}


def changed_stable_fields(
    before: dict[str, Any], after: dict[str, Any]
) -> list[str]:
    a = stable_projection(before)
    b = stable_projection(after)
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def compare_files(before: str | pathlib.Path, after: str | pathlib.Path) -> list[str]:
    return changed_stable_fields(load_payload(before), load_payload(after))


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("uso: lab_arch_payload.py <antes> <depois>", file=sys.stderr)
        return 2
    try:
        changed = compare_files(argv[1], argv[2])
    except Exception as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    if changed:
        print("campos estáveis mudaram: " + ", ".join(changed))
        return 1
    print("payload estável igual; voláteis podem mudar")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
