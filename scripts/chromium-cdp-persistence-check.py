#!/usr/bin/env python3
"""Audita a persistência do isolamento D-Bus do Chromium CDP.

Compara os três valores críticos em:
  1. fonte Nix avaliada (módulo + configuration.nix do host);
  2. drop-in systemd user;
  3. Environment efetivo do serviço.

Também exige /json/version 200 e journal sem D-Bus FATAL desde o arranque.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shlex
import subprocess
import urllib.request

KEYS = ("DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS", "XDG_RUNTIME_DIR")


def run(args, cwd=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=180)


def parse_env(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for token in shlex.split(text):
        if "=" in token:
            key, value = token.split("=", 1)
            out[key] = value
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(pathlib.Path.home() / "projects/nixos-ai"))
    parser.add_argument(
        "--dropin",
        default=str(
            pathlib.Path.home()
            / ".config/systemd/user/chromium-cdp.service.d/10-dbus-isolation.conf"
        ),
    )
    parser.add_argument("--unit", default="chromium-cdp.service")
    parser.add_argument("--cdp", default="http://127.0.0.1:9223")
    args = parser.parse_args()

    repo = pathlib.Path(args.repo).resolve()
    dropin = pathlib.Path(args.dropin).resolve()

    evaluated = run(
        [
            "nix",
            "eval",
            "--json",
            ".#nixosConfigurations.nitro-v15.config.systemd.user.services.chromium-cdp.environment",
        ],
        cwd=repo,
    )
    if evaluated.returncode != 0:
        raise SystemExit(f"nix eval falhou rc={evaluated.returncode}: {evaluated.stderr}")
    source_env = json.loads(evaluated.stdout)

    dropin_env: dict[str, str] = {}
    for raw in dropin.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("Environment="):
            dropin_env.update(parse_env(line.removeprefix("Environment=")))

    shown = run(["systemctl", "--user", "show", args.unit, "-p", "Environment", "--value"])
    if shown.returncode != 0:
        raise SystemExit(f"systemctl show falhou rc={shown.returncode}: {shown.stderr}")
    effective_env = parse_env(shown.stdout)

    status = run(
        [
            "systemctl",
            "--user",
            "show",
            args.unit,
            "-p",
            "MainPID",
            "-p",
            "ActiveState",
            "-p",
            "SubState",
            "-p",
            "ActiveEnterTimestamp",
            "--value",
        ]
    )
    status_lines = status.stdout.strip().splitlines()

    try:
        with urllib.request.urlopen(f"{args.cdp.rstrip('/')}/json/version", timeout=5) as response:
            version_status = response.status
            version_bytes = len(response.read())
    except Exception as exc:
        version_status = 0
        version_bytes = 0
        version_error = repr(exc)
    else:
        version_error = None

    journal = run(
        [
            "journalctl",
            "--user",
            "-u",
            args.unit,
            "--since",
            "30 minutes ago",
            "--no-pager",
            "-o",
            "cat",
        ]
    )
    dbus_fatal = journal.stdout.count("D-Bus connection was disconnected. Aborting.")
    main_exited = journal.stdout.count("Main process exited")

    source = {k: source_env.get(k) for k in KEYS}
    dropin_values = {k: dropin_env.get(k) for k in KEYS}
    effective = {k: effective_env.get(k) for k in KEYS}
    equality = {
        "source_eq_dropin": source == dropin_values,
        "source_eq_effective": source == effective,
        "dropin_eq_effective": dropin_values == effective,
    }
    result = {
        "repo": str(repo),
        "dropin": str(dropin),
        "unit": args.unit,
        "values": {
            "source": source,
            "dropin": dropin_values,
            "effective": effective,
        },
        "equality": equality,
        "service": status_lines,
        "cdp": {
            "url": f"{args.cdp.rstrip('/')}/json/version",
            "http_status": version_status,
            "bytes": version_bytes,
            "error": version_error,
        },
        "journal_last_30m": {
            "dbus_fatal_count": dbus_fatal,
            "main_exited_count": main_exited,
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    ok = (
        all(equality.values())
        and all(source.values())
        and version_status == 200
        and dbus_fatal == 0
        and main_exited == 0
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
