#!/usr/bin/env python3
# bus-to-nightwatch.py — esteira mínima: lê o bus, cria tarefas no nightwatch
# Uso: bus-to-nightwatch.py [--once] [--interval 60]
import sys
import os
import json
import time
import argparse
import subprocess
from pathlib import Path

REPO = Path.home() / "projects" / "nixos-ai"
SRC = REPO / "modules" / "ai" / "jarvis" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
# migracao do mission control para o Vite 5173 (0 listeners; as rotas da
# 8091 davam 000). A base vem do agent-config (fonte unica) com fallback.
import sys as _sys, os as _os
_REPO = _os.path.expanduser("~/projects/nixos-ai")
_sys.path.insert(0, _REPO + "/scripts")
try:
    from agent_config import carregar as _cfg
    HUB = _cfg().url("agent_hub")
except Exception:
    HUB = "http://127.0.0.1:5173"
TOKEN = "6a15e1087f49ec29b5c701bb6fe9ffba55a61c56c6cb27b1"

def http_get(path):
    import urllib.request
    req = urllib.request.Request(f"{HUB}{path}", headers={"x-agent-hub-token": TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        print(f"[bus-to-nightwatch] erro GET {path}: {e}")
        return None

def get_bus():
    data = http_get("/api/bus")
    if data and isinstance(data, dict):
        return data.get("items", [])
    return []

def get_agents():
    data = http_get("/api/agents")
    if data and isinstance(data, dict):
        return data.get("agents", [])
    return []

def is_actionable(item):
    """Decide se um item do bus vira tarefa no nightwatch."""
    text = (item.get("text") or "").lower()
    kind = (item.get("kind") or "").lower()
    # Só cria tarefa se for erro, problema, falha, pendência, ou claim não resolvida
    actionable_kinds = {"error", "fail", "falha", "erro", "problem", "problema", "blocked", "bloqueado", "claim"}
    actionable_words = ["erro", "falha", "fail", "error", "broken", "quebrado", "não funciona", "nao funciona", "pendente", "pendência"]
    if kind in actionable_kinds:
        return True
    for w in actionable_words:
        if w in text:
            return True
    return False

def enqueue_nightwatch(modelo, description, project="nightwatch"):
    """Cria tarefa no nightwatch via dungeon.py enqueue."""
    cmd = [
        "python3", "-m", "nightwatch.dungeon", "enqueue",
        "--model", modelo,
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    # Passar a descrição via stdin ou variável de ambiente
    env["NW_TASK_DESC"] = description
    env["NW_TASK_PROJECT"] = project
    try:
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60, cwd=str(REPO))
        print(f"[bus-to-nightwatch] enqueue: rc={result.returncode}")
        if result.stdout:
            print(f"  stdout: {result.stdout[:300]}")
        if result.stderr:
            print(f"  stderr: {result.stderr[:300]}")
        return result.returncode == 0
    except Exception as e:
        print(f"[bus-to-nightwatch] erro enqueue: {e}")
        return False

def run_once():
    items = get_bus()
    print(f"[bus-to-nightwatch] {len(items)} itens no bus")
    created = 0
    for item in items:
        if is_actionable(item):
            desc = item.get("text", "")[:200]
            kind = item.get("kind", "bus")
            modelo = "mtp"  # modelo padrão para tarefas do bus
            print(f"[bus-to-nightwatch] criando tarefa: {kind} - {desc[:80]}")
            if enqueue_nightwatch(modelo, desc):
                created += 1
    print(f"[bus-to-nightwatch] {created} tarefas criadas")
    return created

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="roda uma vez e sai")
    parser.add_argument("--interval", type=int, default=60, help="intervalo em segundos")
    args = parser.parse_args()
    if args.once:
        run_once()
    else:
        print("[bus-to-nightwatch] esteira rodando (Ctrl+C para parar)")
        while True:
            try:
                run_once()
            except Exception as e:
                print(f"[bus-to-nightwatch] erro no loop: {e}")
            time.sleep(args.interval)

if __name__ == "__main__":
    main()
