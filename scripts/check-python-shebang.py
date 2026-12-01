#!/usr/bin/env python3
"""check-python-shebang — lint que pega o bug que QUEBROU o runner da casa.

O QUE ELE CAÇA (medido 01/12): o commit bc89a0bd prependeu `import os` na
LINHA 1 de scripts/fleet-challenge.py. Isso empurrou o shebang para a linha 2
e o `from __future__ import annotations` para DEPOIS de codigo executavel —
e Python exige que o __future__ venha antes de qualquer statement. Resultado:
SyntaxError, e o runner canonico do challenge frozen-usdt ficou 2 dias sem
rodar, sem ninguem notar (o sintoma aparecia como "2 personas falharam no
rescore", nao como "o script esta quebrado").

O diff era "1 linha de import" e passou no review. Um lint que rode
`py_compile` em TODOS os .py do repo pega isso em segundos — e o repo tem
centenas de .py, dos quais NINGUM rodava py_compile no CI.

O QUE FAZ:
  1) para cada .py versionado do repo: roda py_compile e reporta os que
     nao compilam (o bug real, com arquivo:linha e a mensagem);
  2) checa a armadilha especifica do shebang: a primeira linha NAO pode ser
     um import/from antes do shebang, e um arquivo com `from __future__`
     precisa do import na posicao correta (o `__future__` tem de vir antes de
     qualquer statement);
  3) rc != 0 se algo estiver quebrado.

NAO escreve nada no repo (py_compile escreve .pyc no __pycache__, que o
git ignora). NAO reinicia servico. NAO toca em nada.
"""
from __future__ import annotations

import argparse
import ast
import py_compile
import subprocess
import sys
import tempfile
from pathlib import Path


def arquivos_py(repo: Path):
    """Todos os .py versionados (git ls-files), ignorando .worktrees/."""
    r = subprocess.run(["git", "-C", str(repo), "ls-files", "*.py"],
                       capture_output=True, text=True)
    out = []
    for ln in r.stdout.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        p = repo / ln
        if ".worktrees/" in ln:
            continue
        if p.exists():
            out.append(p)
    return out


def checa_shebang(p: Path):
    """Prova a armadilha do __future__ sem compilar (diagnostico melhor).

    ATENCAO (medido 01/12): a primeira versao deste detector acusava 432
    falsos positivos, porque "'from __future__' nao e' o primeiro statement"
    so' e' erro se houver STATEMENT antes dele. `from __future__` na linha 2
    de um arquivo cujo bloco de docstring e' o primeiro statement e' VALIDO
    (o docstring nao e' um statement). Como o proprio `ast.parse` valida a
    posicao do __future__ (e o py_compile acima ja passa nesses arquivos),
    aqui o detector so' acusa o que o AST rejeita de fato: um statement
    executavel ANTES do __future__, ou um import na linha 1 antes do shebang.

    IMPORTANTE (medido 01/12, 2a rodada): o detector tambem nao deve acusar
    "import na linha 1" em arquivo QUE NAO TEM bit de execucao — nesses 18
    casos (medidos: skills/pdf/scripts/*.py, scripts/silero_vad_iterator.py,
    scripts/smart_turn_probe.py e 9 arquivos de tests/) o shebang e'
    IRRELEVANTE: o arquivo so e' importado como modulo, nunca executado
    direto. Acusar isso seria transformar o lint em ruido — e um lint que a
    casa ignora e' pior do que nenhum lint. O lint so' falha no que e' de
    fato quebrado: arquivo COM bit de execucao cujo shebang foi empurrado.
    """
    problemas = []
    try:
        src = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return problemas
    linhas = src.splitlines()
    if not linhas:
        return problemas
    tem_exec = bool(p.stat().st_mode & 0o100)  # S_IXUSR
    primeira = linhas[0].strip()
    # (a) statement antes do shebang: so' importa se o arquivo e' executavel
    if tem_exec and primeira.startswith(("import ", "from ")) \
            and not primeira.startswith("from __future__"):
        problemas.append(
            "linha 1 e' '%s' (statement antes do shebang: o shebang vira "
            "linha 2 e o arquivo deixa de ser executavel)" % primeira[:60])
    # (b) __future__ depois de statement EXECUTAVEL (docstring nao conta)
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return problemas  # o py_compile ja reporta isso
    tem_future = False
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            tem_future = True
            break
    if tem_future:
        # statement executavel antes do __future__? (docstring = Expr, nao
        # conta; e o proprio ast ja teria levantado SyntaxError)
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                break
            if isinstance(node, ast.Expr) and isinstance(
                    getattr(node, "value", None), ast.Constant) \
                    and isinstance(node.value.value, str):
                continue  # docstring: nao e' statement
            if isinstance(node, ast.ImportFrom):
                problemas.append(
                    "linha %d: ha um import antes do `from __future__` — "
                    "SyntaxError: from __future__ imports must occur at the "
                    "beginning of the file" % node.lineno)
            else:
                problemas.append(
                    "linha %d: ha codigo antes do `from __future__` — "
                    "SyntaxError: from __future__ imports must occur at the "
                    "beginning of the file" % node.lineno)
            break
    return problemas


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="/home/nixos/projects/nixos-ai")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    if not (repo / ".git").exists():
        print("ERRO: %s nao e' um repo git" % repo)
        return 2

    pys = arquivos_py(repo)
    print("check-python-shebang: %d arquivos .py versionados em %s"
          % (len(pys), repo))
    quebrados = []
    armadilha = []
    with tempfile.TemporaryDirectory(prefix="pycompile-") as tmp:
        for p in pys:
            try:
                py_compile.compile(str(p), cfile=str(Path(tmp) / "x.pyc"),
                                   doraise=True)
            except py_compile.PyCompileError as e:
                quebrados.append((p, str(e).strip().splitlines()[-1][:160]))
                continue
            except Exception as e:
                quebrados.append((p, "%s: %s" % (type(e).__name__, e)))
                continue
            probs = checa_shebang(p)
            if probs:
                armadilha.append((p, probs))

    for p, msg in quebrados:
        try:
            rel = p.relative_to(repo)
        except ValueError:
            rel = p
        print("  QUEBRADO %s: %s" % (rel, msg))
    for p, probs in armadilha:
        try:
            rel = p.relative_to(repo)
        except ValueError:
            rel = p
        for msg in probs:
            print("  ARMADILHA %s: %s" % (rel, msg))

    total_problemas = len(quebrados) + len(armadilha)
    print("resultado: %d compilam, %d quebrados, %d com armadilha de shebang "
          "(so' conta arquivo EXECUTAVEL)" % (len(pys) - len(quebrados),
                                               len(quebrados), len(armadilha)))
    if total_problemas:
        print("FALHA: %d problema(s) — o repo nao pode seguir assim" %
              total_problemas)
        return 1
    print("OK: todos os .py compilam e nenhum executavel tem armadilha de "
          "shebang")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
